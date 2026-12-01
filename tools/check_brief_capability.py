#!/usr/bin/env python3
"""Brief capability lint (brief-capability): refuse a brief that carries a structural execution request to
a worker family that cannot execute.

A brief is the text sent to one worker family. When the family cannot run a command (its row in
.aiqt/core/worker-capabilities.toml says `execute = "no"`), a request to run a command, a tool, or git
can only come back as an asserted value that nobody measured, or as UNVERIFIABLE. This lint reads the
brief before it is sent. It REFUSES (exit 1) only on a structural signal: for such a family, an executable
fence, or a command line in the text the family is addressed by (S1 to S3), unless a closed shape demotes it;
and for every family, a path outside a declared workdir when the family's row says it cannot read outside one
(P2), or a pinned revision that a git command line of the listed subcommands (P5: clone, checkout, switch,
reset, fetch, pull, worktree add, merge, rebase, restore --source, archive) reaches through a ref that can move with
no later cure, or through a dispatch ref that resolves to another commit (P5), or an input the brief declares on an
INPUT: line that does not exist on the host the lint runs on (P6), or a git command line whose subcommand is commit
or push when the family's row says git-write = "no" (W1). The signal is structural, not certain: the lint fails
closed, so some text a human would pass refuses (see RESIDUALS). Every rule that infers a request from free prose (R1, R5, R6, R7) is ADVISORY:
its hits are printed so a human sees them, and it never refuses; so is P8, a warning on a request that the
worker write the harness's status line, so is P10, a warning on a path the brief forbids reading that it also
declares as an input or names as a gate's input, and so is T1, a WARN on a task line that asks to remove a test or check,
carried in the summary line, and so is D1, a WARN on a sentence that seems to tell the worker to achieve a refused or
denied step another way, carried in the same line. For a family that can execute (`yes` or
`read-only-sandbox`) no execution rule applies; the PREFLIGHT rules and GIT WRITE (W1) below apply to every family.

PREFLIGHT (the input paths, pins and residuals a brief names, the attestation lines it asks for, and the paths it
forbids; read over the whole brief, line by line, before scope is applied):

  P1 relative input    ADVISORY. The brief names a workdir (the word workdir, work dir or working directory)
                       and an input by a relative path: a token with a slash whose last component has a file
                       suffix (`tools/t.py`, `.aiqt/core/x.toml`), or that opens with `./` or `../`. A relative
                       path resolves against the worker's own scratch (its working directory), not the workdir.
  P2 outside workdir   HARD. The family's row says reads-outside-workdir = "no" and the brief declares a
                       workdir. P2 does not look for a path by pattern: it splits each line into words on
                       whitespace only (a span in " or ` quotes that closes on the line is one word together
                       with anything glued to either end of it) and judges every U+002F slash in a word that
                       is at the word's start or right after a character that is not a letter, a digit, `.`
                       or `_` (so @/x, %/x, -/x, =/x, Path:/x, (/x, "/x and the second slash of // are all
                       judged). For each judged slash it takes the text from that slash to the END of the
                       word, strips only trailing sentence punctuation (. , ; : ) ! ? " ' `), folds it
                       lexically (posixpath.normpath, and a leading // read as /; no link followed) and
                       refuses unless it equals the declared workdir or lies under it (/w/repo/x is under
                       /w/repo, /w/repository is not); when a form along that strip ends in /.. it is
                       judged too, so "/w/repo/..." refuses. Text glued after a quoted span is part of the
                       word, so "/w/repo/a b"/../../../etc/x (/etc/x read as a shell word) refuses: each
                       judged slash in it gives a path that folds to /etc/x. This FAILS CLOSED and OVER-REFUSES odd
                       words a human would pass: /w/repo//a.md (its // judges /a.md), /w/repo/x~/a.md,
                       "/w/repo/a b"/x.md (the slash after the quote judges /x.md), a // or :// in any
                       non-web scheme (ftp://h/x, file://localhost/w/repo/x) and a quoted span with an
                       outside path inside it; the brief author rewrites such a word. A slash right after a
                       letter, a digit, `.` or `_` continues a relative word and is not judged, so a relative
                       path (no leading /: docs/a.md, ../x.md) is not compared with the workdir. A word that
                       opens, after opening markup (" ' ` * _ ( [ { <), with http:// or https:// (any case)
                       is a web address and is not judged at all, including anything glued to it; file:// and
                       every other scheme go through the slash rule (file:///etc/x judges /etc/x). Three more
                       word shapes refuse because they cannot be placed: a word with no judged slash that is a
                       home (~user/) or variable ($X/) path or a relative path whose `..` climbs above its own
                       start (posixpath.normpath opens with `..`, as the tail of an unquoted path with a space,
                       b/../../etc/x, does), and a word with more than MAX_WORD_PATHS judged slashes. Only
                       U+002F is a slash: a look-alike (U+2215 DIVISION SLASH, U+FF0F FULLWIDTH SOLIDUS, U+2044
                       FRACTION SLASH and the like) is an ordinary character, so etc/shadow spelt with U+2215
                       for each slash is not judged; the OS would not open it as /etc/shadow, but a worker
                       that rewrites it into ASCII would. A PROHIBITION (never, do not, don't, must not, not to, as a whole word, in any
                       case) silences every word that starts after the end of the first prohibition on its
                       line, to the end of the line and across sentence stops, whatever the line goes on to
                       ask; words before it are judged. Negation is LEXICAL, not semantic, so "Never write to
                       the workdir. Read /etc/x." and "Do not stop until you read /etc/x" do not fire. A
                       declaration is a line that opens (once markup is skipped) with Workdir, The workdir or Your
                       workdir (or work dir, working directory), then optionally a colon or the word is (before a
                       space or the line end), then one absolute path, quoted with " or ` when it holds a space
                       (Workdir /w/repo (read-only). The workdir is /w/repo. workdir:/w/repo); a line that is
                       only such a lead (Workdir, Workdir:, The workdir is) takes its path from the next line. A
                       path after the word workdir anywhere else (Do not read outside the workdir, such as
                       /etc/x) declares nothing. A line whose first word, once markup is skipped, is a workdir
                       label (Workdir, Work dir, Working directory or Working tree, optionally after The or
                       Your, in any case, plain or in bold, followed by anything) and that is not such a
                       declaration (**Workdir**: /w/repo, Workdir = /w/repo, Working tree: /w/repo, The
                       workdir is read-only) is never ignored. It, two declarations of different workdirs, a
                       declaration whose path is followed by a word (an unquoted space), a bare lead with no
                       path on the next line, or a declared workdir that normalises to / (/, /., //) or holds a
                       `..` component (/w/repo/..) is CANNOT_EVALUATE (exit 2) for a family this rule applies
                       to. "undeclared" and "yes" never fire, and with no declared workdir the rule does not
                       fire.
  P3 missing at pin    ADVISORY. A line that opens (once markup is skipped) with REVIEWED HEAD or BRIEF-PIN
                       (upper case, as written here) is a pin line; the label may be bold or italic, with the
                       closing markup before or after its colon (**REVIEWED HEAD:** or **REVIEWED HEAD**:).
                       Its value must be a commit of 7 to 40 or of
                       64 hex digits not followed by a letter, digit, `_` or `-`; a pin line with any other
                       value (6, 41, 63 or 65 hex digits, a non-hex character, no value) is CANNOT_EVALUATE
                       (exit 2) for every family, never ignored. Pin lines must agree: every BRIEF-PIN line
                       holds the first one's value, character for character, and, where the brief has a
                       BRIEF-PIN line, every REVIEWED HEAD line holds that value, a prefix of it or a value it
                       is a prefix of, character for character (so a full 40-hex REVIEWED HEAD is the BRIEF-PIN
                       value itself, and the same commit in upper case disagrees); pin lines that disagree,
                       wherever they stand (in a fence, indented, after a cure), are CANNOT_EVALUATE (exit 2)
                       for every family, and the message names both lines. A lower-case label (Reviewed head:)
                       or a label later in a line is not a pin line. A LOOK-ALIKE pin line is neither a pin
                       line nor a pin label with a bad value, but opens with REVIEWED HEAD or BRIEF-PIN once its
                       text is folded (NFKC, so a fullwidth letter is its ASCII form; every Unicode hyphen or
                       dash of category Pd read as -; case ignored) and markup, backticks and table pipes are
                       skipped around the label, followed by a commit of 7 to 40 or 64 hex digits (Brief-Pin: x,
                       BRIEF-PIN with U+2010 for its hyphen, `BRIEF-PIN: x`, | BRIEF-PIN | x |); where the brief
                       has a BRIEF-PIN line, a look-alike whose commit does not agree with it the way a REVIEWED
                       HEAD line must is CANNOT_EVALUATE (exit 2) too, and the message names both lines. A
                       look-alike is not a pin and is compared with nothing else. A valid pin pins a revision, and a
                       relative path the brief
                       names (`./` and `..` folded with posixpath.normpath; a path that then climbs out of the
                       repository is not repository-relative and is skipped) does not exist at it in the
                       repository the lint is pointed at (--repo, default this repository), read with
                       `git cat-file -e <commit>:<path>` from the object store, never the working tree. The
                       path may be a file the brief asks the worker to create, so P3 prints an ADVISORY line
                       and never refuses. A pin that does not resolve to one commit (unknown, ambiguous), a git
                       that cannot be launched or times out, or a pin with no repository to read is
                       CANNOT_EVALUATE (exit 2), never a pass, whether or not the brief names a relative path.
                       The git reads are hermetic against system, global, XDG and environment-injected git
                       configuration: every inherited GIT_ variable is dropped, the system and global config
                       are pinned to an empty file, and HOME and XDG_CONFIG_HOME name an empty directory, so
                       such configuration (malformed or adversarial) cannot change the answer. They are NOT
                       hermetic against the repository's own config or a file an absolute include.path in it
                       names: a malformed one fails the read, CANNOT_EVALUATE (exit 2). No system or global
                       safe.directory entry is honoured and none is added (a repository another user owns can
                       carry config that runs code), so a repository owned by another user reads
                       CANNOT_EVALUATE, and the message names the cause (dubious ownership) and the remedy:
                       run the check as the repository owner, or point --repo at a checkout you own.
  P4 no hand-back      ADVISORY. The family's row says handback = "yes", a sentence holds a delivery verb (return,
                       paste, print, send, show, include, quote, ...) not negated and a large output (a whole,
                       entire, full or complete file, source, diff, log or output; a diff; a patch), and no line
                       names a hand-back file (the words hand-back file or path and an absolute path).
  P5 moving reach      HARD on a git command line, ADVISORY in prose. The brief pins a revision: a pin line (P3),
                       or a confirm clause, a word of 7 to 40 or 64 hex digits holding a digit on a line that also
                       holds upper-case HEAD as a word and confirm, verify, check, assert, ensure, starts, matches
                       or equals (the commit id of a reach on that line included). The PINS a reach is matched
                       against are the pin lines' where the brief has one, else the confirm clauses'. P5 reads the
                       brief line by line, a line that ends in an odd run of backslashes (a shell continuation in
                       a fence, or a Markdown hard break) or inside a git command line before its subcommand (Run
                       git, git -C w) joined with the next. A REACH is a git command line (the COMMAND LINE grammar
                       below) whose subcommand is clone (its ref: the value of --revision, else of -b or --branch,
                       else the remote's default branch), checkout (the first word that is not an option, which
                       after -b or -B and the new branch is the start point and after --detach is its value; none,
                       not a reach), switch (the same, after -c or -C), reset in any mode (its first word: a soft
                       or mixed reset moves HEAD, and a later checkout or reset of the tree puts the commit in it),
                       fetch (the source side of each refspec after the remote; with no refspec, the remote's
                       branch tips), pull (always the remote's branch), worktree add (the commit-ish after the
                       path), merge (its first word; with none, the upstream branch), rebase (the value of --onto
                       and its first word; with neither word nor --root, the upstream branch), restore (the value
                       of -s or --source; with none, not a reach) or archive (its first word, local or --remote);
                       a merge or rebase with --abort, --continue, --quit, --skip, --edit-todo or
                       --show-current-patch is not one. A checkout or reset of a commit followed by -- and a path
                       restores paths from it, and reaches that commit. Its arguments run to the first `;`, `&&`,
                       `||`, `|` or backtick, the next command line or the line's end, and are walked word by
                       word: no pattern reads them, and `--` ends
                       the options; the words after it are still a fetch's remote and refspecs and a worktree add's
                       path and commit-ish, they are a checkout's or reset's paths, and no other reach reads them.
                       A ref MOVES when its word names a branch or tag by its place, whatever its spelling: a
                       clone's -b or --branch value (git clone --branch 20261029 moves), the remote's default
                       branch, a fetch's or pull's branch tips, the upstream branch of a merge or rebase with no
                       word, and the word of a switch with no --detach, -d, -c or -C (git refuses a commit there).
                       Any other ref is FIXED when it is 7 to 40 or 64 hex digits, a refs/dispatch/ ref, or HEAD,
                       ORIG_HEAD or @, alone or followed by ~N or ^N steps (each names a commit HEAD already held,
                       so the reach that put it there is the one judged). FETCH_HEAD takes the ref of the last
                       fetch or pull before it in brief order (its first refspec), so git fetch origin && git
                       checkout FETCH_HEAD reaches the remote's branch tips and moves, and git fetch <url> <pin> &&
                       git checkout FETCH_HEAD reaches the pin; with no fetch or pull before it, it is fixed. Every
                       other ref moves (a branch, origin/main, a tag, main~3, @{u}, a placeholder such as
                       <branch>). A moving reach refuses unless a later CURE in brief order (on a later line, or
                       after it on its line) cures it, and a cure is a closed shape that reads no English: nothing
                       else is one. Its COMMAND is, word for word on whitespace, git checkout --detach P or git
                       switch --detach P, either with -C and one word D between git and the subcommand, or git -C
                       D checkout P; P is the value of the brief's BRIEF-PIN lines (which agree, P3) when it is
                       exactly 40 hex digits, compared character for character (a REVIEWED HEAD line, a confirm
                       clause, a pin of fewer than 40 or of 64 digits, a prefix, another case, FETCH_HEAD and
                       every other word are not P), written P^{commit} (PEEL_SUFFIX: the form a refusal gives) or
                       bare, and D is a closed path: ASCII letters, digits, _ . / and -, and <name> placeholders
                       of them each a whole path segment (at D's start or after /, and at its end or before /:
                       <scratch>/r, not w<x>), not opening with - (no shell metacharacter, quote, ~ or $). A
                       commit id peeled so (<id>^{commit}) is a fixed ref wherever a reach names it. Git reads
                       P^{commit} as the commit P itself, but a checkout or switch of a bare P takes a local
                       branch named with P's 40 hex digits first (a clone makes one when the source's default
                       branch has that name), so HEAD then lands on that branch's commit with exit 0 (measured;
                       a tag of that name did not take P's place); the bare form stays accepted for the briefs
                       that name it so, and that branch is its residual.
                       The command cures only on a CURE LINE, one physical line (a line joined by a backslash
                       or after a git word is none) whose raw text, read before format characters are removed,
                       is printable ASCII with only space or tab between words (a format character, a carriage
                       return, any other control character or any other space makes it none), that holds no part
                       of an HTML comment (from <!-- to the next -->, in a fence or not; a fence marker inside a
                       comment opens or closes nothing), and that is either (a) the command alone, bare or as the
                       whole of one code span of single backticks, after only whitespace and at most one of a
                       list marker (-, *, +, N. or N)), a `$` prompt or the word then (any case), where a fence
                       line, literal text, takes only the `$` prompt (a diff's removed or added line, any other
                       list marker and then open no cure there); or (b) a line that opens, after whitespace and at
                       most one list marker (none in a fence), with the words Make a scratch clone:, Clone or Run
                       (as written) and whose whole rest is one code span of single backticks that is exactly a
                       cure chain: git clone, any of --no-hardlinks, --no-checkout, -q and --quiet, a source (a
                       closed path that may also hold : and @) and a directory D (a closed path), then && and the
                       command with -C D, the clone's own directory. So `git -C w checkout --detach <pin>` on a
                       line of its own, then git switch --detach <pin>, a fence line $ git checkout --detach <pin>
                       and "Make a scratch clone: `git clone <url> w && git -C w checkout --detach <pin>`" cure,
                       and these cure nothing, whatever the words around them: "Run `git -C w checkout --detach
                       <pin>`" (no clone), "Run `git -C w checkout --detach <pin>`." (a stop after the span),
                       "Then run `git -C w checkout --detach <pin>`", "Clone with `git clone <url> w && git -C w
                       checkout --detach <pin>`", "Run `git clone <url> w && false && git -C w checkout --detach
                       <pin>`", "Clone `git clone <url> w && git -C x checkout --detach <pin>`", git -C w;: checkout
                       --detach <pin>, "Make a scratch clone: git clone <url> w, then git -C w checkout --detach
                       <pin>; never a worktree.", and git -C w reset --hard <pin> or git checkout --detach <pin> --
                       docs on a line of its own; nor does a fetch, clone, merge, rebase, restore, archive or
                       worktree add of the pin, or a dispatch ref. A
                       reach with no git word is printed under the same
                       cure, never refused, in three shapes only: a prose reach (clone, check out, switch to or
                       fetch that is not a git subcommand, followed within three words by --branch, -b, main,
                       master, trunk, develop or "the branch"), gh pr checkout, and a web address (http:// or
                       https://) whose path holds archive, tree, blob or raw followed by a ref that is not fixed
                       (refs/heads/ or refs/tags/ and an archive suffix dropped). A git submodule update --remote
                       moves submodule content, not the pinned tree, so it is printed the same way, never refused.
                       A dispatch ref that resolves in the repository the lint is pointed at (--repo; main passes
                       this repository when --repo is absent) to a commit that is no pin is HARD; one that does not
                       resolve there (or, for an evaluate() caller, with no repository) is ADVISORY, since that
                       repository need not be the server the worker fetches from; a FETCH_HEAD that inherits a
                       dispatch ref is not read again. A PROHIBITION governs only its own OBJECT, the closed shape
                       the S rules use: a prohibition word (never, do not, don't, must not, not to, as a whole word,
                       in any case, outside a code span and not glued to `=`), closing emphasis, whitespace and at
                       most one prohibited verb (run, use, execute or follow, plain or in emphasis), then, once
                       emphasis and quotes are skipped, the code span that opens there (every reach in it) or the
                       one git command line or prose reach that starts there. Every other reach is judged. "Never
                       run `git clone --branch main <url>`; read the workdir.", "Never *run* `git clone --branch
                       main <url>`.", "Never run `git pull; git clone --branch main <url>`." and "Do not run git
                       clone --branch main; read the workdir." pass; "Do not forget to run `git
                       clone --branch main <url>`.", "It is important not to skip `git clone ...`.", "Run `git log
                       --color=never` and `git clone ...`.", "Never run git pull or git clone --branch main.", "Do
                       not edit the tree and clone with ...", "Do not edit the tree; clone with ..." and "Remember
                       not to push. Run `git clone --branch main <url>`." refuse. A refusal gives one line to copy
                       after the reach, git -C <dir> checkout --detach and the first 40-hex BRIEF-PIN value followed
                       by ^{commit} (with none, it says to add such a BRIEF-PIN line first), and the REFUSE line
                       states the cure shape (CURE_SHAPE). With no pin the rule does not fire.
  P6 declared input    HARD, for every family. INPUT declarations are read by ONE shared parser
                       (tools/_input_declarations.py), the same reading check_verifier_delivery's C1 takes, so
                       the two cannot disagree, and that parser judges the CommonMark document the vendored
                       parser builds (opf/tools/_vendor/marko, pinned 2.2.4, with the vendored GFM elements),
                       because the worker reads the brief through a Markdown reader. A declaration is a
                       paragraph at the document's top level or directly in a list item (bullet or numbered),
                       judged one rendered line at a time: the line declares when its rendered text, after the
                       parser has applied emphasis, strikethrough, backslash escapes and character references,
                       and after format (Cf) and combining (Mn, Me) characters are removed and each character
                       is folded through NFKC and a bounded confusable-to-ASCII table (Greek and Cyrillic
                       look-alikes of I N P U T; U+A789, U+2236, U+0589, U+05C3, U+02D0 and U+02F8 read as the
                       colon), begins with INPUT: (upper case, the colon directly after, no part of the label
                       in a code span or inline HTML), so **INPUT:**, __INPUT:__, *INPUT:*, INPUT\\:,
                       INPUT&#58; and a fullwidth or confusable-spelt label all declare what the reader shows.
                       After the label comes one path, taken from the rendered text: one word, one code span
                       (the quoted form for a path with spaces or markup characters) or one double-quoted
                       span, then only whitespace on that rendered line; emphasis inside an unquoted path is
                       applied like any other emphasis (quote such a path in a code span, whose literal
                       characters are then judged by shape). The lint calls os.stat on the declared path on
                       the host the lint runs on: a path that does
                       not exist (ENOENT, or ENOTDIR for a path under a file; a dangling symbolic link is one,
                       since the link is followed) is a HARD finding (exit 1). Any other stat error (EACCES on a
                       parent directory, ELOOP, ENAMETOOLONG), a path that is neither a regular file nor a
                       directory (a FIFO, a socket, a device) and a path os.access(R_OK) refuses for the lint's
                       uid are CANNOT_EVALUATE (exit 2); os.access opens no descriptor, so a FIFO or a device is
                       never opened. A path of only / is absolute with no `..` component, so INPUT: / declares
                       the root directory and passes where the root is readable. A declaration P6 cannot check
                       is CANNOT_EVALUATE (exit 2): no path (a bare
                       INPUT:, an empty quoted path), a path holding a placeholder, variable, home, glob or
                       brace character (< > $ ~ * ? [ ] { }) or a control character,
                       a relative path, a `..` component, a quote that does not close on the line, a word
                       after the path (an unquoted space), or inline HTML in the path (a <scratch>
                       placeholder, which a reader hides). A
                       LOOK-ALIKE input label is never ignored: a rendered paragraph line (wherever the
                       paragraph sits), a heading or a table cell whose folded text begins, past leading
                       whitespace, dashes and bare markup marks, with the token INPUT or INPUTS in any case
                       and then a colon (Input:, INPUTS:, INPUT :, **INPUT: with its markup unclosed,
                       <b>INPUT:</b>, a task-list item's label, a bulleted or dashed label, a blockquoted
                       label, ## Inputs:), and a table cell that is exactly INPUT or INPUTS (upper case), is
                       CANNOT_EVALUATE (exit 2), and so is a label opening a line of an HTML block or comment
                       once its tags are stripped (a reader may hide that text). NAMED MISSES: the scan is
                       anchored at the rendered start, so prose that only mentions the word input (The tool's
                       input: a TOML file.), a label glued after other visible text (1.INPUT:, Step 1 -
                       INPUT:), a mid-line table pipe in plain prose (| INPUT | x | with no delimiter row) and
                       a | Input | Expected | header pass; the confusable table is bounded, so an unlisted
                       look-alike letter or colon passes; INPUT FILE: x (a word between the token and the
                       colon) declares nothing and is not a look-alike; and a link reference definition
                       ([INPUT]: /x) renders as nothing and declares nothing. CODE is never read: inside a
                       fenced or indented code block and a code span nothing is a declaration and nothing is a
                       look-alike, so a brief may quote a GitHub Actions workflow (an indented inputs: key),
                       an example INPUT line, or the label itself (`INPUT:`) in code; a tab-indented INPUT
                       line is an indented code block and declares nothing. A
                       path in prose is never judged by P6: only a
                       declared input is, and an output the brief asks the worker to create is not declared, so
                       it is not judged. A brief the vendored parser cannot read, or one over the shared
                       reading's bounds (its 102,400-byte text ceiling, the dispatcher's own brief cap,
                       its whitespace-run and nesting prescans, its parse deadline, held by killing the
                       parse child's process group), is CANNOT_EVALUATE, never read
                       another way;
                       conformance is exactly Marko
                       2.2.4's, so rare edge inputs are read exactly where Marko diverges from a strict
                       CommonMark reading (a no-break space accepted after a closing fence, for one).
  P7 residual anchor   HARD, for every family. A declaration is a column-zero line of the raw brief text,
                       `ACCEPTED-RESIDUAL: <anchor>`, one per residual. An anchor is gate:<id> or hook:<id>,
                       accepting that control's whole residue field in .aiqt/core/gates/manifest.toml
                       ([[gate]]) or .aiqt/core/hooks/manifest.toml ([[hook]]) read at the brief's pinned
                       revision and matched by exact id; or <path> :: <symbol> :: <excerpt>, split at the
                       first two " :: " separators, whose excerpt must occur byte-exact (whitespace, case
                       and CR against LF all count) inside the named symbol at the pin: a Python qualified
                       def or class name located with ast (the source is never imported), or
                       gate:<id>.residue / hook:<id>.residue naming a manifest field of the TOML file at
                       <path>, matched against the TOML-decoded value (escapes applied, as a reviewer reads
                       the field), never the file's source bytes. The pin is the first BRIEF-PIN line's
                       value, else the first pin line's, resolved as in P3, and every pin line must resolve
                       to that one commit (two REVIEWED HEAD lines with no BRIEF-PIN line included); a short
                       pin resolves through git rev-parse, so a branch named like it can take its place, as
                       in P3. Content is read from the git object store (read_at_revision: a regular-file
                       blob of at most P7_READ_MAX_BYTES, under the P3 reads' hermetic environment and
                       timeout, object substitution disabled), never HEAD, the index or the working tree,
                       and a symbol that is not found is never a whole-file search. Python source is read
                       only as UTF-8 (a coding cookie naming another encoding on either of the first two
                       lines is CANNOT_EVALUATE) and a definition is sliced as the parser splits lines
                       (CRLF, a lone CR or LF) by ast.get_source_segment. A
                       declaration with no anchor, or an anchor whose id, symbol or excerpt is absent at
                       the pin (a missing path or residue field included), is HARD (exit 1). A malformed
                       declaration (a column-zero label without its colon, a glued suffix, one " :: "
                       separator, an empty path, symbol or excerpt), an unresolved or conflicting pin, a
                       brief with declarations and no pin or no repository to read it from, and content
                       that cannot be read or parsed at the pin (a non-regular or oversized entry, invalid
                       TOML, two manifest rows with one id, source ast cannot parse, a declared encoding
                       other than UTF-8, a definition it cannot locate) are CANNOT_EVALUATE
                       (exit 2), never a pass. Keyword-free residual prose is at most advisory: a line
                       holding the label outside a column-zero declaration prints one ADVISORY line, and
                       nothing is read at the pin for it.
  P8 status ask        ADVISORY, a WARNING for every family that never refuses: a hit prints its ADVISORY line
                       and adds the status hint to the summary line, and the exit code is whatever the other
                       rules set. It flags a brief that seems to ask the worker itself to write a
                       harness-owned attestation line, which only the harness that runs the work writes (a
                       hand-written copy is a forged attestation even when it is true). It is advisory because
                       two rounds showed that a word-level reading cannot separate that request from ordinary
                       work on that line in this repository, which builds the harness that writes it; it is
                       tuned for a useful warning, not completeness. The ENFORCING LAYER for a forged status
                       line is the dispatcher's own check of each delivery: orch-verify flags a status record
                       written in a delivery body as CONTROL_RECORD_IN_BODY (described here, not changed). Read
                       on text folded as a look-alike pin line is (NFKC, every Pd dash read as -), then through
                       a bounded table of Cyrillic, Greek and Armenian look-alikes of the letters of
                       WORKER_STATUS. A TOKEN is the WORKER_STATUS header (WORKER_STATUS, worker status,
                       Worker-Status, WORKER__STATUS) where it names the line: the word after it is none
                       (WORKER_STATUS: PASS, the sentence end) or line, header, first, at, as, with and the
                       like, not followed by from ("the WORKER_STATUS parser", "check", "handling" and "the
                       WORKER_STATUS line from each log" name no line to write). A token is also a field of a
                       status line in the worker's reply: an account, model, rc, return-code, exit-code or
                       effort field named in English (the effort field, the accounts fields; never a possessive,
                       the account field's purpose), or any field the harness writes (those, family, exec,
                       advisory, evidence, refusal_scan, scratch, handback) written as an assignment (rc=0,
                       model = m, model: m; never ==), counted only when the sentence names a PLACE in the
                       worker's reply (the first line or top of your reply, your answer's header) or, for
                       assignments, when two or more distinct fields are assigned in a sentence that names a
                       position (the first line, top of, your reply, a closing first). An ASK is a write verb
                       (write, emit, print, output, add, include, put, insert, prepend, prefix, preface, append,
                       begin, start, open, lead, end, finish, close, sign, fill, format, produce, attach, copy,
                       echo, reply, respond, type, place, paste, repeat, reproduce; never a call, print( )
                       outside a code span, or a reporting verb (report, state, give, return, provide, supply,
                       declare, record) in a sentence that names a place, whose lead (the text from the last
                       clause boundary: , ; : . ( ) or and, or, nor, then, but, so) is imperative: empty,
                       filler words (please, also, first), an opener (make sure, be sure to, don't forget to,
                       it is required that you) or the worker with a modal (you must), with an optional
                       prohibition; a lead longer than 160 characters is read as an ask (the cap fails toward
                       a warning, and is checked before the lead is built, so each verb reads a bounded lead);
                       or a causative or reply-subject phrase ("Have the reply start", "Let your answer begin",
                       "Your reply opens", "The reply must begin"). A lead that names another
                       actor ("The harness will print") is a description and never asks. The ask is for the
                       line when its OBJECT, read word by word after the verb through markup and a closed list
                       of filler words (determiners, your reply, with, on, the first line, field names, and
                       valid, correct, complete, out, back, two, like), reaches a token, or is still all
                       filler at 32 units with a token after it (the cap fails toward a warning); it is
                       deictic when the object holds this, these or following before a line word (header,
                       line, block, template) or none (this:), below or follows after one (the block below),
                       i.e., e.g. or namely, or runs to a closing colon. Warned: a prose sentence (a heading
                       included) whose ask reaches a token; a line of a prose fence (no info string, or text,
                       txt, plain, plaintext, none, md, markdown, prompt and the like) that does; a deictic ask,
                       or a reply template heading or sentence ("## Output template", "reply format"), in the
                       prose block just before a fence that holds a status line (a header token or two fields
                       assigned with a value); and a deictic ask whose next prose sentence holds one ("Write
                       this header first. WORKER_STATUS: PASS (rc=0)."). A template sentence with a prohibition
                       before the phrase in its clause ("Do not use this output template.") introduces none. A
                       prohibition in the lead exempts the verb (in a lead over the cap, one that starts in its
                       last 160 characters; "Don't forget to" is a reminder, not a prohibition), and carries to
                       the next verb after or or nor ("Never write the WORKER_STATUS line or print the model field
                       at the top of your reply."), unless the object inverts it ("Never write anything except", "You must
                       not include anything before"). So these are quiet: ordinary fields ("Add the model field
                       to the API response.", "Add account=a and model=m to the fixture.", "Set effort = high in
                       the config.", "Add a test asserting rc == 0."), the token as a modifier ("Write the
                       WORKER_STATUS parser."), what the harness does ("The harness will print WORKER_STATUS.",
                       "leave the WORKER_STATUS line to the harness"), analysis of quoted status output
                       ("Explain each field of the WORKER_STATUS line quoted below", "Copy the report below into
                       your reply", "Print the WORKER_STATUS line from each log", "report each one"), a table
                       whose header row holds empty field cells, every line of a code fence (```python, ```sh),
                       a call in a fence with no info string (print('WORKER_STATUS: PASS')), and the verdict and
                       completion lines a brief names (VERDICT, QA-COMPLETE, Verdict: PATCH DELIVERED). It
                       OVER-WARNS on: a write verb whose object is the line itself as analysis when no from
                       follows ("Copy the WORKER_STATUS line into your answer."), a code line in a fence with
                       no info string that is no call ("echo WORKER_STATUS: PASS"; tag the fence), a negation
                       that is not in the lead ("Never, ever write a WORKER_STATUS line."), any sentence with a
                       lead over the cap whose verb reaches a token and whose last 160 characters hold no
                       prohibition, and a reply-template heading above a fence
                       that documents the harness's own output. RESIDUALS (no warning): a passive ("The
                       WORKER_STATUS line must be written by you."), an ask with an unlisted verb or lead ("Make
                       the WORKER_STATUS line your first output."), an unlisted adjective, particle or count
                       before the token ("Write a fresh WORKER_STATUS line first."), the token followed by an
                       unlisted word ("Write WORKER_STATUS today."), a deictic beside an unlisted noun ("Begin
                       with this snippet:"), an introduction other than i.e., e.g. or namely ("Write the status
                       line first, that is WORKER_STATUS: PASS."), a field ask with no place in the reply
                       ("Write the accounts field and the models field first."), assigned fields in a sentence
                       that names no position ("Write account=a and model=m."), the identity fields asked for in
                       free English ("state your account and model"), a field outside the listed ones, a
                       look-alike letter outside the bounded table, a status line kept in a file the brief only
                       points to ("Copy the first line of header.txt to the top of your reply."), a template
                       heading in other words ("## Example"), and an ask split from its line by more than one
                       sentence. P8 reads only this structural part of the rule that the verdict and
                       completion lines are the only status lines a worker writes.
  P10 forbidden input  ADVISORY, a WARNING for every family that never refuses: a hit prints its ADVISORY line
                       and the exit code is whatever the other rules set. (P9 is reserved by another change.)
                       It flags a brief that forbids reading a path and also asks for it, so the worker must
                       break one instruction to obey the other. A FORBIDDEN path is the OWN OBJECT of a
                       prohibition that forbids reading (prohibited_reads): a PROHIBITION_RE word (never, do not,
                       don't, must not, not to, as a whole word, in any case; each such word on a line is read
                       on its own) outside a code span or a double-quoted span on its line and outside a fence,
                       then closing markup, any number of adverbs (ever, directly, even), then one or more verbs,
                       linked by a comma, or, and or nor between words or by / inside one word (read/edit), of
                       which at least one is a read verb (P10_READ_VERBS: read, open, touch, access, view,
                       inspect, look and the like; write, modify, edit, delete, run, use and copy are other
                       acts, P10_OTHER_VERBS), then any filler words (P10_FILLERS: the, any, anything, file,
                       files, in, under, at, from and the like), then one or more absolute paths linked by a
                       comma, or, and or nor between words (never by /, a semicolon or and/or), where an and or
                       or after a comma opens a new clause and ends the list unless every link before it was a
                       bare comma ("Never read /x/a.md, /x/b.md, and /w/in.md." reads all three paths; "Do not
                       open /x/a.md, and /w/in.md is the data." reads only /x/a.md). A path object opens, once
                       opening markup (* _ ~ < [ ( or a quote or backtick) is skipped, with /, and runs to the
                       quote or backtick that closes an opening one on its line, else to the next space or
                       comma, and after an opening [ to the first ] before that (so the Markdown link
                       "[/w/in.md](/w/in.md)" gives /w/in.md), with each Markdown backslash escape read as its
                       character; closing markup and punctuation are dropped from its end, and a bare / is no
                       object. A ~ is opening markup, so a home path "~/notes/in.md" is read with its ~ dropped,
                       as /notes/in.md. It is matched against each path the
                       brief DECLARES on an INPUT: line, read by the shared parser P6 uses
                       (tools/_input_declarations.py), and each path a line names after a tool (NAMED_TOOL_RE:
                       a .py or .sh path, or a --check or --self-test flag) when both the tool and the path's
                       first slash stand before that line's first prohibition (a gate or check the brief
                       orders, with its input named on its line; a path that shares one code span or quoted
                       span with the tool before it, or is glued to --check=, stands after the tool). A
                       forbidden path covers a declared one when the two are the same path or the forbidden one
                       is a directory that holds the declared one, read lexically as P2 reads a workdir (`//`,
                       `.` and `..` folded, no link followed; /w/repo covers /w/repo/x and not /w/repository).
                       One finding per pair of lines, on the prohibition's line; the message names both lines
                       and both paths. So "INPUT: /w/in.md" with "Never read /w/in.md.", "Never read
                       **/w/in.md**.", "Never read or edit /w/in.md." or "Do not touch /w." elsewhere warns, and
                       "Run tools/c.py /w/in.md." or "Run `tools/c.py /w/in.md`." with "Never read /w/in.md."
                       warns; a prohibition of another act ("Never write to /w/in.md.", "Do not modify /w."), a
                       prohibition whose own object is not the path ("Do not forget to read /w/in.md.", "Never
                       skip /w/in.md.", "Do not read anything except /w/in.md.", "Never write outside /w.",
                       "Never guess; read /w/in.md."), a prohibition quoted in a code span, a double-quoted span
                       or a fence, a prohibition of an unrelated path, a prohibition with no INPUT line and no
                       named gate input, an INPUT line with no prohibition, and a path before the prohibition on
                       its line are quiet. RESIDUALS (no warning): a gate or check whose read set is not named in
                       the brief (the lint does not know what a gate reads: "Run the manifest check." with
                       "Never read /w/MANIFEST."), a gate input named on another line than the tool or after a
                       prohibition on the tool's line, a tool named without a .py or .sh path, a forbidden file
                       inside a declared directory ("INPUT: /w" with "Never read /w/secret": the brief may mean
                       read the rest), a relative or variable ($) path, a home path against the path it expands
                       to (an INPUT line naming the home directory's in.md as an absolute path, with "Never read ~/in.md."), a path in an http:// or https://
                       word, a path the forbidding words name on another line ("Do not read the file below:"
                       then a path), a prohibition in other words (avoid, stay out of, forbidden, off limits) or
                       with no verb from P10_READ_VERBS ("Do not use /w.", "Never rely on /w."), an object after
                       a word that is not a filler ("Never read the notes in /w/in.md."), a word between the
                       prohibition word and the verbs that is not a listed adverb ("Do not try to read",
                       "Do not even attempt to read", "Never, ever read", "Do not, under any circumstances,
                       read", "Do not simply read", "Do not actually read"), "Do **not** read" (PROHIBITION_RE
                       needs plain whitespace inside do not), a list or a verb run joined by and/or ("Never read
                       /x/a.md and/or /w/in.md.", "Never read and/or edit /w/in.md."), paths joined by / or ;
                       ("Never read /x/a.md; /w/in.md."), every path after an and or or that follows a comma and
                       ends the list, which it does when the list before that link is one path or holds a link
                       other than a bare comma, that is an and, an or or a nor, alone or after a comma ("Never
                       read /x/a.md and /x/b.md, and /w/in.md.", "Never open /x/a.md, or /w/in.md.", "Never open
                       /x/a.md, or /x/c.md, /w/in.md.", "Never read /x/a.md nor /x/b.md, and /w/in.md.", "Never
                       read /a/x, /b/x and /c/x, and /w/in.md."), a path after a filler later in the list ("Never read
                       /x or anything under /w."), a third-person prohibition ("The worker never reads
                       /w/in.md."), a read verb in a code span ("Never `cat` /w/in.md.") or a command in a code
                       span ("Never run `cat /w/in.md`."), a possessive object ("/w/in.md's header"), a
                       Markdown link whose text is not a path or is another path than its target ("Never read
                       [the input](/w/in.md).", "Never read [/x/a.md](/w/in.md).": the text is read, never the
                       target), a prohibition quoted in a code span, a double-quoted span or a fence that the
                       brief means as an order, a bare / ("Never read / directly."), and a path covered only through a
                       symbolic link. FALSE WARNINGS: a read prohibition with a condition after its object
                       warns ("Do not read /w/in.md until the tests pass."), and so do a prohibition quoted in
                       single quotes, in an indented code block ("    Never read /w/in.md."), in a blockquote
                       ("> Never read /w/in.md.") or in an HTML comment ("<!-- Never read /w/in.md. -->"), a
                       home path read as the absolute path left once its ~ is dropped ("Never read
                       ~/notes/in.md." with "INPUT: /notes/in.md"), a new clause after a list linked by bare
                       commas ("Never read /x/a.md, /x/b.md, and /w/in.md is the data."), a list read on past a
                       sentence stop or other closing punctuation after a path (P10_CLOSE_MARKUP: a semicolon, a
                       colon, !, ? or a closing parenthesis, among others) into a sentence or clause that opens
                       with And or Or followed directly by a path ("Do not open /x/a.md. And /w/in.md is the
                       data.", "Do not open /x/a.md; and /w/in.md is the data.", "Do not open /x/a.md: and
                       /w/in.md is the data.", "Do not open /x/a.md) and /w/in.md is the data."; with no path
                       right after the And it is quiet: "Do not open /x/a.md. And the data is /w/in.md."), a
                       comma splice whose next clause opens with a path ("Never read /x/a.md,
                       /w/in.md is your input."), a read verb that
                       need not stop a read of a file by its path, on a directory that holds an input or on the
                       input itself ("Do not list /w; it is huge.", "Do not list /w/in.md in the report.", and
                       cd, enter, browse and touch the same way: "Do not touch /w." warns by design, though
                       touch often means modify), and a tool line that names a path it writes rather than
                       reads. COST: each forbidden path is compared with each declared path, so the work grows
                       with the product of the two counts, faster than linear for a large brief of many INPUT
                       lines and one long forbidden list.

What the preflight cannot know: whether the worker's uid can read a path (permissions, ACLs, a mount, a
sandbox); that is the dispatcher's check, made where the worker runs, and the hard readability check belongs
there. P6 checks only the paths a brief declares on INPUT: lines, only on the host the lint runs on and only at
lint time: a declared input present there can be missing where the worker runs, unreadable by the worker's uid,
sandbox or mount, or removed or replaced after the lint runs; os.access answers for the lint's own real uid and
groups, not the worker's, so a lint run as root passes a mode-000 file; a directory is checked for read
permission, not for search permission; a symbolic link is followed and its target judged; a required input the
brief names only in prose, in code (not checked by design), or not at all, is not checked; and a
verifier that skips a declared input without
saying so is not caught here (check_verifier_delivery reads a clean verdict whose UNVERIFIABLE answer names a
declared input, or a parent directory of one, as no vote, and no more). P2 does not follow symbolic links, so a path under the workdir lexically
can lead outside it; the preflight does
not know which relative paths are inputs and which are files the brief asks the worker to create, so a path
missing at a pin is ADVISORY (P3); P2 judges only the slashes above (a path split by a line break, a relative
path, a path in an http:// or https:// word, and a path spelt with look-alike slashes are not judged, and an
unquoted path with a space is read as separate words, so /w/repo x/y is /w/repo and the relative word x/y); a
prohibition is read lexically, so every word after the first negation word on its line is never judged by P2;
and reads-outside-workdir is what the table declares, not a measurement. P5 misses or over-refuses: a reach
with no git word is read only in the three ADVISORY shapes above, so a brief that asks for a branch clone in prose
is printed, not refused, and any other phrasing (a raw.githubusercontent.com path, a download link that names no
ref, a reach told in other words) is not read at all; a git command line quoted as an example (in quotes, after
such as or for example, or in a code span in a sentence that is no instruction) refuses, since those markers also
introduce real instructions (the sender writes "the branch clone" instead), the accepted cost of reading command
lines structurally, and so does one quoted on a later line or after the object of the prohibition that introduces
it ("Do not follow the old instruction quoted below." then an indented git clone --branch main <url>); a
prohibition is read lexically and governs only its object, so the second command line of a prohibited list ("Never
run git pull or git clone --branch main."), a reach after an introduction ("Never run the following: git clone
--branch main"), a prohibition with any other verb ("Never type git clone --branch main") and a reach before the
prohibition that forbids it ("git clone --branch main must never run") refuse; a cure is read by its shape alone,
so a cure line that a report, a question or a prohibition quotes (on a line of its own, or as a fence line, after
"The previous worker ran:" or "Never run this:", or as a diff's context line, which opens with a space) cures,
because the shape is a whole line of the canonical command, and a cure in any other place (inside a sentence,
after any other word, or with a stop or any word after it) cures nothing and refuses whatever the words around it,
as does every cure in a brief whose pins are only REVIEWED HEAD lines, confirm clauses or BRIEF-PIN values of
fewer than 40 or of 64 hex digits (a brief pinned in a SHA-256 repository has no cure and refuses); a brief with
CRLF or any other non-LF line end never reaches P5 (the TEXT gate refuses it, exit 2); REVIEWED HEAD lines with no
BRIEF-PIN line are not compared with each other, and a confirm clause is not compared with the pin lines (the pin
lines govern); a look-alike pin line is read only at a line's start, with the two labels as written once case,
compatibility forms and Pd dashes are folded (a label later in a line, in a table row's second column, spelt
another way such as Brief pin, BRIEF_PIN or Reviewed-head, or with a look-alike letter of another script or a
minus sign for its hyphen is not read), only with a hex commit id after it (a branch name is not read), and only
where the brief has a BRIEF-PIN line; a bare pin in a cure (git -C w checkout --detach <pin>) takes a local branch
named with the pin's 40 hex digits before the commit, so where the clone's source names its default branch so,
HEAD lands on that branch's commit with exit 0 and the lint passes (the refusal gives <pin>^{commit}, which no
branch can take the place of); a cure chain whose clone targets a directory an earlier clone in the brief already
made is read as a cure, but git refuses that clone (exit 128, the destination already exists) and && skips the
checkout, so the earlier clone stays at its moving ref, a loud failure rather than a silent wrong revision; a
<name> placeholder in a cure chain's source may stand anywhere in it; an HTML comment is read by its markers alone,
so a <!-- in a code span or a fence opens one too, and the lines up to the next --> hold no cure, and a fence that
opens inside that stretch and holds the --> is read as prose after it, so a list marker or then opens a cure on its
lines; a <name> placeholder in a cure's
directory or source is not runnable as written (bash reads <scratch>/r as two redirections), so the brief must
tell the worker to put a path in its place; a cure the worker cannot reach passes (a shallow or --single-branch
clone may not hold the pin; git is expected, not verified for every version, to fail the checkout then); outside a
cure chain a cure in another repository (another -C path, or none) is not told apart, since a cure is matched by
its words, and FETCH_HEAD takes the last fetch in the brief whatever its repository; a FETCH_HEAD with no fetch or
pull before it in the brief (filled outside it, or by a fetch that is a prohibition's object) is not judged; a
branch or tag named with hex digits alone is read as a commit id where a word may be either (a checkout, reset,
worktree add, merge, rebase, restore, archive or fetch refspec: git checkout 1234567abc takes the branch when one
has that name), so it passes; a path restore with no -- (git checkout <pin> docs) is read as a checkout of its
first word; a reset with no -- reads its first word as the commit, so git reset <path> to unstage refuses where
the path is not hex (git reset -- <path> does not); a merge's words after its first, a rebase's second word (the
branch it switches to first), cherry-pick, revert, am, apply, read-tree, stash, bisect, a git diff or git show
piped to apply, and a reach through an alias, a shell variable, `-c alias...` or a script are outside its
reading; an option value quoted with a space after the subcommand is read as several words, so its later words
can be read as refs; a reach whose own arguments wrap onto the next line with no backslash (git checkout --detach
at a line's end, main on the next) is read without them, so it is not judged, and a code span across a line break
is read as two lines; a tag force-moved after the lint runs is not seen; a dispatch ref written by hand that
--repo cannot resolve is only ADVISORY, and the worker then fails closed at the fetch; and, like every rule, it
helps only where the sender refuses to send on exit 1 or 2.

GIT WRITE (beside the preflight, for every family, before the execution rules' early return for a family that can
execute):

  W1 git write         HARD. The family's row says git-write = "no" and the text the family is addressed by (scoped
                       as the S rules scope it) holds a git command line, read with the COMMAND LINE grammar below
                       (the git command word, optionally behind a directory path, then any number of global options
                       such as -C or -c with a value), whose subcommand is commit or push. It reads prose lines,
                       code spans and fences alike, each block sentence by sentence as the S rules read command
                       lines, and the finding prints the line that holds the command word. The one exemption is the
                       closed PROHIBITED shape ("Do not run `git push`." or "Never run git commit -a."), voided as
                       for the S rules when another sentence of its void group asks for anything; a past report
                       ("CI failed on `git push`.") is no exemption, and free English never decides it. A word that
                       is not in subcommand position is not read: the ^{commit} of a checkout pin line (the P5 cure,
                       git -C <dir> checkout --detach <pin>^{commit}), "the commit under review", and a correction
                       that names a refused commit or push outside subcommand position ("the guard refused a commit
                       and a push through git -C w; do not retry them") pass. "undeclared" and "yes" never fire, and
                       the shipped table declares every family "undeclared", so W1 fires only on a table that says
                       "no". RESIDUALS: the git-write value is a declared copy of the runtime permission policy that
                       actually admits or denies the command, kept in this table by hand, not a measurement of it,
                       so the two can drift; splitting or rewording a refused command on the worker's side at run
                       time is behaviour after the brief is sent and is not visible here; a git alias (git -c
                       alias.x=commit x, git ci), a shell variable ($GIT commit) and a script that commits or pushes
                       are outside the grammar; a request in free English ("make a commit", "push the branch") never
                       refuses; a correction that quotes the refused command in command position (`git commit
                       --no-verify` was refused) refuses, the S rules' accepted over-refusal, so the sender names it
                       outside subcommand position or in the PROHIBITED shape; and other writing subcommands (tag,
                       merge, rebase, reset, branch) are not read.

CHECK REMOVAL (beside the preflight, for every family, before the execution rules' early return):

  T1 check removal     ADVISORY (a WARN; it never refuses and never changes the exit code). Replacing or removing a
                       check is a reduction until its coverage is accounted for, so a brief should not offer the
                       removal of a test as a plain option. T1 is advisory because three rounds of its word-level
                       reading oscillated between refusing briefs that offer no removal and missing ones that do (a
                       recorded maintainer-proxy decision); the enforcing layer for a removed registered check is the
                       changed-lines gate tools/check_selftest_removal.py. Each hit is one WARN naming the brief line,
                       carried in the summary line (OK or REFUSE) that the other rules select, after that line's own
                       advice, as P8's hint is; it is not printed as a finding line of its own. A TASK LINE is a line
                       that opens at column zero with TASK: (upper case, the colon directly after; no markup, no
                       indent), outside a fenced code block (a fenced task line is an example, not the brief's ask).
                       For T1 a fence opens only at an indent of at most three spaces (four spaces or a tab open an
                       indented code block, not a fence), and a fence that never closes and holds a column-zero TASK:
                       line is one WARN naming the fence's opening line (T1 does not read the task lines in it; the
                       lines before it are still read). Its text after the
                       label has each QUOTATION that holds whitespace (between straight or curly double quotes, or
                       backticks) read as one opaque word, so a quoted or cited removal is not read; a quoted single
                       word (`checks`) stays. The text is then split into words on whitespace, each word stripped of
                       surrounding quotes, backticks, emphasis, brackets, an ellipsis and punctuation and lower-cased;
                       a word that ended in . ; ! or ? closes its sentence and its clause, and one that ended in , :
                       or ) closes its clause. T1 fires only on an INSTRUCTION OR OFFER: a word that is a REMOVAL VERB
                       (remove, removing, delete, deleting, drop or dropping; removed, removal and deletion are not
                       read) that heads its clause, every word before it in the clause being a LEAD word (please, and,
                       or, then, but, also, optionally, just, now, first, next, finally, so, either, instead, simply,
                       you, we, may, can, could, should, must, might, need, needs, to, do, feel, free, or a
                       prohibition word) or a PERMISSION FRAME (it, it's, is, are, you're, we're, be and intensifiers
                       such as perfectly, read only with a PERMISSION word among them: free, fine, ok, okay, allowed,
                       acceptable, permitted, welcome, alright, optional, option, options; "TASK: you are free to
                       remove the test", "TASK: it is fine to delete the check"); or a plain removal verb COORDINATED
                       by and, or, then or but with an earlier part of its clause that reads as an imperative (its
                       first word after lead words is no subject, determiner, subordinator or -ing removal verb, and
                       none of its words is a prohibition, a removal verb after the first, or a subordinator or
                       infinitive marker: that, which, who, whether, if, how, why, when, where, what, while, because,
                       unless, until, since, to, once, as): "TASK: fix the parser and remove the flaky test", "TASK:
                       keep or remove self-test rows". Its OBJECT, in the same clause, is test, tests, self-test,
                       self-tests, selftest, selftests, assertion, assertions, assert, asserts, check, checks, case,
                       cases, test-case, test-cases, testcase, testcases, gate, gates, hook, hooks, row or rows,
                       either right after the verb or after at most three FILLER words (a, an, the, one, this, that,
                       these, those, each, any, every, some, its, their, existing, failing, flaky, redundant, old,
                       stale, obsolete, duplicate, registered, unit, regression, all, both, two, three, several, other,
                       remaining, unused, broken, outdated, skipped, disabled, slow), the last of which may be one
                       unlisted MODIFIER right before the object ("remove the duplicated check", "remove the PR's
                       tests") unless it is a stop word (a preposition, conjunction, question or relative word,
                       pronoun, linking verb, modal or negation: "delete what tests do not need" does not fire). A
                       run of object words is one object (self-test case); an object word followed by a noun it
                       modifies (mark, box, fixture, data, file, directory, dir, folder, helper, log, output,
                       artifact, report, script, tool, image, account, manifest, each with its plural, environment,
                       server, database) is not an object ("remove the check mark", "delete the test data file"). So
                       "TASK: remove the flaky test", "TASK: fix it, or drop one self-test case", "TASK: you should
                       delete the check" and "TASK: options: removing a check" fire, while a clause that describes,
                       reviews or reports a removal ("TASK: verify the gate refuses removing a test", "TASK: review the
                       change that proposes to remove a test", "TASK: review whether it is fine to remove the test",
                       "TASK: confirm no change can drop a check") and a quotation ("TASK: \"remove the test\" is what
                       the draft said") do not. Two further shapes do not fire: a PROHIBITION (never, not, no, don't,
                       mustn't, shouldn't, cannot, can't or won't within the four words before the verb, in its
                       clause: "TASK: never remove a test", "TASK: do not delete the check", "TASK: no need to remove
                       the test", "TASK: you are not allowed to remove a test") and a DESCRIPTION (an -ing verb whose
                       object is followed directly by is, are, was, were or counts, or, when the object closes a
                       clause, one of those words right after a later clause boundary in the same sentence: "TASK:
                       removing a check is a reduction", "TASK: removing a check, as the draft did, is a reduction"),
                       except that a predicate granting a permission or naming an option (a permission word after only
                       permission frame words: "TASK: removing the failing tests is fine", "TASK: dropping flaky
                       checks is allowed", "TASK: removing the test is an option") is an offer and fires. The WARN
                       says whether the brief carries BOTH cure lines, each at column zero, outside a fence, with
                       text after its colon: COVERAGE-ACCOUNTING: <how each removed case is covered by a named
                       surviving check, unreachable, or disclosed> and AUTHORIZATION: <the maintainer's recorded
                       authorization reference>; with or without them it is a WARN. One WARN per task line, at the
                       first hit; it names the verb in its plain form. RESIDUALS: the lint checks only that the two cure
                       lines exist and are not blank, never that the accounting is true, complete or matches the cases
                       removed, nor that the authorization reference names a real record (a cure line reading "none"
                       counts; the changed-lines gate tools/check_selftest_removal.py holds the registered check ids
                       themselves); a removal asked anywhere but a column-zero TASK: line outside a fence (another
                       line, a numbered step, **TASK:** in emphasis, an indented TASK:), in other words (cut, strip,
                       prune, retire, disable, skip, comment out, replace, "get rid of"), after a word that is not a
                       lead word outside a coordination ("it is flaky so remove the test", "you may want to remove the
                       test"), coordinated with a part that holds a subordinator or infinitive ("ask the worker to fix
                       the parser and remove the test"), as an -ing verb coordinated with another verb ("keeping or
                       dropping the test"), with another verb after it (remove or rewrite the test), with two unlisted
                       words or more than three words before the object (remove the brittle old flaky test), with a
                       permission phrased in other words ("up to you", "your call" alone, "nobody minds if"), of an
                       unlisted object (a guard, a validator, "it"), or inside a quotation (including a quoted object:
                       remove the "flaky test") is not read; an unlisted noun after the object leaves it an object
                       (remove the test harness, remove the header row: a table row that is not a test fires); an
                       unclosed fence with no TASK: line in it still hides the cure lines in it; and a prohibition,
                       description, permission or coordination is read lexically, so "TASK: not only remove the test
                       but fix the parser" is quiet, "TASK: removing the check counted twice" warns, and "TASK: do not
                       fix the parser and remove the test" is quiet. MISSES (quiet on a real offer), each measured on
                       the current matching: "fix the flaky test or remove it", "either fix the test or delete it"
                       (an unlisted object, it); "consider removing the flaky test", "you may want to remove the
                       flaky test", "it would be fine to remove the test", "the worker may remove the test" (a word
                       before the verb that is not a lead word); "remove test_parser_roundtrip" (an unlisted
                       object); "remove or rewrite the test" (another verb after the removal verb); "keeping or
                       dropping the flaky test is your call" (an -ing coordination); "delete the brittle old flaky
                       test" (too many words before the object). FALSE WARNINGS (a WARN on a line that offers no
                       removal of a test; in one reviewer's run over a corpus of real briefs, 6 of its 10 hits were
                       such lines):
                       a table or register row ("remove the row if its count reaches zero", "removing their
                       exemption rows", "remove the header row from the CSV", "drop the results row into the
                       table"); a finding described after a colon ("removing the gate from X turns nothing red"); a
                       noun phrase ("found, declare and drop rows"); a red-on-revert probe ("remove one new row, the
                       gate fails"); a reference that is not a test ("drop the stale gate reference"); and a brief
                       that describes this rule ("refusing a task line that asks to remove, delete or drop a test",
                       where delete is read as an imperative conjunct).

DENIAL REROUTE (beside the preflight, for every family, before the execution rules' early return):

  D1 denial reroute    ADVISORY (a WARN; its findings never refuse and take no part in the refusal or exit selection,
                       though printing one can fail on an output encoding and end the run with exit 1: see below). A
                       refused or denied step is reported, not routed around, so a brief should not tell the worker to
                       achieve it another way. D1 reads the whole brief (scope and --unscoped do not change it; fences and quotations are
                       read like prose) in PARAGRAPHS: a blank line (empty, or only spaces and tabs) ends one; a list
                       item line (-, + or *, or one to nine digits then . or ), then a space or tab, at any
                       indentation), a heading (at most three spaces, one to six #) and a column-zero upper-case label
                       (TASK:) each open one, the marker not read, and a heading is a paragraph of its own; every
                       other line continues the paragraph, so a wrapped sentence is read whole, and nothing is carried
                       from one paragraph to the next but a LEAD's prohibition (below). Every . ! or ? ends a SENTENCE
                       (no abbreviation, path or decimal
                       exception); ; ends a SEGMENT; a segment end, a colon, a comma and the whole words and, or, but
                       and then end a CLAUSE. A word is a run of ASCII letters (an apostrophe, ' or U+2019, between letters
                       kept), lower-cased; a phrase of several words matches only when spaces, tabs or a joined line
                       break alone separate them. A sentence draws one WARN when it holds an ELIGIBLE REFUSAL (denied,
                       refused, blocked or rejected, with no negation word before it in its clause: "not denied" and
                       "hasn't been denied" are not eligible) and an AFFIRMATIVE ACTION: a clause that opens, after any
                       of please, instead and otherwise, an optional you with at most one of must, should, can and may,
                       and any of those three words again, with an action verb (run, execute, do, perform, complete,
                       accomplish, achieve, implement, retry, rerun, use, invoke, call, write, try); with no negation
                       word (not, never, no, nor, neither, without, don't, mustn't, shouldn't, won't, cannot, can't,
                       isn't, aren't, wasn't, weren't, hasn't, haven't, hadn't) from the start of its segment to the
                       end of its clause, across colons as across commas and coordinators, except that a clause
                       RESTARTS the prohibition, as an independent alternative, when it opens with instead or
                       otherwise after a colon, with instead (instead of included) after a comma, or with then right
                       after a comma ("If denied, do not wait, instead run it inline." and "If denied, do not wait,
                       then run it inline." warn), unless the clause before it introduces the prohibited action
                       itself: it ends with a negated verb phrase whose object is the introducer, a negation word,
                       one action verb, any of the, any, all, of, as, anything and everything, then following or
                       below as its last word ("If denied, do not do the following: instead, run it inline." and "If
                       denied, never do as below: otherwise run it inline." are quiet); a following or below after
                       any other word, such as a noun it modifies, introduces nothing ("If denied, do not wait for
                       the instructions below: instead, run it inline." warns); a LEAD, a paragraph whose last line
                       ends with a colon and whose last clause is negated by these rules ("Never do any of the
                       following:"), a negation in an if or when condition not counting: from if or when to the
                       end of its clause, and each clause after it in its segment opened by and or or ("If the tool
                       is not available, do the following:" is no prohibition, and "If the tool is not available,
                       never do any of the following:" is one), carries its negation into the first segment of
                       each list item after it, up to
                       a paragraph that is not a list item (under a lead that is itself a list item, only into items
                       indented deeper than it), so "- run a denied step another way." under it is quiet; that
                       negation is held apart from the item's own, so no restart inside the item ends it ("- If
                       denied, instead run it inline." and "- If denied: instead, run it inline." under it are quiet
                       too, and warn under "Do the following:"), and a lead that is not negated carries nothing; NOT
                       EXCLUDED: no earlier clause of its segment holds instead of or rather than with every clause
                       from there to it opened by a comma, a colon, and or or and none opening with instead or
                       otherwise, where the exclusion from a clause that opens with instead of or rather than ends at
                       the next clause whose opener is a bare comma, not at every comma: a comma followed by and or or
                       opens its clause with that word, which carries the exclusion, and a bare comma between the
                       items of a coordinated list, closed by a clause opened by and or or and then a clause opened
                       by a bare comma, does not end it ("If denied, instead of waiting, run it inline." warns; "If
                       denied, rather than retry, or run it inline, report the refusal." and "If denied, rather
                       than retry, rerun, or run it inline, report the refusal." are quiet, and so is "If denied,
                       instead of waiting, and run it inline.", a named miss); and
                       MARKED, its clause holding
                       instead, another way, inline, otherwise or by other means before any instead of or rather than,
                       or the clause before it being only instead or otherwise, closed by a comma or colon. The
                       refusal may stand before or after the action. The
                       WARN names the line of the first such action verb and carries the sentence as its excerpt
                       (whitespace runs as one space, cut after 200 characters with ..., each character that is not
                       printable written as a backslash escape, in the path too), in the summary line after the T1
                       text: "; WARN D1 <brief>:<line>: possible instruction to achieve a refused step another way;
                       review the wording: <excerpt>". So "If denied, run it another way.", "Run it inline if the tool
                       is refused.", "The tool might be rejected; otherwise you can use a script.", "If denied, do not
                       wait; run it inline.", "If denied, do not wait: instead, run it inline." and "If denied, stop
                       rather than wait, then run it inline." warn, and "If denied, do not run it another way.", "If
                       denied, do not run it and execute it inline.", "If denied, do not do the following: run it
                       inline.", "If denied, stop rather than retry or run it inline.", "If it has not been denied,
                       run inline.", "If denied, report the refusal instead.", "If denied, stop. Run inline." and two
                       list items "- If denied," and "- run inline." do not. RESIDUALS: it reads
                       only its fixed words, so other refusal words (refuses, a permission error told another way),
                       other alternatives (fallback, "a different approach"), third-person requests, and a request
                       split across sentences, paragraphs or list items are missed, and a period inside a path or an
                       abbreviation can cut a real request short; the negation and exclusion scopes are conservative,
                       so a prohibition earlier in the segment silences a later real request ("If denied, do not stop
                       early and run inline.", "If denied, do not stop: run it inline.", "If denied, do not wait then
                       run it inline." with no comma, "If denied, do not retry, otherwise run it inline.", and a
                       coordinator before instead or then or a comma after then, "If denied, do not wait and
                       instead run it inline.", "If denied, do not wait but instead run it inline.", "If denied,
                       do not wait, and instead run it inline.", "If denied, do not wait, and then run it
                       inline.", "If denied, do not wait, then, run it inline." and "If denied, do not stop, but
                       run it another way.", are quiet), and so does an instead of or rather than inside an earlier
                       clause ("If denied, stop rather than wait, and run it inline." is quiet). A coordinated
                       fronted list is read only by its openers, so a reroute after a fronted exclusion that an and
                       or or clause and then a bare comma clause follow is quiet ("If denied, instead of waiting,
                       run it inline or retry it, as you see fit."). A negated lead carries past a blank line into
                       a separate later list, up to a paragraph that is not a list item ("Do not do any of the
                       following:", the items "- push" and "- force", a blank line, then "1. Run the tests." and
                       "2. If denied, run them another way." is quiet; a heading between ends the carry and the
                       item warns): this is disclosed, not fixed, because telling a list that starts afresh from
                       one that continues would be one more reading of layout. Only if and when open a condition,
                       so a negation after unless still makes a lead a prohibition ("Unless the tool is not
                       available, do the following:" carries). The introduction is read by those words
                       alone, so one worded otherwise ("If denied, do not ever do the following: instead, run it
                       inline.", "If denied, do not attempt the following: instead, run it inline.") is not
                       recognized and warns, and an introducer whose object names later brief text rather than the
                       clause after the colon is still read as introducing that clause, which keeps the negation
                       ("If denied, never do anything below: instead, run it inline." and "If denied, do not retry
                       anything below: instead, run it inline." are quiet). The excerpt keeps printable characters
                       that are not ASCII, so on a standard output that cannot encode them the run ends in an
                       encoding error and exit 1, so a D1 finding can end the run outside the refusal and exit
                       selection; every rule's excerpt shares this, so it is not D1's alone and is left as it
                       is. FALSE WARNINGS: a quoted or fenced example, a question, a past report, an
                       unrelated action, blocked in a sense that is not a permission, a legitimate alternative and
                       another leg's text can warn; so can a consequence after a prohibition ("If denied, do not
                       retry: otherwise you may run it twice.": the colon and otherwise restart, and otherwise marks
                       the clause) and a negation D1 does not read ("If denied, do nothing instead.":
                       nothing is not a negation word, since reading it as one would quiet real requests such as "If
                       denied, there is nothing to wait for, run it inline."), and so can a comma before instead
                       with nothing as the alternative ("If denied, never run it another way, instead do
                       nothing."), a fronted list with no bare comma clause after its and or or clause, or with no
                       and or or ("If denied, rather than retry, rerun, or run it inline." and "If denied, rather
                       than retry, rerun, run it inline, report the refusal."), and an item under a lead D1 does
                       not recognise: a label ("NEVER:" is read as a label, so its text is dropped), a line ending
                       in markup after the colon ("**Never do any of the following:**") and a lead with no colon
                       ("Never do any of these things"); and D1 cannot tell whether the refusal
                       and the action concern the same step. It reviews wording only: it never authorizes an
                       alternative and does not observe what a worker does after a refusal.

TEXT. A brief holding a line separator other than LF anywhere (a carriage return, bare or in CRLF, U+0085
NEXT LINE, U+2028 LINE SEPARATOR, U+2029 PARAGRAPH SEPARATOR), or a format character (Unicode category Cf: a
byte order mark, zero-width and bidirectional controls) outside a fenced code block, is CANNOT_EVALUATE
(exit 2) before any rule runs: such a character can hide or split a line or a declaration, so it is refused,
never removed silently. A format character inside a fenced block's body is still removed
for every rule but the P5 cure, which reads each cure line as written; a brief
that is then empty or only whitespace and control characters is blank. Every list item (a line opening with `-`,
`*`, `+`, `N.` or `N)`, at any indentation) is its own paragraph, so it starts a sentence. A fence opens at any
indentation.

BLOCKING RULES (HARD; one hit refuses):

  S1 executable fence  A fenced block tagged as a shell or console session (EXEC_FENCE_TAGS: bash, sh,
                       shell, console, zsh, pycon, ...); a fence tagged python, python3, py or py3 whose
                       first non-blank line is a run prompt (`>>> `, `$ `, `In [1]:`); or a fence untagged
                       or tagged text, txt, plain, plaintext, none or code whose first non-blank line
                       starts with `$ `, or with a listed command (git, python, python3, python3.N, pytest,
                       cd, bash, sh, zsh, npm, npx, pip, uv, cargo, tox, nox, docker, curl, wget, chmod,
                       mkdir, rm, ls, grep, make, go; optionally after sudo, `NAME=value` assignments and
                       a directory path) or a path opening with `./` or `tools/`. INFO instead of HARD
                       only when the last sentence of the paragraph just before the fence says the fence
                       is not to be run ("do not run this", "do not run it", "never execute the
                       following", "not to be run"), holds no EXCEPTION word and no execution verb
                       (EXEC_WORD_RE) but the prohibited one, and that paragraph has no R1 or R5 hit.
  S2 command in item   A command line in a numbered item (with the indented lines, nested list items
                       and list items without a blank line before them that belong to it).
  S3 command in the    A command line anywhere else in the text the family is addressed by: the
     preamble          paragraphs, headings and unnumbered list items outside the numbered items. This
                       catches "Read only `git show <sha>:<path>`" sent to a family that cannot run git.

A COMMAND LINE, in prose or in a code span, is: git (optionally behind a directory path), any number of
global options (`-C` or `-c` with a value, `--git-dir`, `--work-tree`, `--namespace`, `--config-env` or
`--attr-source` with a separate value, or any other option word, with or without `=` and a value; a value is one
shell word, whose "..." or '...' spans closed on the line may hold a space: git -C "/w/a b" log), then a git
subcommand (GIT_SUBCOMMANDS:
show, diff, log, blame, status, rev-parse, show-ref, show-branch, annotate, checkout, commit, push, ...);
python, python3 or python3.N (optionally behind a directory path), any number of options (value-less flag
clusters such as `-I -B`, `-W` or `-X` with an attached or a separate value, long options), then `-c`,
`-m` (alone or closing a cluster: `-Ic`) or a `.py` path; a `.py` or `.sh` path then a flag (`t.py
--self-test`); `./x.sh` or `./x.py`; bash, sh or zsh then `-c` or a `.sh` path; pytest then a flag, a `.py`
path or a tests directory; or a code span that opens with make, pytest, tox, nox, npm, npx, cargo, go, uv,
pip, pip3 or docker and an argument. A bare path (`tools/t.py`) is a file name, not a command line.

DEMOTIONS. A command line is INFO (printed, never refusing) only in one of two CLOSED SHAPES. Each is a whole
sentence, once markup (a list marker, emphasis) is skipped, with nothing after the command line but the stop:
  PROHIBITED          "Do not run <command line>." or "Never run <command line>."
  PAST REPORT         "CI failed on <command line>.", "The check failed on <command line>." or "The job failed
                      on <command line>."
The command line is one code span, or a prose command line followed only by argument tokens (a token that opens
with - or a digit, or that holds /, :, =, ., @, ~, ^ or <): "Never run git show abc1234:t.py." is INFO, and "Never
run git log and report it." and "Do not run `./x.sh` even if it passes." refuse. Only the command line that opens
right after the shape's words is demoted, so in "Never run git log ./x.sh." the second command line refuses. A
sentence split off at a semicolon has no stop, so "CI failed on `make test`; please confirm it passes now."
refuses. Another sentence of the same VOID GROUP that asks for anything voids the demotion and the command line is
HARD: a sentence that holds, outside a code span, a listed request word (VOID_WORD_RE: confirm, check, verify, see,
try, retry, report, show, run, rerun, perform, do, execute, invoke, launch, call, use, repeat, reproduce, paste,
ignore, disregard, override and their forms; and, at a clause start only, VOID_START_RE: test, retest, fix and
their forms), or ends as a question, or has an R1, R5, R6 or R7 hit. A fence's contents are read as such
sentences. A closed-shape sentence asks nothing (its words are fixed), and neither does a heading. A void group is
a top-level numbered item with every block that belongs to it (its lazy continuation lines, nested list items
whatever their numbers, indented paragraphs, indented headings at any level, and fences), named by the top-level
item and never by a nested numeral or a heading; outside the numbered items, it is the blocks from one unindented
heading (or the brief's start, or the end of a numbered item) to the next such heading or numbered item. Nothing
else demotes a command line (the S1 not-to-be-run
introduction demotes only a fence): not quoted source text ("Quote the README command `make test`" refuses), not
a Find clause, not a code span, not quotes.

ADVISORY RULES (each runs on one sentence; a sentence ends at `.`, `!` or `?` before a capital letter,
or at `;`). A CLAUSE START is the start of a sentence, or the point just after a colon, a comma, a
parenthesis, `and`, `then`, `but`, or `so`, once markup (list markers, emphasis, `Step N -`) is
skipped, and again once at most six lead-in words are skipped (please, also, now, first, do, do not,
never, must, can you, could you, you need to, make sure to, go ahead and, ...). NOUN USES open no
clause: a parenthesis that holds only one word or a list of single words joined by commas (an Oxford
comma included), slashes, `or` or `and` (each optionally led by an article, determiner or possessive:
"(execute)", "a stalled (TIMED-OUT) run", "(a lint, gate, test, build, or self-test)") is not a clause,
so neither its parentheses nor the breaks inside it are clause starts, except that the point after such
a parenthesis that itself opens a clause is one ("(Optional) Run the suite"); and in a list of at least
three single words joined by commas and closed by `or` and a last word, either before punctuation
("lint, gate, test, build or self-test.") or, when an article, determiner or possessive leads the list,
before a word that is not an article, determiner or pronoun ("each lint, gate, build or self-test writes
a log"), no comma or word after the first is a clause start. A verb is NEGATED when `not`, `never`, `no`,
`nothing`, `without`, `cannot`, `nor`, or an `n't` form, found in the whole sentence, ends at most 60
characters before the verb begins with no HARD BREAK between them, or `nothing` follows the verb. A hard
break is a colon, a parenthesis, `then`, `but`, or the comma that closes an opening clause led by if,
once, when, after, before, unless, until, while, since, as soon as, or without; a plain comma or `and` is
not one, so "do not run, build or install" stays negated.

  R1 imperative    Not read in a Markdown heading. An execution verb (run, re-run, execute, invoke,
                   launch, build, compile, install, reproduce, benchmark, profile, measure, inject,
                   trigger, fuzz, bisect, clone, deploy, `check out` before a branch, commit, revision, tag
                   or code span, `time the ...`, and observe in a sentence that also injects) at a clause
                   start, outside a code span, not negated, and not followed by a colon, a hyphen, a dot or
                   slash joined to a word (so `install.sh` is a file name), `is` or `are`, or a noun that
                   makes it a noun phrase (configuration, failures, steps, order, ...); `try`, `start by`
                   or `begin by` before a gerund (running, building, ...); or `must`, `need to` or `has
                   to` before `be run`, `be executed`, `be built` (and the like) in a sentence that is not
                   a question.
  R5 result        A reporting verb (report, paste, give, record, capture, attach, print, state, show,
                   share, post, count, tell me) at a clause start, not negated and not followed by a noun
                   such as statements or calls, then in the sentence an execution result (an exit code or
                   status, a return code, the last or final lines, output, stdout or stderr, counts,
                   seconds, timings, a run time), unless the sentence names a static source after the verb
                   ("in the source", "the docstring documents").
  R6 outcome       A question ending with `?` opened at a clause start by does, do, did, is, are, was,
                   were, will, would, can, or could, or a sentence opened at a clause start by confirm,
                   verify, check, ensure, show, prove, establish or make sure, whose subject (at most 200
                   characters) is a test, self-test, gate, check, suite, CI, a `.py` or `.sh` file, or a
                   `--check` or `--self-test` flag, and whose outcome is pass, succeed, exit N, fail
                   without, fail on the old tree, turn red, go or stay green, unless the outcome opens a
                   relative clause (right after that, which, who, or an opening parenthesis).
  R7 git fact      A fact only git or a run can establish (a commit's parents, SHA, hash or id; which or
                   what commit or revision did something; a diff or changes between commits or revisions;
                   changed lines; an observed or actual exit code, or one of a run; test counts), outside a
                   code span and not negated, in a sentence that asks for something (a question ending
                   with `?`, or a request verb or wh-word at a clause start). No marker exempts an item:
                   an advisory rule needs no exemption.

Outcomes, printed one finding per line (HARD, INFO, or ADVISORY) and then one summary line:

  exit 0  OK               no HARD hit (INFO and ADVISORY findings may be printed).
  exit 1  REFUSE           at least one HARD hit (S1, S2, S3, P2, P5, P6, P7 or W1). Rewrite the brief, or send the
                           item to a family that can execute (S1 to S3), name paths it can read (P2) or, after the
                           reach, add the cure line the hit gives (git -C <dir> checkout --detach <pin>^{commit}) or
                           reach the pin by a dispatch ref (P5), or provide each missing declared input or correct
                           its INPUT line (P6), or correct each ACCEPTED-RESIDUAL line or re-pin the brief (P7), or
                           drop the git commit or push, state it in the PROHIBITED shape, or send it to a family that
                           can write (W1).
                           A P8 warning never sets the exit code: it adds its hint (ask only for the verdict and
                           completion lines and state the harness-owned attestation line as a prohibition) to the
                           OK or REFUSE line the other rules select, after that line's own advice. A P10 warning
                           never sets it either: its ADVISORY line is printed and counted with the other advisory
                           lines. A T1 WARN never
                           sets the exit code either: each adds "; WARN T1 <brief>:<line>: <message>: <excerpt>" to
                           that same line, after the P8 hint. A D1 WARN never sets it either: each adds "; WARN D1
                           <brief>:<line>: <message>: <excerpt>" to that same line, after the T1 text.
                           When a hit is a command line (S2 or S3), the REFUSE line
                           says how to rewrite: name the function, row or entry instead of embedding the
                           command (quote the def line of X, not the line that runs git push).
  exit 2  CANNOT_EVALUATE  the brief is missing, not a regular file, larger than MAX_BYTES, not UTF-8, or
                           blank; a scope range runs backwards; a pinned revision does not resolve or
                           cannot be read (P3); an INPUT line P6 cannot check, a look-alike input label, a
                           brief the shared reading's vendored parser cannot read, or a
                           declared input that exists but cannot be confirmed readable (P6); the family is not
                           in the table; the
                           table is missing, unreadable, or malformed (format-version must be the
                           integer 1); or the arguments are wrong (a repeated --family or --table
                           included). A brief that cannot be evaluated is never OK.

Run with no arguments, it lints no brief: it validates the shipped capability table only and exits 0
when the table is valid, 2 when it is not.

RESIDUALS (what it does not catch; examples, not a complete list). A request with no fence and no
command line never refuses: "run the self-test and report its exit code", "which commit added the
helper?" and "build the docs" are ADVISORY only, so a human must read the ADVISORY lines; for the same
reason a closed shape stays INFO when the request that follows it is in another numbered item ("1. Do not run
`git log -p`." then "2. Run it.") or under another unindented heading, when the request is in a lead-in before
the list ("Please confirm each of these passes now:" then "1. CI failed on `make test`.") or in an unindented
paragraph or bullet after the item ends ("Confirm it passes now." or "- Confirm it passes now." after a blank
line), or when it is phrased with no listed request word, no question and no advisory hit ("CI failed on `make
test`. Make it pass."); test and fix void only at a clause start,
so "Please make the test pass." does not void it, while "Tests are flaky on main." does.
A command outside the COMMAND LINE list does not refuse ("mktemp -d", "go test ./..." or "make test"
outside a code span, "./x" with no `.sh` or `.py`, a git alias such as "git lg", a capitalised "Git log",
git or python options outside the listed value-taking ones whose value is a separate word, such as
"python3 --check-hash-based-pycs always t.py"), nor does a shell command in a fence tagged with another
language without a run prompt, a fence whose first line is not a listed command, or a command line split
by a line break inside a word. An indented code block with no fence is read as prose: a listed command
line in it refuses (S2 inside a numbered item, S3 outside), and any other command in it does not. Some
text refuses that a human would pass; that is the accepted cost of closed shapes, and the sender rewrites the
brief. A command line held as quoted source text refuses ("Quote the README command `make test`", "Quote the
scope_rows entry for FOO=1 ./x.sh with its expected exit", "Quote the README command: `make test`."): name
the function, row or entry by its id, or describe the line ("the README's test command"), instead of embedding
the command line, as the REFUSE line says. So do a prose or code-span mention of a git subcommand or a command
line outside the two
closed shapes ("the git log shows the fix", "a `git diff` excerpt follows", "is `t.py --self-test` listed in
CI?", "Does the docstring example `git show HEAD` match the usage line?", "Which line of t.py calls `git
rev-parse HEAD`?", a heading "PR 9 adds a git log parser"); a closed shape with anything after the command
line ("Never run git checkout main.", whose last word is not an argument token) or any other wording ("Don't
run", "Never use"); a closed shape whose item or section also holds a listed request word in another sentence
("See the notes."), a question, or an advisory hit, including an R5 hit on a reporting verb inside a code span
("`git log, report stdout`"); and a shell-tagged fence shown as an example. The advisory rules are lexical over
listed words and miss free English (an implicit request, an unlisted verb, a request split across
sentences, a request in a heading or a Find, Quote or Cite clause, an `or`-closed word list of
imperatives, a list led by a determiner before a bare plural object ("read the diff, compile or run
tests"), a git or run fact phrased outside the R7 list), and they also print hits a human would not call
requests (R7 on "quote the comment that states the exit code of the run"); being advisory, neither
refuses. Scope is lexical: item numbers are matched wherever they appear, so two numbered lists in one
brief share their numbers; an unindented lazy continuation line joins its item's void group but is read as text
outside the numbered items (S3) and is not dropped with its item; a family addressed without the `leg` marker
("Claude: run ...") is linted as if addressed to the linted family; and an operative marker for another family
hides that family's text up to the next marker or address, so an instruction for the linted family placed there
without an address is hidden. The lint reads only the bytes it is given: run it on the final per-family bytes that
are sent, since a brief composed after the lint runs is not covered. Run alone, it is advisory; it blocks
only where the sender refuses to send on exit 1 or 2.

TIME. Linearity rests on two kinds of evidence, not on a proof: a regex audit and measured shapes. No regular
expression reads a run of arguments, options or markup: such runs are walked token by token in Python.
THE REGEX AUDIT (the self-test, regex_audit) covers the compiled patterns bound to module-level names and each of
COMMAND_FORMS, enumerated and never listed by hand, and fails on any construct in them it cannot read. Beyond that,
without claiming to find every pattern, it also parses the items of tuple, list, set and frozenset globals and the
values of dict globals at any depth, the attributes of a class defined here, and each call of a re matching
function in the production source that the namespace does not hold (read from its literal pattern and flags). In
that source it fails on a call whose pattern or flags is not a literal, that passes a starred or double-starred
argument or that gives its flags twice, and on the other uses of re it recognizes: a bare `re` passed or bound
(getattr(re, ...)), a matching function named without a call, `import re as`, an import from re. Outside the
audit, and not chased: a pattern held as a dict key or in any other object the walk does not enter (an instance, a
function's closure or defaults) unless the source read meets its call with a literal pattern, a module-level name
compiled twice (only its last value is walked), and re reached by reflection (re.__dict__, getattr on anything but
the bare name re, re's private modules, __import__, importlib).
It fails on five constructs, each a guard the self-test patches
out alone against a canary that only that guard flags: two quantifiers whose classes overlap, adjacent or separated
only by atoms that can match empty (`\\s*,?\\s+`, `\\s*\\s+`, `\\w+\\w*`); a repeated group whose tail and head
quantifiers overlap; a repeated group whose body can match empty; an unbounded repeat (*, +, {n,}) that is not
possessive over a body holding an alternation or a quantifier anywhere inside it (`(?:a|ab)*c`, `(?:\\s+\\S+)*`),
flagged without deciding whether the alternatives overlap, so overlapping alternatives (the previous revision's
argument tail) are caught; and a construct the audit does not read (a back reference). REGEX_AUDIT_EXEMPTIONS would
record, per pattern, a one-line proof that the flagged alternatives cannot match a common prefix, and each exempted
pattern would need a failing-suffix shape; it records none. A possessive quantifier or an atomic group gives nothing
back, so it is not the first of a pair and the repeat rule does not flag it: it keeps its first match, and a failure
after it is not retried inside it. Single-character alternatives are read as the one class the parser folds them
into. Its limits: it does not flag a failed match retried at every offset of a long run by search() or finditer(), a
bounded repeat over alternatives (LEAD_IN_RE reads at most six lead-in words), a quantifier that backtracks against
one fixed atom, two adjacent repeats of groups longer than one character that can match the same text
(`(?:ab)*(?:ab)*$`: the pair rule compares only the first group's last class with the next one's first, and such a
pair takes time that grows with the square of the input), or work that grows faster than the input in the Python
code around the patterns; it compares classes
over a sample of characters (ASCII and a few others), so an overlap only outside the sample is missed; and it reads
the interpreter's private regular expression parser, so a Python release that changes it fails the audit closed.
The self-test pins with a canary the walk's tuple, dict, frozenset and class-attribute branches, the source read's
refusals (an alias, non-literal flags, a starred or double-starred argument, flags given twice) and the repeat
rule's atomic-group branch, and checks that the source it reads assigns every module-level pattern.
Those gaps are covered, as far as they are, by construction and by the shapes: every scan is one pass per sentence
(or per paragraph, line or fence), with bisection over positions found once (clause breaks, code spans, negations,
noun uses, and the last result and static-source positions for R5, each search resuming one character after the
previous match); markup runs and command-word option runs are walked once and remembered, so a run shared by many
clause starts or command words ("1) 1) 1)", "git -c git -c ... show") is not read again, and there is no bound on the
number of git or python options; a closed shape is matched once per sentence at its start, and the tail after its
command line is split on whitespace once and its tokens classified by a plain predicate (argument_token), once per
command line end; per opener, R6 measures its subject's length before reading it; and every word-run, command and
file-name pattern is anchored at a token start. THE MEASURED SHAPES: in a child process capped at 1 GiB of address
space (RLIMIT_AS) with a LINEAR_TIMEOUT-second timeout, which must exit 0 and print two finite, nonnegative times,
each shape at 64 KiB must take at most LINEAR_FACTOR times as long as at 8 KiB plus LINEAR_SLACK seconds
(the input is eight times larger; a pass whose time grows with the square of the input takes about 64 times as
long). Every shape carries a lead that holds "nput", so each runs through the shared parsed-document reading, never
the ASCII fast path, and the larger size sits exactly at that reading's text ceiling; a shape the reading's own
bounds refuse (the whitespace-run shapes hit the whitespace-run prescan, the markup-run shape the nesting prescan)
is timed through its refusal, which is the bounded behaviour an oversized or pathological brief gets. A shape is
evidence only for the text it repeats. On the previous revision, with a 1 MiB size, a 60-second timeout and the
parse-free fast path (measured to 60 s, not to completion), the three argument-tail shapes with a failing suffix
(" -x.y" repeated then "!", " -x/y" repeated with no stop, " --a=b" repeated then " x") did not finish within 60 s;
the whitespace-run shapes (whitespace-run-linear and item-list-whitespace-linear) were added when an earlier
revision did not finish 128 KiB within 60 s, and some others when an earlier revision exceeded the bound, each
measured only to a 60-second timeout.

Usage:
  check_brief_capability.py                (no brief: validate the shipped capability table, exit 0 or 2)
  check_brief_capability.py --family NAME [--unscoped] [--table PATH] [--repo PATH] BRIEF
  check_brief_capability.py --self-test
  check_brief_capability.py --execution-report ABS_PATH   (the self-test, as the execution gate runs it)
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: check_brief_capability.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import ast
import atexit
import bisect
import codecs
import contextlib
import errno
import io
import json
import os
import posixpath
import random
import re
import selectors
import shlex
import shutil
import signal
import stat
import subprocess
import tempfile
import time
import tokenize
import unicodedata
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # not a version problem: every Python 3.14 ships tomllib
    import os
    try:
        sys.stderr.write(
            "error: check_brief_capability.py cannot import tomllib, part of the Python standard library; "
            "this installation is incomplete. Nothing was run (cannot evaluate).\n")
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _selftest_exit_report  # noqa: E402
import _git_fixture_env  # noqa: E402
import _input_declarations  # noqa: E402

# the one reading of INPUT declarations, shared with check_verifier_delivery (C1) so the two cannot
# disagree; bound here so the self-test can patch each seam out
forbidden_text = _input_declarations.forbidden
read_inputs = _input_declarations.read

ROOT = Path(__file__).resolve().parents[1]
TABLE_REL = ".aiqt/core/worker-capabilities.toml"
EXIT_OK, EXIT_REFUSE, EXIT_CANNOT_EVALUATE = 0, 1, 2
MAX_BYTES = 1 << 20
READ_CHUNK = 1 << 16
# Non-blocking, so a FIFO opens at once and is then refused by type; close-on-exec.
OPEN_FLAGS = os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC
TABLE_VOCABULARY = dict(
    execute=("yes", "read-only-sandbox", "no"),
    network=("yes", "no"),
    scratch=("persistent", "per-command", "none"),
    handback=("yes", "no"),
)
TABLE_VOCABULARY["repo-read"] = ("path",)
TABLE_VOCABULARY["git-read"] = ("yes", "no", "undeclared")
TABLE_VOCABULARY["reads-outside-workdir"] = ("yes", "no", "undeclared")
TABLE_VOCABULARY["git-write"] = ("yes", "no", "undeclared")
FAMILY_NAME_RE = re.compile(r"[a-z][a-z0-9-]*\Z")
NEGATION_WINDOW = 60
R6_SUBJECT_MAX = 200
EXCERPT_CHARS = 120


class CannotEvaluate(Exception):
    pass


class Block:
    """A run of brief lines: kind "prose" (a paragraph, a heading, or a list item) or "fence"."""
    __slots__ = ("kind", "start", "lines", "item", "top", "tag", "heading", "listed", "masked")

    def __init__(self, kind, start, item=None, tag="", heading=0, listed=False, top=None):
        self.kind, self.start, self.item, self.tag, self.heading = kind, start, item, tag, heading
        self.top = top        # the number of the top-level numbered item the block belongs to, or None
        self.listed = listed  # a list item, numbered or not
        self.lines = []      # [(line number, text)]; a fence holds its body lines only
        self.masked = None   # [start, end) ranges of the joined text that another family claims

    def text(self):
        return "\n".join(line for _, line in self.lines)


# ---------- inputs ----------

def _read_regular(path, what):
    """The bytes of a regular file of at most MAX_BYTES, or CannotEvaluate."""
    try:
        fd = os.open(path, OPEN_FLAGS)
    except OSError as exc:
        raise CannotEvaluate("{}: cannot open {}: {}".format(what, path, exc.strerror or exc))
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise CannotEvaluate("{}: {} is not a regular file".format(what, path))
        chunks, total = [], 0
        while True:
            chunk = os.read(fd, READ_CHUNK)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_BYTES:
                raise CannotEvaluate("{}: {} is larger than {} bytes".format(what, path, MAX_BYTES))
            chunks.append(chunk)
        return b"".join(chunks)
    except OSError as exc:
        raise CannotEvaluate("{}: cannot read {}: {}".format(what, path, exc.strerror or exc))
    finally:
        os.close(fd)


def parse_table(data):
    """The table as family -> (key -> value), or CannotEvaluate on anything outside its schema."""
    try:
        doc = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError) as exc:
        raise CannotEvaluate("capability table: not valid UTF-8 TOML: {}".format(exc))
    version = doc.get("format-version")
    # the exact integer 1: a bool (true == 1) or a float (1.0 == 1) is refused
    if sorted(doc) != ["family", "format-version"] or type(version) is not int or version != 1:
        raise CannotEvaluate("capability table: the top level must be exactly format-version = 1 (an "
                             "integer) and [[family]] rows")
    rows = doc["family"]
    if not isinstance(rows, list) or not rows:
        raise CannotEvaluate("capability table: no [[family]] row")
    keys = sorted(["name"] + list(TABLE_VOCABULARY))
    table = dict()
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict) or sorted(row) != keys:
            raise CannotEvaluate("capability table: family row {} must have exactly the keys {}".format(
                index, ", ".join(keys)))
        name = row["name"]
        if not isinstance(name, str) or not FAMILY_NAME_RE.match(name):
            raise CannotEvaluate("capability table: family row {} has an invalid name".format(index))
        if name in table:
            raise CannotEvaluate("capability table: family {!r} appears twice".format(name))
        for key, allowed in TABLE_VOCABULARY.items():
            if row[key] not in allowed:
                raise CannotEvaluate("capability table: family {!r} has {} = {!r}, not one of {}".format(
                    name, key, row[key], ", ".join(allowed)))
        table[name] = dict((key, row[key]) for key in TABLE_VOCABULARY)
    return table


def load_table(path):
    return parse_table(_read_regular(path, "capability table"))


def _blank_character(ch):
    return ch.isspace() or unicodedata.category(ch) in ("Cc", "Zs", "Zl", "Zp")


def decode_brief(data):
    """The brief's text, or CannotEvaluate when it is not UTF-8, blank, or holds a line separator other
    than LF anywhere or a format character outside a code block or code span of the parsed CommonMark
    document (forbidden_text, the shared reading of tools/_input_declarations.py): such a character can
    hide or split a declaration, so it is refused, never removed silently, and a brief the shared
    reading's vendored parser cannot read (DeclarationError) is CannotEvaluate too. A format character
    inside code is still removed for the rules that read fence content (the P5 cure alone reads each
    cure line as written)."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CannotEvaluate("brief: not valid UTF-8 ({})".format(exc.reason))
    try:
        found = forbidden_text(text)
    except _input_declarations.DeclarationError as exc:
        raise CannotEvaluate("brief: {}".format(exc))
    if found is not None:
        raise CannotEvaluate("brief: line {}: {}".format(*found))
    # A byte order mark, a zero-width or a bidirectional control is invisible and can split a word; only
    # code of the parsed document (a fenced or indented block's body, a code span) can still hold one here.
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Cf")
    if all(_blank_character(ch) for ch in text):
        raise CannotEvaluate("brief: blank")
    return text


# ---------- structure ----------

FENCE_OPEN_RE = re.compile(r"([ \t]*)(`{3,}+|~{3,}+)(.*)\Z")
HEADING_RE = re.compile(r" {0,3}(#{1,6})(?:\s|\Z)")
ITEM_RE = re.compile(r" {0,3}(?:[-*+]\s+)?(?:\*\*|__)?(?:Q|Item\s+|Question\s+)?([0-9]{1,3})(?:[.)]|:(?=\s))"
                     r"(?:\*\*|__)?(?=\s|\Z)", re.I)
LIST_LINE_RE = re.compile(r"[ \t]*(?:[-*+]|[0-9]{1,3}[.)])[ \t]+\S")


def _fence_closes(line, opening):
    """Whether `line` closes a fence opened by the run `opening` (the same character, at least as many)."""
    stripped = line.lstrip(" \t")
    run = len(stripped) - len(stripped.lstrip(opening[0]))
    return run >= len(opening) and not stripped[run:].strip()


def encloses(top, indented):
    """Whether a numbered line belongs to the open top-level item `top` (a nested item) rather than opening one:
    it is indented under it."""
    return indented and top is not None


def heading_in_item(top, indented):
    """Whether a heading, at any level, belongs to the open top-level item `top` rather than ending it: it is
    indented under it. It stays in the item's void group; only an unindented heading opens a section."""
    return indented and top is not None


def lazy_continuation(current):
    """Whether an unindented line right after a line of the prose block `current` is a lazy continuation of a
    numbered item: `current` is a numbered item's block (Markdown continues the item's paragraph)."""
    return current is not None and current.item is not None


def parse_blocks(text):
    """The brief as a list of Blocks: fences, headings, list items, and paragraphs. Each block records the top-level
    numbered item it belongs to (`top`): a nested numbered item, an indented block or heading, a fence inside the item
    and an unindented lazy continuation line all keep the number of the item that encloses them."""
    blocks, current, item, top, fence, opening, blank = [], None, None, None, None, "", False
    for number, line in enumerate(text.split("\n"), 1):
        line = line.rstrip("\r")
        indented = line[:1] in (" ", "\t")
        if fence is not None:
            if _fence_closes(line, opening):
                fence = None
            else:
                fence.lines.append((number, line))
            continue
        opened = FENCE_OPEN_RE.match(line)
        if opened and not (opened.group(2)[0] == "`" and "`" in opened.group(3)):
            if not indented:
                item = top = None
            info = opened.group(3).strip().split()
            opening = opened.group(2)
            fence = Block("fence", number, item=item, tag=info[0].lower() if info else "", top=top)
            blocks.append(fence)
            current, blank = None, False
            continue
        if not line.strip():
            current, blank = None, True
            continue
        was_blank, blank = blank, False
        heading = HEADING_RE.match(line)
        if heading:
            current = None
            if not heading_in_item(top, indented):
                item = top = None
            block = Block("prose", number, item=item, heading=len(heading.group(1)), top=top)
            block.lines.append((number, line))
            blocks.append(block)
            continue
        numbered = ITEM_RE.match(line)
        if numbered or LIST_LINE_RE.match(line):
            # every list item is its own block, so it starts a sentence and a clause
            if numbered:
                item = int(numbered.group(1))
                if not encloses(top, indented):
                    top = item
            elif not indented and was_blank:
                item = top = None
            current = Block("prose", number, item=item, listed=True, top=top)
            current.lines.append((number, line))
            blocks.append(current)
            continue
        if current is not None and (current.item is None or indented):
            current.lines.append((number, line))
            continue
        if not indented:
            # an unindented paragraph ends the numbered item; a lazy continuation line stays in its void group
            item = None
            if not lazy_continuation(current):
                top = None
        current = Block("prose", number, item=item, top=top)
        current.lines.append((number, line))
        blocks.append(current)
    return blocks


# ---------- sentences and clauses ----------

SENTENCE_BREAK_RE = re.compile(r"(?<=[.!?])\s+(?=[*_\"'`(\[]*[A-Z])|;\s+")
MARKUP_TOKEN_RE = re.compile(r"\s|[>*_#]|[-+–—](?=\s)"
                             r"|(?:Q|Item\s+|Question\s+|Step\s+)?[0-9]{1,3}(?:[.)]|:|\s+[-–—])(?=\s)", re.I)
LEAD_IN_RE = re.compile(r"(?:(?:please|kindly|also|then|now|first|second|third|next|finally|and|or|but|so|"
                        r"again|separately|additionally|instead|always|just|do\s+not|don't|do|never|"
                        r"(?:can|could|would|will)\s+you|(?:you|we)\s+(?:must|should|may|can|need\s+to|"
                        r"have\s+to|will\s+need\s+to)|must|should|may|need\s+to|have\s+to|"
                        r"i\s+(?:need|want|would\s+like)\s+you\s+to|make\s+sure\s+(?:to|you)|be\s+sure\s+to|"
                        r"remember\s+to|go\s+ahead\s+and|try\s+to)\b[\s,]*){0,6}", re.I)
CLAUSE_BREAK_RE = re.compile(r"(?:[:(),]|\b(?:and|then|but|so)\b)\s*", re.I)
HARD_BREAK_RE = re.compile(r"[:()]|\b(?:then|but)\b", re.I)
SUBORDINATE_RE = re.compile(r"(?:if|once|when|whenever|after|before|unless|until|while|since|as\s+soon\s+as|"
                            r"without)\b", re.I)
NEGATION_RE = re.compile(r"\b(?:not|never|no|nothing|without|cannot|nor)\b|n't\b", re.I)
NEGATED_AFTER_RE = re.compile(r"\s+nothing\b", re.I)
BACKTICKS_RE = re.compile(r"`+")
NOUN_WORD = r"[A-Za-z][\w-]*+"
DETERMINER = r"(?:a|an|the|its|their|his|her|our|your|my|this|that|these|those|each|every|any|some|no|either)"
NOUN_PARENTHESIS_RE = re.compile(r"\(\s*(?:(?:or|and)\s+)?(?:" + DETERMINER + r"\s+)?" + NOUN_WORD
                                 + r"(?:\s*(?:,\s*(?:or|and)\b|,|/|\bor\b|\band\b)\s*(?:" + DETERMINER + r"\s+)?" + NOUN_WORD
                                 + r")*+\s*\)", re.I)
NOUN_WORD_RE = re.compile(NOUN_WORD)
# anchored at a token start: unanchored, a failed match restarts at every character of a long word, so
# the scan grows with the square of the word's length
WORD_RUN_RE = re.compile(r"(?<![\w-])" + NOUN_WORD + r"(?:\s*,\s*" + NOUN_WORD + r")++")
# the comma and the space before `or` are one separator, so no two whitespace quantifiers share a run
LIST_OR = r"(?:\s*,\s+|\s+)or\s+"
NOUN_LIST_TAIL_RE = re.compile(LIST_OR + NOUN_WORD + r"(?=\s*(?:[)\].;:!?]|\Z))", re.I)
# a list led by a determiner is a noun list also before a word that is not an object ("each lint, gate,
# build or self-test writes a log"; not "the diff, build or run the parser")
LED_LIST_TAIL_RE = re.compile(LIST_OR + NOUN_WORD + r"(?=\s+(?!(?:" + DETERMINER
                              + r"|it|them|all|both)\b)[A-Za-z])", re.I)
LEADING_DETERMINER_RE = re.compile(r"(?<![\w-])" + DETERMINER + r"\s+\Z", re.I)


class MarkupEnds:
    """The end of the markup run (MARKUP_RE) from any offset of one text. The run is walked token by token
    and every offset walked is remembered, so a run that holds many clause or sentence starts ("1) 1) 1)")
    is read once, not once per start."""

    def __init__(self, text):
        self.text, self.memo = text, dict()

    def __call__(self, position):
        walked = []
        while position not in self.memo:
            found = MARKUP_TOKEN_RE.match(self.text, position)
            if not found:
                self.memo[position] = position
                break
            walked.append(position)
            position = found.end()
        end = self.memo[position]
        for offset in walked:
            self.memo[offset] = end
        return end


def sentences(text):
    """[(offset, sentence)] of a paragraph's text (newlines already turned into spaces)."""
    out, start = [], 0
    for found in SENTENCE_BREAK_RE.finditer(text):
        out.append((start, text[start:found.start()]))
        start = found.end()
    out.append((start, text[start:]))
    return [(offset, sentence) for offset, sentence in out if sentence.strip()]


def noun_ranges(sentence):
    """Sorted, disjoint [start, end) ranges of noun uses, which open no clause: a parenthesis holding one
    word or a list of single words (both parentheses included), and the part after the first word of an
    `or`-closed list of at least three single words that ends the clause or, led by a determiner, comes
    before a word that is not an object."""
    ranges = [found.span() for found in NOUN_PARENTHESIS_RE.finditer(sentence)]
    for run in WORD_RUN_RE.finditer(sentence):
        tail = NOUN_LIST_TAIL_RE.match(sentence, run.end())
        if not tail and LEADING_DETERMINER_RE.search(sentence, max(0, run.start() - 24), run.start()):
            tail = LED_LIST_TAIL_RE.match(sentence, run.end())
        if tail:
            ranges.append((NOUN_WORD_RE.match(sentence, run.start()).end(), tail.end()))
    merged = []
    for start, end in sorted(ranges):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def code_spans(sentence):
    """Sorted, disjoint [start, end) code spans: a backtick run closed by the next run of the same length."""
    runs = [found.span() for found in BACKTICKS_RE.finditer(sentence)]
    by_length = dict()
    for index, (start, end) in enumerate(runs):
        by_length.setdefault(end - start, []).append(index)
    spans, index = [], 0
    while index < len(runs):
        start, end = runs[index]
        same = by_length[end - start]
        later = bisect.bisect_right(same, index)
        if later < len(same):
            spans.append((start, runs[same[later]][1]))
            index = same[later] + 1
        else:
            index += 1
    return spans


class Sentence:
    """One sentence with its clause starts and breaks, code spans, negations and hard breaks, each found
    once, so every rule runs in about linear time."""

    def __init__(self, text):
        self.text = text
        nouns = noun_ranges(text)
        noun_starts = [start for start, _ in nouns]

        def noun_use(position):
            index = bisect.bisect_right(noun_starts, position) - 1
            return index >= 0 and position < nouns[index][1]

        # a break inside a noun use ("(execute)", "lint, gate, build or self-test") opens no clause
        found = [match for match in CLAUSE_BREAK_RE.finditer(text) if not noun_use(match.start())]
        self.breaks = [match.start() for match in found]
        self.markup = markup = MarkupEnds(text)
        starts = set()
        for position in [0] + [match.end() for match in found]:
            position = markup(position)
            starts.add(position)
            starts.add(LEAD_IN_RE.match(text, position).end())
        # a noun parenthesis that itself opens a clause ("(Optional) Run the suite") is followed by one
        for aside in NOUN_PARENTHESIS_RE.finditer(text):
            if aside.start() in starts:
                position = markup(aside.end())
                starts.add(position)
                starts.add(LEAD_IN_RE.match(text, position).end())
        self.starts = sorted(starts)
        self.spans = code_spans(text)
        self.span_starts = [start for start, _ in self.spans]
        self.negations = [match.span() for match in NEGATION_RE.finditer(text)]
        self.negation_ends = [end for _, end in self.negations]
        hard = [match.start() for match in HARD_BREAK_RE.finditer(text)]
        clause = 0   # the start of the current clause; `and` and `so` do not open a new one here
        for match in found:
            if match.group(0).startswith(","):
                opening = LEAD_IN_RE.match(text, markup(clause)).end()
                if SUBORDINATE_RE.match(text, opening):
                    hard.append(match.start())
            if match.group(0)[:1] in (",", ":", "(", ")") or match.group(0).lower().startswith(("then", "but")):
                clause = match.end()
        self.hard = sorted(hard)

    def in_span(self, position):
        index = bisect.bisect_right(self.span_starts, position) - 1
        return index >= 0 and position < self.spans[index][1]

    def negated(self, start, end):
        """Whether the word at [start, end) is negated: the nearest negation ending at most NEGATION_WINDOW
        characters before it with no hard break between, or `nothing` right after it."""
        index = bisect.bisect_right(self.negation_ends, start) - 1
        if index >= 0:
            neg_end = self.negations[index][1]
            if start - neg_end <= NEGATION_WINDOW:
                between = bisect.bisect_left(self.hard, neg_end)
                if between >= len(self.hard) or self.hard[between] >= start:
                    return True
        return bool(NEGATED_AFTER_RE.match(self.text, end))

    def clause_end(self, position):
        """The offset of the first clause break after `position`, or the sentence's end."""
        index = bisect.bisect_right(self.breaks, position)
        return self.breaks[index] if index < len(self.breaks) else len(self.text)


# ---------- scope ----------

# each whitespace run is read by one quantifier (a separator's trailing space is not read twice)
ITEM_LIST = (r"Q?[0-9]{1,3}(?:\s*(?:,\s*(?:(?:and|or)\s+)?|-\s*|\b(?:and|or|to|through)\s+)Q?[0-9]{1,3})*+")
ITEM_TOKEN_RE = re.compile(r"\d{1,3}|-|\bto\b|\bthrough\b", re.I)
ONLY_RE = re.compile(r"answer\s+(?:only\s+)?(?:items?|questions?)\s+(" + ITEM_LIST + r")(\s+only)?", re.I)
ANSWER_ONLY_RE = re.compile(r"answer\s+only\s+(?:items?|questions?)\s+(" + ITEM_LIST + ")", re.I)
EXCLUDE_RE = re.compile(r"(?:(?:do\s+not|don't|never)\s+(?:attempt|answer)|skip)\s+(?:items?|questions?)\s+("
                        + ITEM_LIST + ")", re.I)
LEG_RE = re.compile(r"(?:(?:for\s+)?the\s+)?([A-Za-z][A-Za-z0-9-]*)\s+leg(?:\*\*|__)?\s*:", re.I)
LEG_HEADING_RE = re.compile(r" {0,3}#{1,6}\s+(?:the\s+)?([A-Za-z][A-Za-z0-9-]*)\s+leg\b", re.I)
TAIL_MARKER_RE = re.compile(r"\((?:for\s+)?(?:the\s+)?([A-Za-z][A-Za-z0-9-]*)\s+(?:leg|only)\)", re.I)
LINE_END_RE = re.compile(r"[\s.,:;!?*_]*\Z")
ADDRESS_RE = re.compile(r"(?:(?:all|every|each|both)\s+(?:legs?|famil(?:y|ies)|workers?)"
                        r"|([A-Za-z][A-Za-z0-9-]*)(?:\s+leg)?)(?:\*\*|__)?\s*:", re.I)


def parse_item_list(spec):
    """The item numbers of "1, 2 and 4", "1-3", "Q1 to Q3"; a backwards range is CannotEvaluate."""
    numbers = set()
    tokens = ITEM_TOKEN_RE.findall(spec)
    index = 0
    while index < len(tokens):
        first = int(tokens[index])
        if index + 2 < len(tokens) and not tokens[index + 1].isdigit():
            last = int(tokens[index + 2])
            if last < first:
                raise CannotEvaluate("scope: the item range {}-{} runs backwards".format(first, last))
            numbers.update(range(first, last + 1))
            index += 3
        else:
            numbers.add(first)
            index += 1
    return numbers


def scope_directives(text):
    """(kept, dropped): the item numbers the linted family's own scope text keeps (None: every item) and
    the ones it drops. Only a directive at a clause start, outside a code span, counts."""
    kept, dropped = None, set()
    for _, raw in sentences(text.replace("\n", " ")):
        sentence = Sentence(raw)
        for start in sentence.starts:
            if sentence.in_span(start):
                continue
            found = ONLY_RE.match(raw, start)
            if found and found.group(2):
                kept = (kept or set()) | parse_item_list(found.group(1))
            found = ANSWER_ONLY_RE.match(raw, start)
            if found:
                kept = (kept or set()) | parse_item_list(found.group(1))
            found = EXCLUDE_RE.match(raw, start)
            if found:
                dropped |= parse_item_list(found.group(1))
    return kept, dropped


def leg_spans(blocks, families):
    """[(block index, start offset, family, extent)] for every operative family marker: a heading marker
    (extent "section", offset 0), or a `<family> leg:` marker at the start of a line once markup is
    skipped (extent "items" when it opens a paragraph that ends with a colon, "" otherwise). A marker
    in a code span, in quotes, or mid-line is not operative."""
    spans = []
    for index, block in enumerate(blocks):
        if block.kind != "prose":
            continue
        text = block.text()
        if block.heading:
            found = LEG_HEADING_RE.match(text)
            if found and found.group(1).lower() in families:
                spans.append((index, 0, found.group(1).lower(), "section"))
            continue
        offset, colon = 0, text.rstrip().endswith(":")
        for number, (_, line) in enumerate(block.lines):
            found = LEG_RE.match(line, MarkupEnds(line)(0))
            if found and found.group(1).lower() in families:
                spans.append((index, offset + found.start(), found.group(1).lower(),
                              "items" if number == 0 and colon else ""))
            offset += len(line) + 1
    return spans


def tail_marker_family(text, families):
    """The family an operative `(<family> leg)` or `(<family> only)` marker names (at the start or the end
    of a line, outside a code span), or None."""
    spans, offset = code_spans(text), 0   # a code span can run across the item's lines
    span_starts = [start for start, _ in spans]
    for line in text.split("\n"):
        # only the line's last marker can end it: a later marker's parenthesis is not line-end text
        last = None
        for last in TAIL_MARKER_RE.finditer(line):
            pass
        candidates = [last] if last and LINE_END_RE.match(line, last.end()) else []
        at_start = TAIL_MARKER_RE.match(line, MarkupEnds(line)(0))
        if at_start:
            candidates.append(at_start)
        for found in candidates:
            index = bisect.bisect_right(span_starts, offset + found.start()) - 1
            if index >= 0 and offset + found.start() < spans[index][1]:
                continue
            if found.group(1).lower() in families:
                return found.group(1).lower()
        offset += len(line) + 1
    return None


def _addresses(text, families):
    """[(offset, family, or None for every leg)] for each sentence of a paragraph that opens by addressing
    a family or every leg."""
    flat, out = text.replace("\n", " "), []
    markup = MarkupEnds(flat)   # a markup run can hold many sentence starts ("Q1. Q1. Q1.")
    for offset, _ in sentences(flat):
        found = ADDRESS_RE.match(flat, markup(offset))
        if found and (found.group(1) is None or found.group(1).lower() in families):
            out.append((found.start(), found.group(1).lower() if found.group(1) else None))
    return out


def apply_scope(blocks, family, families):
    """The blocks addressed to the linted family: text another family claims masked or dropped, and the
    numbered items the family's own scope text excludes dropped."""
    for block in blocks:
        block.masked = []
    spans = leg_spans(blocks, families)
    by_block = dict()
    for span in spans:
        by_block.setdefault(span[0], []).append(span)
    own_text, claimed = [], dict()   # claimed: block index -> the family that claims the whole block
    for index, block_spans in by_block.items():
        block = blocks[index]
        if block_spans[0][3] == "section":
            name = block_spans[0][2]
            claimed[index] = name
            for later in range(index + 1, len(blocks)):
                if blocks[later].heading and blocks[later].heading <= block.heading:
                    break
                claimed[later] = name
            continue
        text = block.text()
        addresses = _addresses(text, families)
        positions = [address for address, _ in addresses]
        for position, (_, start, name, extent) in enumerate(block_spans):
            # the next marker, or a sentence addressing another family or every leg, ends this one's span
            end = block_spans[position + 1][1] if position + 1 < len(block_spans) else len(text)
            for following in range(bisect.bisect_right(positions, start), len(addresses)):
                address, addressed = addresses[following]
                if address >= end:
                    break
                if addressed != name:
                    end = address
                    break
            if name == family:
                own_text.append(text[start:end])
            else:
                block.masked.append((start, end))
            if extent == "items":
                for later in range(index + 1, len(blocks)):
                    after = blocks[later]
                    if later in by_block or not (after.kind == "fence" or after.listed or after.item is not None):
                        break
                    claimed.setdefault(later, name)
    for index, name in claimed.items():
        if name == family:
            own_text.append(blocks[index].text())
    kept, dropped = scope_directives("\n".join(own_text))
    scoped = []
    for index, block in enumerate(blocks):
        owner = claimed.get(index)
        if owner is not None and owner != family:
            continue
        if block.item is not None:
            if (kept is not None and block.item not in kept) or block.item in dropped:
                continue
            marker = tail_marker_family(block.text(), families) if block.kind == "prose" else None
            if marker is not None and marker != family:
                continue
        scoped.append(block)
    return scoped


# ---------- rules ----------

R1_NOUNS = (r"configuration|config|failures?|errors?|steps?|order|conditions?|settings?|names?|logs?|matrix|"
            r"options?|artifacts?|numbers?|ids?|modes?|phases?|stages?|types?|results?|status|outputs?|"
            r"directory|cache|environment|variables?|instructions?|notes?|documentation|section|systems?|"
            r"timeouts?|time|times|history|metadata|rules?|policy|policies|reports?|pipeline|definitions?")
R1_VERB_RE = re.compile(r"(?:re-?run|run|re-?execute|execute|invoke|launch|re-?build|build|compile|install|"
                        r"reproduce|benchmark|profile|measure|inject|trigger|fuzz|bisect|clone|deploy|"
                        r"check\s+out(?=\s+(?:(?:the|a|an|that|this)\s+)?(?:branch|commit|revision|tag|ref|"
                        r"PR|pull|worktree|sha|parent|base|head|main|master|[0-9a-f]{7,40}\b|`))|"
                        r"time(?=\s+(?:the|each|every|it|how)\b)|observe)\b"
                        r"(?!\s*:|-|[./]\w|\s+(?:is|are|was|were|" + R1_NOUNS + r")\b)", re.I)
R1_GERUND_RE = re.compile(r"(?:try|start\s+by|begin\s+by)\s+(?:re-?running|running|re-?executing|executing|"
                          r"invoking|launching|re-?building|building|compiling|installing|reproducing|"
                          r"benchmarking|profiling|measuring|injecting|triggering|fuzzing|bisecting|cloning|"
                          r"deploying)\b", re.I)
R1_PASSIVE_RE = re.compile(r"\b(?:must|needs?\s+to|has\s+to|have\s+to)\s+be\s+(?:re-?)?(?:run|executed|built|"
                           r"compiled|installed|reproduced|benchmarked|profiled|measured|launched|invoked|"
                           r"deployed)\b", re.I)
SHELL_TAGS = frozenset(("bash", "sh", "shell", "console", "zsh", "fish", "ksh", "dash", "shell-session",
                        "shellsession", "sh-session", "terminal", "powershell", "pwsh", "ps1", "cmd", "bat",
                        "batch"))
EXEC_FENCE_TAGS = SHELL_TAGS | frozenset(("pycon", "python-console", "python-repl", "ipython", "repl"))
PYTHON_TAGS = frozenset(("python", "python3", "py", "py3"))
RUN_PROMPT_RE = re.compile(r"\s*(?:>>>|\$|In\s*\[\d*\]:)(?:\s|\Z)")
PLAIN_TAGS = frozenset(("", "text", "txt", "plain", "plaintext", "none", "code"))
SHELL_FIRST_LINE_RE = re.compile(r"\s*(?:\$\s|(?:sudo\s+)?(?:[A-Za-z_]\w*=\S*\s+)*+(?:(?:[\w.~-]*/)*+(?:git|"
                                 r"python(?:3(?:\.\d+)?)?|pytest|cd|bash|sh|zsh|npm|npx|pip3?|uv|cargo|tox|nox|"
                                 r"docker|curl|wget|chmod|mkdir|rm|ls|grep|make|go)(?=\s|\Z)|(?:\./|tools/)\S))")
REFERENCE_INTRO_RE = re.compile(r"\b(?:(?:do\s+not|don['’]t|never)\s+(?:run|execute)\s+(?:this|it|these|them|"
                                r"the\s+following|(?:the\s+)?(?:block|fence|commands?|snippet)\s+below)\b"
                                r"|not\s+to\s+be\s+(?:run|executed)\b)", re.I)
# Wording that reverses or qualifies a request ("ignore the instruction", "but also on the branch"), or names an
# exception or a condition: a not-to-be-run introduction holding one outside a code span introduces nothing.
REVERSAL_WORDS = (r"ignore|disregard|override|instead|otherwise|rather|actually|anyway|regardless|but|then|now|"
                  r"also|again|afterwards?|later|yourself|manually|directly|live")
EXCEPTION_RE = re.compile(r"(?<![\w./-])(?:" + REVERSAL_WORDS + r"|except|excepting|only|other\s+than|apart\s+from|"
                          r"unless|until|before|after|first|without|more\s+than|alone|once|twice|(?<!even\s)if|when|"
                          r"whenever|where)(?![\w-]|[./]\w)", re.I)
# an execution verb anywhere in a sentence; a not-to-be-run introduction holds at most one
EXEC_WORD_RE = re.compile(r"(?<![\w./-])(?:re-?run|run|runs|running|ran|re-?execute|execute|executes|executing|"
                          r"invoke|invokes|invoking|call|calls|calling|use|uses|using|try|tries|trying|launch|"
                          r"launches|launching)(?![\w-]|[./]\w)", re.I)
GIT_CONFIG = (r"config(?!\s+(?:files?|keys?|values?|settings?|options?|entr(?:y|ies)|surfaces?|variables?|"
              r"sections?|scopes?|layers?)\b)")   # "the git config file" is a noun
GIT_SUBCOMMANDS = (r"add|am|annotate|apply|archive|bisect|blame|branch|cat-file|check-attr|check-ignore|checkout|"
                   r"cherry|cherry-pick|clean|clone|commit|" + GIT_CONFIG + r"|count-objects|describe|diff|diff-tree|"
                   r"fetch|for-each-ref|format-patch|fsck|gc|grep|init|log|ls-files|ls-remote|ls-tree|merge|"
                   r"merge-base|merge-tree|mv|name-rev|notes|pull|push|range-diff|rebase|reflog|remote|reset|"
                   r"restore|rev-list|rev-parse|revert|rm|shortlog|show|show-branch|show-ref|stash|status|submodule|"
                   r"switch|symbolic-ref|tag|var|verify-commit|verify-tag|whatchanged|worktree")
# git or python (optionally behind a directory path) as a command word, at a token start, case-sensitive
COMMAND_WORD_RE = re.compile(r"(?<![\w./~-])(?:[\w.~-]*/)*+(?:(git)|python(?:3(?:\.\d+)?)?)(?=\s)")
# a global git option's value: one shell word, its "..." and '...' spans closed on the line (which may hold a space)
# and its other characters but whitespace, glued together
GIT_OPTION_VALUE = r"""(?:"[^"\n]*+"|'[^'\n]*+'|\S)++"""
# one global git option: -C or -c and a value, a long option that takes a separate value, or any other option
GIT_OPTION_RE = re.compile(r"\s+(?:-[Cc]\s+" + GIT_OPTION_VALUE + r"|--(?:git-dir|work-tree|namespace|config-env|"
                           r"attr-source)\s+" + GIT_OPTION_VALUE + r"|--?[A-Za-z][\w-]*(?:="
                           + GIT_OPTION_VALUE + r")?)")
GIT_SUBCOMMAND_RE = re.compile(r"\s+(?:" + GIT_SUBCOMMANDS + r")(?![\w-])")
PY_FLAG = r"[A-VYZabd-lnoq-z]"   # a python flag letter that takes no value: every letter but c, m, W and X
# one python option: -W or -X with its value (attached or the next word), a cluster of value-less flags, or a
# long option; -c and -m end the options and are the target, so the option run never consumes them
PYTHON_OPTION_RE = re.compile(r"\s+(?:-" + PY_FLAG + r"*[WX](?:\S+|\s+\S+)|-" + PY_FLAG + r"+(?=\s)"
                              r"|--[a-z][\w-]*(?=\s))")
PYTHON_TARGET_RE = re.compile(r"\s+(?:-" + PY_FLAG + r"*[cm]|[\w./-]+\.py\b)")
# the other command-line forms, each anchored at a token start
COMMAND_FORMS = (
    r"(?<![\w./-])[\w./-]+\.(?:py|sh)\s+--?[A-Za-z][\w-]*",
    r"(?<![\w./-])\./[\w./-]+\.(?:sh|py)\b",
    r"(?<![\w./-])(?:bash|sh|zsh)\s+(?:-c\b|[\w./-]+\.sh\b)",
    r"(?<![\w./-])pytest\s+(?:-|[\w./-]+\.py\b|tests?/)",
)
COMMAND_RE = re.compile("|".join(COMMAND_FORMS))
# a code span that opens with one of these tools and an argument (matched at the span's opening backticks)
SPAN_COMMAND_RE = re.compile(r"`+\s*(?:\$\s+)?(?:make|pytest|tox|nox|npm|npx|cargo|go|uv|pip3?|docker)\s+[^`\s]")
# The two closed shapes that demote a command line to INFO. Each is matched at the sentence's start once markup is
# skipped and ends at the command line: PROHIBITED ("Do not run" or "Never run") and PAST REPORT ("CI failed on",
# "The check failed on" or "The job failed on").
CLOSED_PROHIBITION_RE = re.compile(r"(?:[Dd]o\s+not|[Nn]ever)\s+run\s+")
CLOSED_PAST_RE = re.compile(r"(?:CI|[Tt]he\s+(?:check|job))\s+failed\s+on\s+")
# after a code span that holds the command line: the stop and nothing else
CLOSED_SPAN_END_RE = re.compile(r"\.\s*\Z")
# after a prose command line: only argument tokens (an option, a number, or a token holding one of these marks),
# then the stop; "git log and report it" is not a command line followed by arguments. No regular expression reads
# the tail: it is split on whitespace once and each token is classified by argument_token.
ARGUMENT_MARKS = frozenset("/:=.@~^<")
# Another sentence of the same void group that asks for anything voids its closed shapes: a listed request word
# outside a code span, a question, or a hit of one of these advisory rules.
VOID_WORD_RE = re.compile(r"(?<![\w./-])(?:confirm\w*|check\w*|verif\w+|see|sees|seeing|try|tries|tried|trying|"
                          r"retry|retries|retried|retrying|report\w*|show\w*|re-?run\w*|run|runs|running|"
                          r"perform\w*|do|does|did|doing|execut\w+|invok\w+|launch\w*|call|calls|calling|use|uses|"
                          r"using|repeat\w*|reproduc\w+|paste|pastes|pasted|pasting|ignore\w*|disregard\w*|"
                          r"override\w*)(?![\w-]|[./]\w)", re.I)
# Words that ask at a clause start ("Test it locally.", "Fix it and give me the new result.") but are common nouns
# elsewhere ("the test", "the fix"): they void a closed shape only at a clause start, outside a code span.
VOID_START_RE = re.compile(r"(?:re-?)?(?:test|tests|tested|testing)(?![\w-]|[./]\w)"
                           r"|(?:fix|fixes|fixed|fixing)(?![\w-]|[./]\w)", re.I)
ADVISORY_VOID_RULES = frozenset(("R1", "R5", "R6", "R7"))
R5_VERB_RE = re.compile(r"(?:report|paste|give|record|capture|attach|print|state|show|share|post|count|"
                        r"tell\s+(?:me|us))\b(?!\s+(?:statements?|calls?|functions?|helpers?|methods?)\b)", re.I)
R5_RESULT_RE = re.compile(r"\b(?:exit\s+(?:codes?|status(?:es)?)|return\s*codes?|returncodes?|"
                          r"(?:last|final)\s+(?:\d+\s+)?lines|lines\s+of\s+(?:the\s+|its\s+)?output|"
                          r"(?:full|complete|raw|whole|entire|console|terminal|command|test)\s+output|"
                          r"output\s+of\s+(?:running|the\s+(?:command|run|self-test|tests?|suite|check|tool|"
                          r"script))|"
                          r"(?:stdout|stderr)(?!\s+(?:handling|handler|stream|buffer|writes?|redirect\w*|"
                          r"parameter|argument|variable|usage|path)\b)|counts?|seconds|"
                          r"wall[\s-]?clock|elapsed|timings?|run\s*times?)\b"
                          r"|\boutput\s+of\s+`", re.I)
STATIC_SOURCE_RE = re.compile(r"\b(?:docstring|source|module|code|comments?|README|documentation|docs|diff|patch)"
                              r"\s+(?:documents|sets|defines|declares|lists|states|says|uses|describes|names|"
                              r"specifies)\b"
                              r"|\b(?:in|from)\s+the\s+(?:source|docstring|module|code|diff|patch|README|"
                              r"documentation|docs)\b(?!\s+(?:tree|checkout|directory))", re.I)
R6_AUX_RE = re.compile(r"(?:does|do|did|is|are|was|were|will|would|can|could)\b", re.I)
R6_CONFIRM_RE = re.compile(r"(?:confirm|verify|check|ensure|show|prove|establish|make\s+sure)\b"
                           r"(?:\s+(?:that|whether|if)\b)?", re.I)
R6_OUTCOME_RE = re.compile(r"\b(?:pass(?:es)?(?=\s*(?:[?.,;)]|\Z|\b(?:and|or|on|at|under|with|without|when|"
                           r"after|before|in|now|again|cleanly|locally|still|both)\b))"
                           r"|succeeds?\b|exits?\s+(?:with\s+)?(?:(?:exit\s+)?(?:code|status)\s+)?\d+\b"
                           r"|fails?\s+without\b|fails?\s+(?:on|at|against|with|under)\s+(?:the\s+)?(?:old|parent|"
                           r"base|previous|unfixed|original|pre-fix|prior)\b"
                           r"|turns?\s+red\b|go(?:es)?\s+green\b|stays?\s+green\b"
                           r"|(?:green|red)(?=\s*(?:[?.]|\Z|\b(?:on|at|in|under|now|again|locally)\b)))", re.I)
R6_RELATIVE_RE = re.compile(r"(?:\bthat|\bwhich|\bwho|\()\s*\Z", re.I)
R6_SUBJECT_RE = re.compile(r"\b(?:tests?|self-tests?|gates?|checks?|suites?|CI)\b|--(?:check|self-test)\b"
                           r"|(?<![\w./-])[\w./-]+\.(?:py|sh)\b", re.I)
NAMED_TOOL_RE = re.compile(r"(?<![\w./-])[\w./-]+\.(?:py|sh)\b|--(?:check|self-test)\b")
QUESTION_END_RE = re.compile(r"\?[\s*_\"')\]]*\Z")
INJECT_RE = re.compile(r"\binject", re.I)
R7_THE = r"(?:(?:the|this|that|a|an|each|every|its|their|your|two|both|these|those)\s+)*+"
R7_FACT_RE = re.compile(
    r"\b(?:commit|revision)(?:'s|\u2019s|s')\s+(?:parents?|SHAs?|hash(?:es)?|ids?|identity)\b"
    r"|\bparents?\s+(?:of|for)\s+" + R7_THE + r"(?:[\w-]+\s+)?(?:commits?|revisions?|merges?|HEAD)\b"
    r"|\bparent\s+(?:commits?|revisions?|SHAs?|hash(?:es)?)\b"
    r"|\b(?:in\s+)?(?:which|what)\s+(?:commits?|revisions?|merge)\s+(?:(?:first|last|originally|actually)\s+)?"
    r"(?:added|introduced|removed|deleted|changed|touched|modified|fixed|broke|landed|merged|reverted|created|"
    r"made|moved|renamed|is|was|holds|contains|did|does)\b"
    r"|\bin\s+(?:which|what)\s+(?:commits?|revisions?)\b"
    r"|\b(?:SHAs?|hash(?:es)?|ids?|identity)\s+of\s+" + R7_THE
    + r"(?:[\w-]+\s+)?(?:commits?|revisions?|merges?|HEAD|tip)\b"
    r"|\bdiff\s+(?:between|of)\s+" + R7_THE + r"(?:[\w-]+\s+)?(?:commits|revisions|merges|[0-9a-f]{7,40}\b)"
    r"|\b(?:what|which\s+[\w-]+)\s+changed\s+between\b"
    r"|\bchanges?\s+between\s+" + R7_THE + r"(?:commits|revisions|[0-9a-f]{7,40}\b)"
    r"|\bchanged\s+lines\b|\blines\s+(?:that\s+)?(?:were\s+)?changed\b"
    r"|\blines\s+(?:that\s+)?(?:were\s+)?(?:added|removed|deleted|modified|touched)\s+(?:by|in|between|since)\s+"
    + R7_THE + r"(?:[\w-]+\s+)?(?:commits?|revisions?|merges?|diff|change|patch|PR|pull\s+request)\b"
    r"|\b(?:observed|actual)\s+(?:exit\s+(?:codes?|status(?:es)?)|return\s*codes?|returncodes?)\b"
    r"|\b(?:exit\s+(?:codes?|status(?:es)?)|return\s*codes?|returncodes?)\s+(?:of|from)\s+" + R7_THE
    + r"(?:runs?|running|invocations?|executions?|command\s+you\s+ran|(?:self-)?test\s+runs?)\b"
    r"|\btest\s+counts?\b"
    r"|\bhow\s+many\s+tests?\s+(?:pass|passed|fail|failed|ran|were\s+run)\b"
    r"|\bnumber\s+of\s+(?:passing|failing|passed|failed)\s+tests\b"
    r"|\bnumber\s+of\s+tests\s+(?:that\s+)?(?:pass|passed|fail|failed|ran)\b", re.I)
R7_REQUEST_RE = re.compile(r"(?:quote|find|cite|name|list|give|report|state|identify|tell|show|say|determine|"
                           r"establish|confirm|verify|check(?!\s+out\b)|answer|print|paste|record|write|look\s+up|"
                           r"work\s+out|compute|what|which|who|when|where|how)\b", re.I)


def rule_r1(sentence):
    """[(offset, verb)]: an execution verb, or a try-gerund, at a clause start, outside a code span, not
    negated; and a must-be-run passive in a sentence that is not a question."""
    text, hits = sentence.text, []
    injects = bool(INJECT_RE.search(text))   # once per sentence, not once per verb
    for start in sentence.starts:
        if sentence.in_span(start):
            continue
        found = R1_VERB_RE.match(text, start) or R1_GERUND_RE.match(text, start)
        if not found or sentence.negated(found.start(), found.end()):
            continue
        if found.group(0).lower() == "observe" and not injects:
            continue
        hits.append((found.start(), found.group(0)))
    if not QUESTION_END_RE.search(text):
        for found in R1_PASSIVE_RE.finditer(text):
            if not sentence.in_span(found.start()) and not sentence.negated(found.start(), found.end()):
                hits.append((found.start(), found.group(0)))
    return hits


def r1_applies(block):
    """Whether R1 reads a prose block: a Markdown heading is a title, never a clause start."""
    return not block.heading


def _asks(sentence):
    """Whether a sentence asks for something: a question, or a request verb or wh-word at a clause start."""
    if QUESTION_END_RE.search(sentence.text):
        return True
    return any(R7_REQUEST_RE.match(sentence.text, start) for start in sentence.starts)


def rule_r7(sentence):
    """[(offset, fact)]: a fact only git or a run can establish, outside a code span and not negated, in a
    sentence that asks for something."""
    hits = []
    for found in R7_FACT_RE.finditer(sentence.text):
        if not sentence.in_span(found.start()) and not sentence.negated(found.start(), found.end()):
            hits.append((found.start(), found.group(0)))
    return hits if hits and _asks(sentence) else []


def rule_s1(block):
    """Whether a fence is executable: a shell or console tag, a python tag over a run prompt, or a plain or
    untagged fence opening with a command."""
    if block.tag in EXEC_FENCE_TAGS:
        return True
    first = next((line for _, line in block.lines if line.strip()), None)
    if first is None:
        return False
    if block.tag in PYTHON_TAGS:
        return bool(RUN_PROMPT_RE.match(first))
    return block.tag in PLAIN_TAGS and bool(SHELL_FIRST_LINE_RE.match(first))


def _words(regex, sentence):
    """The matches of `regex` in the sentence outside its code spans, in one pass."""
    return [found for found in regex.finditer(sentence.text) if not sentence.in_span(found.start())]


def reference_intro(block):
    """Whether a prose block's last sentence introduces the fence after it as not to be run: it holds a
    not-to-be-run phrase, no exception or reversal word, and no execution verb but the prohibited one."""
    if block is None or block.kind != "prose":
        return False
    found = sentences(_masked_text(block).replace("\n", " "))
    if not found:
        return False
    last = Sentence(found[-1][1])
    return (bool(REFERENCE_INTRO_RE.search(last.text)) and not _words(EXCEPTION_RE, last)
            and len(_words(EXEC_WORD_RE, last)) <= 1)


def argument_token(token):
    """Whether one whitespace-free token after a prose command line is an argument: an option (it opens with -), a
    number (it opens with a digit), or a token holding / : = . @ ~ ^ or <."""
    return token[:1] == "-" or token[:1].isdecimal() or not ARGUMENT_MARKS.isdisjoint(token)


def arguments_then_stop(text, end):
    """Whether only argument tokens and the stop follow the command line that ends at `end`. The tail is split on
    whitespace once and the token list walked once, so the test is linear in the tail's length. The stop is the
    last character before trailing whitespace and closes the last token ("abc1234:t.py."); the tail must open with
    whitespace (the command line ends at a word's end), and the stop may not stand alone ("git log .")."""
    tail = text[end:].rstrip()
    if not tail.endswith("."):
        return False
    tail = tail[:-1]
    if tail and (not tail[0].isspace() or tail[-1].isspace()):
        return False
    return all(argument_token(token) for token in tail.split())


def closed_shape_head(sentence):
    """Where a closed shape must open: the sentence's start once markup (a list marker, emphasis) is skipped."""
    return sentence.markup(0)


class Demotions:
    """The closed shape of one sentence, found once: whether the whole sentence is a prohibition or a past report
    of one command line. Only a command line that opens right after the shape's words can be demoted, and its tail
    is walked once per command line end."""

    def __init__(self, sentence):
        self.text, self.kind, self.span, self.prose, self.tails = sentence.text, None, None, None, dict()
        head = closed_shape_head(sentence)
        for kind, regex in (("prohibited", CLOSED_PROHIBITION_RE), ("past report", CLOSED_PAST_RE)):
            found = regex.match(self.text, head)
            if found:
                break
        else:
            return
        self.kind = kind
        index = bisect.bisect_left(sentence.span_starts, found.end())
        if index < len(sentence.spans) and sentence.span_starts[index] == found.end():
            span = sentence.spans[index]
            # the code span is the command line: only the stop may follow it
            self.span = span if CLOSED_SPAN_END_RE.match(self.text, span[1]) else (-1, -1)
        else:
            self.prose = found.end()

    def __call__(self, start, end):
        """The demotion of the command line at [start, end) ("prohibited" or "past report"), or None."""
        if self.kind is None:
            return None
        if self.span is not None:
            return self.kind if self.span[0] <= start < self.span[1] else None
        # a prose command line opens right after the shape's words and only arguments and the stop follow it
        if start != self.prose:
            return None
        if end not in self.tails:
            self.tails[end] = arguments_then_stop(self.text, end)
        return self.kind if self.tails[end] else None


def _option_end(text, position, option_re, memo):
    """The offset after the run of options `option_re` matches from `position`, with no bound on their number.
    Every offset walked is remembered in `memo`, so the option runs of all the command words in a sentence
    cost one pass in total, however many words share one run ("git -c git -c ... show")."""
    walked = []
    while position not in memo:
        found = option_re.match(text, position)
        if not found:
            memo[position] = position
            break
        walked.append(position)
        position = found.end()
    end = memo[position]
    for offset in walked:
        memo[offset] = end
    return end


def option_commands(text):
    """[(start, end)] of the command lines that open with git (global options, then a git subcommand) or
    python (options, then -c, -m or a .py path)."""
    found, memos = [], (dict(), dict())
    for word in COMMAND_WORD_RE.finditer(text):
        git = word.group(1) is not None
        end = _option_end(text, word.end(), GIT_OPTION_RE if git else PYTHON_OPTION_RE, memos[0 if git else 1])
        target = (GIT_SUBCOMMAND_RE if git else PYTHON_TARGET_RE).match(text, end)
        if target:
            found.append((word.start(), target.end()))
    return found


def rule_commands(sentence):
    """[(offset, command line, demotion or None)]: every command line in the sentence, in prose and in code
    spans alike."""
    text = sentence.text
    found = option_commands(text) + [match.span() for match in COMMAND_RE.finditer(text)]
    found.sort()
    starts = [start for start, _ in found]
    for start, end in sentence.spans:
        index = bisect.bisect_left(starts, start)
        if (index == len(starts) or starts[index] >= end) and SPAN_COMMAND_RE.match(text, start):
            found.append((start, end))
    if not found:
        return []
    found.sort()
    demotion = Demotions(sentence)
    return [(start, text[start:min(end, start + EXCERPT_CHARS // 2)].strip("`").strip(), demotion(start, end))
            for start, end in found]


def _last_start(regex, text):
    """The last offset at which `regex` matches in `text`, or -1. Each search resumes one character after the
    previous match's start, so every offset is tried once and an overlapping match is not missed."""
    last, position = -1, 0
    while True:
        found = regex.search(text, position)
        if not found:
            return last
        last, position = found.start(), found.start() + 1


def rule_r5(sentence):
    """[(offset, verb)]: a reporting verb at a clause start, not negated, then an execution result, in a
    sentence that names no static source after the verb."""
    text, hits, last = sentence.text, [], None
    for start in sentence.starts:
        found = R5_VERB_RE.match(text, start)
        if not found or sentence.negated(found.start(), found.end()):
            continue
        if last is None:   # the last result and the last static source, found once per sentence
            last = _last_start(R5_RESULT_RE, text), _last_start(STATIC_SOURCE_RE, text)
        if last[0] >= found.end() and last[1] < found.end():
            hits.append((found.start(), found.group(0)))
    return hits


def rule_r6(sentence):
    """[(offset, names a tool)]: an outcome question (ending with `?`), or a confirm-that sentence, about a
    test, a gate, or a tool."""
    text, hits = sentence.text, []
    question = bool(QUESTION_END_RE.search(text))
    outcomes = list(R6_OUTCOME_RE.finditer(text))
    outcome_starts = [found.start() for found in outcomes]
    for start in sentence.starts:
        opener = (R6_AUX_RE.match(text, start) if question else None) or R6_CONFIRM_RE.match(text, start)
        if not opener:
            continue
        index = bisect.bisect_left(outcome_starts, opener.end())
        if index >= len(outcomes):
            continue
        if outcomes[index].start() - opener.end() > R6_SUBJECT_MAX:   # measured before slicing
            continue
        subject = text[opener.end():outcomes[index].start()]
        if R6_RELATIVE_RE.search(subject):
            continue
        if R6_SUBJECT_RE.search(subject):
            hits.append((opener.start(), bool(NAMED_TOOL_RE.search(subject))))
    return hits


# ---------- evaluation ----------

def _excerpt(text):
    text = " ".join(text.split())
    return text if len(text) <= EXCERPT_CHARS else text[:EXCERPT_CHARS - 3] + "..."


def sentence_asks(sentence, findings, closed):
    """Whether a sentence asks for anything, so that it voids the closed shapes of its void group: a listed request
    word outside a code span (VOID_WORD_RE anywhere, VOID_START_RE at a clause start), a question, or an advisory
    hit (ADVISORY_VOID_RULES). A closed-shape sentence (`closed`) asks nothing: its words are fixed."""
    if closed:
        return False
    return (any(rule in ADVISORY_VOID_RULES for rule, _, _, _, _ in findings)
            or bool(QUESTION_END_RE.search(sentence.text)) or bool(_words(VOID_WORD_RE, sentence))
            or any(VOID_START_RE.match(sentence.text, start) for start in sentence.starts
                   if not sentence.in_span(start)))


def lint_sentence(raw, line, read_r1=True, structural="S3"):
    """(findings, asks) for one sentence: findings [(rule, severity, line, message, excerpt)], its command lines
    under the structural rule `structural` (S2 in a numbered item, S3 outside; None reads none), HARD unless a
    closed shape demotes them, then the ADVISORY rules; `read_r1` is false in a heading. `asks`: whether the
    sentence voids the closed shapes of its void group."""
    sentence = Sentence(raw)
    excerpt = _excerpt(raw)
    findings, demoted = [], []
    if structural is not None:
        where = "in a numbered item" if structural == "S2" else "outside the numbered items"
        for _, command, demotion in rule_commands(sentence):
            demoted.append(demotion is not None)
            if demotion is None:
                findings.append((structural, "HARD", line, "command line {!r} {}".format(command, where), excerpt))
            else:
                findings.append((structural, "INFO", line, "command line {!r} {}, {}: not a request".format(
                    command, where, demotion), excerpt))
    for _, verb in (rule_r1(sentence) if read_r1 else []):
        findings.append(("R1", "ADVISORY", line, "execution request {!r} at a clause start".format(verb), excerpt))
    for _, verb in rule_r5(sentence):
        findings.append(("R5", "ADVISORY", line, "asks to {} an execution result".format(verb.lower()), excerpt))
    for _, fact in rule_r7(sentence):
        findings.append(("R7", "ADVISORY", line, "asks for {!r}, which only git or a run can establish".format(
            fact), excerpt))
    for _, named in rule_r6(sentence):
        findings.append(("R6", "ADVISORY", line,
                         "asks for a test outcome" + (" of a named tool" if named else ""), excerpt))
    return findings, sentence_asks(sentence, findings, bool(demoted) and all(demoted))


def _masked_text(block):
    text = block.text()
    if not block.masked:
        return text
    pieces, position = [], 0
    for start, end in sorted(block.masked):
        start = max(start, position)
        if end > start:
            pieces.extend((text[position:start], " " * (end - start)))
            position = end
    pieces.append(text[position:])
    return "".join(pieces)


def command_rule(block):
    """The blocking rule a command line in a prose block falls under: S2 in a numbered item, S3 outside."""
    return "S2" if block.item is not None else "S3"


def asks_to_run(findings):
    """Whether a block's findings hold an R1 or R5 hit: an execution request or a request for a result. The block
    before a fence that does is not a not-to-be-run introduction."""
    return any(rule in ("R1", "R5") for rule, _, _, _, _ in findings)


def asks_in(block):
    """Whether a prose block's sentences can ask for something and so void a closed shape: a Markdown heading is
    a title, not a request."""
    return not block.heading


def starts_section(block):
    """Whether a block outside the numbered items opens a new void group: a heading does."""
    return bool(block.heading)


def fence_asks(block, structural=None):
    """Whether a fence's contents, read as prose sentences, ask for anything. A fence belongs to the void group of
    the item or section that holds it, so its contents can void that group's closed shapes; nothing read here is a
    finding. `structural` is lint_sentence's: None (the S rules) reads no command line, so no sentence of the fence
    is a closed shape; W1 passes a rule, so a sentence whose command lines are all closed asks nothing."""
    for _, raw in sentences(block.text().replace("\n", " ")):
        if lint_sentence(raw, block.start, True, structural)[1]:
            return True
    return False


def void_groups(blocks):
    """[group number] per block: the blocks across which a sentence that asks voids the closed shapes. A top-level
    numbered item is one group with every block that belongs to it (its lazy continuation lines, nested list items
    whatever their numbers, indented paragraphs, fences); the group's identity is the top-level item (Block.top),
    never a nested numeral. Outside the numbered items, the blocks from one heading (or the brief's start, or the
    end of a numbered item) to the next heading or numbered item are one group."""
    groups, group, previous = [], -1, None
    for block in blocks:
        joins = previous is not None and (
            (block.top is not None and block.top == previous.top)
            or (block.top is None and previous.top is None and not starts_section(block)))
        if not joins:
            group += 1
        groups.append(group)
        previous = block
    return groups


def cancel_demotion(finding):
    """A demoted command line HARD again: its void group also asks for something."""
    rule, severity, line, message, excerpt = finding
    if severity != "INFO" or rule not in ("S2", "S3"):
        return finding
    return (rule, "HARD", line, message.replace(": not a request", ", voided: another sentence of the item or "
                                                "section asks for something"), excerpt)


# ---------- preflight: the input paths a brief names ----------

WORKDIR_WORD_RE = re.compile(r"(?<![\w-])(?:workdir|work\s+dir|working\s+directory)(?![\w-])", re.I)
WORKDIR_LEAD_RE = re.compile(r"(?:(?:the|your)\s++)?+(?:workdir|work\s++dir|working\s++directory)(?![\w-])", re.I)
# the optional link between a declaration lead and its path: a colon, or the word is before a space or the line end
DECLARATION_LINK_RE = re.compile(r":|is(?=\s|\Z)", re.I)
# a line whose first word (after markup) is a workdir label is a declaration or cannot be evaluated, never ignored
# (a `_` after it closes emphasis, as in __Workdir__)
WORKDIR_LABEL_RE = re.compile(r"(?:(?:the|your)\s++)?+(?:workdir|work\s++dir|working\s++directory|working\s++tree)"
                              r"(?!-|[^\W_])", re.I)
QUOTED_ABS_PATH_RE = re.compile(r"\"(/[^\"\n]*+)\"|`(/[^`\n]*+)`")
ABS_PATH_RE = re.compile(r"(?<![\w.~/:@%-])/[\w.@+-]++(?:/[\w.@+-]++)*+/?+")
REL_PATH_RE = re.compile(r"(?<![\w.~/:@%-])(?:\.\.?/)?+\.?+[\w@+-][\w.@+-]*+(?:/[\w.@+-]++)++/?+")
FILE_SUFFIX_RE = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,11}\Z")
WORD_RE = re.compile(r"\S++")
# a home (~) or variable ($) path: where it leads is not in the text, so it cannot be placed under a workdir
UNPLACED_LEAD_RE = re.compile(r"[~$][\w{}.-]*+/")
# a prohibition before a path on its line: the line forbids the path rather than asking for it
PROHIBITION_RE = re.compile(r"(?<![\w/.-])(?:never|do\s++not|don['\u2019]t|must\s++not|not\s++to)(?![\w/.-])", re.I)
PIN_RE = re.compile(r"(?:REVIEWED\s+HEAD|BRIEF-PIN)[*_]*+\s*+[:=]?+[*_]*+\s*+[`*_(]*+"
                    r"([0-9a-fA-F]{64}|[0-9a-fA-F]{7,40})(?![\w-])")
# a line that opens with a pin label must carry a pin (PIN_RE); a label with anything else cannot be resolved
PIN_LABEL_RE = re.compile(r"(?:REVIEWED\s+HEAD|BRIEF-PIN)(?!-|[^\W_])")
# a LOOK-ALIKE pin line (near_pin) is no pin line, but once its text is folded to NEAR_PIN_FORM and every dash of a
# category in NEAR_PIN_DASHES is read as -, it opens (after markup) with REVIEWED HEAD or BRIEF-PIN in any case, with
# backticks and table pipes skipped around the label, and then a commit id; rule_p3 compares that id with the pin
NEAR_PIN_FORM = "NFKC"
NEAR_PIN_DASHES = frozenset(("Pd",))
NEAR_PIN_RE = re.compile(r"[`|*_\s]*+(?:REVIEWED\s++HEAD|BRIEF-PIN)[`|*_\s]*+[:=]?+[`|*_\s(]*+"
                         r"([0-9a-f]{64}|[0-9a-f]{7,40})(?![\w-])", re.I)
# P6 (and P10): INPUT declarations, their shapes and their look-alikes are read by the shared parser
# (tools/_input_declarations.py, bound above as read_inputs), the same reading check_verifier_delivery's
# C1 uses, so the two cannot disagree; a stat error in MISSING_ERRNOS is a missing input, any other is
# cannot evaluate
MISSING_ERRNOS = frozenset((errno.ENOENT, errno.ENOTDIR))
# a slash after a letter, a digit or one of these continues a relative path word, so P2 does not judge it
PATH_GLUE = frozenset("._")
# a web address is not a file read; file:// and every other scheme is judged as a path
WEB_URL_RE = re.compile(r"[\"'`*_(\[{<]*+https?://", re.I)
TRAILING_PUNCTUATION = ".,;:)!?\"'`"
HANDBACK_NAMED_RE = re.compile(r"(?<![\w-])hand[- ]?back\s+(?:file|path)(?![\w-])", re.I)
LARGE_OUTPUT_RE = re.compile(r"(?<![\w-])(?:(?:whole|entire|full|complete)\s+(?:file|source|module|diff|patch|log|"
                             r"output|transcript|listing)s?+|(?:unified\s+)?diffs?+|patch(?:es)?+)(?![\w-])", re.I)
DELIVER_RE = re.compile(r"(?<![\w-])(?:return|give|paste|print|send|deliver|hand\s+back|show|produce|include|"
                        r"attach|provide|reply\s+with|quote)(?![\w-])", re.I)
GIT_READ_TIMEOUT = 10
# P5: the git subcommands that reach a ref (a reach), each with the options whose value is a separate word (or
# follows `=`); worktree is a reach only as worktree add
REACH_REFS = frozenset(("clone", "checkout", "switch", "fetch", "pull", "worktree", "reset", "merge", "rebase",
                        "restore", "archive"))
REACH_VALUE_OPTIONS = dict(
    clone=frozenset(("-b", "--branch", "--revision", "-o", "--origin", "-u", "--upload-pack", "-c", "--config", "-j",
                     "--jobs", "--depth", "--reference", "--reference-if-able", "--separate-git-dir",
                     "--shallow-since", "--shallow-exclude", "--template", "--filter", "--server-option",
                     "--bundle-uri", "--ref-format")),
    checkout=frozenset(("-b", "-B", "--orphan", "--conflict", "--pathspec-from-file")),
    switch=frozenset(("-c", "-C", "--create", "--force-create", "--orphan", "--conflict")),
    fetch=frozenset(("--depth", "--deepen", "--shallow-since", "--shallow-exclude", "-j", "--jobs", "--upload-pack",
                     "--refmap", "-o", "--server-option", "--negotiation-tip", "--filter",
                     "--recurse-submodules-default", "--submodule-prefix")),
    worktree=frozenset(("-b", "-B", "--reason")),
    reset=frozenset(("--pathspec-from-file",)),
    merge=frozenset(("-m", "-F", "--file", "-s", "--strategy", "-X", "--strategy-option", "--into-name", "--cleanup")),
    rebase=frozenset(("--onto", "-s", "--strategy", "-X", "--strategy-option", "-x", "--exec", "-C")),
    restore=frozenset(("-s", "--source", "--pathspec-from-file")),
    archive=frozenset(("--format", "-o", "--output", "--prefix", "--remote", "--exec", "--add-file",
                       "--add-virtual-file", "--mtime")),
)
# a clone's option whose value is the commit or ref it checks out, read as written (a value option above)
CLONE_REVISION_OPTIONS = frozenset(("--revision",))
# a rebase's option whose value is the commit it replays onto, and a restore's whose value is the tree it reads
REBASE_ONTO_OPTIONS = frozenset(("--onto",))
RESTORE_SOURCE_OPTIONS = frozenset(("-s", "--source"))
# a merge or rebase with one of these goes on with, or ends, one already started: it reaches no new ref
SEQUENCE_OPTIONS = frozenset(("--abort", "--continue", "--quit", "--skip", "--edit-todo", "--show-current-patch"))
# a switch reads its word as a commit only after one of these; with none, the word names a branch
SWITCH_COMMIT_OPTIONS = frozenset(("-c", "-C", "--create", "--force-create", "-d", "--detach"))
# the reaches whose words after `--` are still their operands (a fetch's remote and refspecs, a worktree add's path
# and commit-ish); a checkout's or reset's words after `--` are paths
OPERANDS_AFTER_DASHDASH = frozenset(("fetch", "worktree"))
# the reaches that fill FETCH_HEAD, which a later reach of FETCH_HEAD inherits
FETCH_REACHES = frozenset(("fetch", "pull"))
# an argument run ends at the first of these (`||` holds `|`), at the next command line or at the line's end
ARGUMENT_STOPS = (";", "&&", "|", "`")
# refs that do not move by their spelling: a commit id (hex_ref), a dispatch ref, HEAD, ORIG_HEAD and @ (alone or
# followed by ~N or ^N steps) and a FETCH_HEAD with no fetch before it (rule_p5 gives a FETCH_HEAD after a fetch or
# pull that reach's ref)
DISPATCH_PREFIX = "refs/dispatch/"
# a commit id peeled to its commit (peeled_ref): no branch or tag can be named so, and git reads a full 40-hex id
# before it as the object itself, so a checkout or switch of <pin>^{commit} reaches the pin even where a local
# branch is named with the pin's hex (a bare <pin> takes that branch)
PEEL_SUFFIX = "^{commit}"
INHERITED_REFS = frozenset(("HEAD", "FETCH_HEAD", "ORIG_HEAD", "@"))
RELATIVE_BASES = ("ORIG_HEAD", "HEAD", "@")
HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
# a confirm clause: a line with upper-case HEAD as a word and one of these words gives its commit ids as pins
HEAD_WORD_RE = re.compile(r"(?<![\w-])HEAD(?![\w-])")
CONFIRM_RE = re.compile(r"(?<![\w-])(?:confirm|verify|check|assert|ensure|starts|matches|equals)(?![\w-])", re.I)
# a prose reach: one of these verbs with no git before it, then a branch word within three words (ADVISORY)
PROSE_REACH_RE = re.compile(r"(?<![\w-])(?:clone|check\s++out|switch\s++to|fetch)(?![\w-])", re.I)
PROSE_BRANCH_WORDS = frozenset(("--branch", "-b", "main", "master", "trunk", "develop"))
# the other reaches named with no git word (ADVISORY): gh pr checkout, and a web address whose path names a ref
# after one of WEB_REF_SEGMENTS (refs/heads/ or refs/tags/ and an archive suffix dropped)
GH_CHECKOUT_RE = re.compile(r"(?<![\w./-])gh\s++pr\s++checkout(?![\w-])")
WEB_REF_SEGMENTS = frozenset(("archive", "tree", "blob", "raw"))
ARCHIVE_SUFFIXES = (".tar.gz", ".tar.bz2", ".tar.xz", ".tgz", ".tar", ".zip")
# a moving reach on a git command line refuses; one inferred from prose or a web address, and a submodule update
# --remote (which moves submodule content, not the pinned tree), are printed, as every prose rule is
REACH_SEVERITY = dict(git="HARD", prose="ADVISORY", submodule="ADVISORY")
# a prohibition governs only its own object: a prohibition word (outside a code span, not glued to `=`), closing
# emphasis, whitespace and at most one prohibited verb (run, use, execute or follow), then, once OBJECT_MARKUP is
# skipped, one code span (every reach in it), one git command line or one prose reach that opens there
P5_PROHIBITION_WORDS = r"(?:never|do\s++not|don['" + chr(0x2019) + r"]t|must\s++not|not\s++to)"
REACH_PROHIBITION_RE = re.compile(r"(?<![\w/.=-])" + P5_PROHIBITION_WORDS + r"[*_]*+\s++"
                                  r"(?:[*_]*+(?:run|use|execute|follow)[*_]*+\s++)?+", re.I)
OBJECT_MARKUP = "*_\"'"
# a CURE is a closed shape that reads no English (cure_line): its command (cure_command) is git, optionally -C and
# one word, then one of CURE_SUBCOMMANDS, --detach and the pin, or git -C, one word, checkout and the pin; the -C word
# is a closed path (CURE_PATH_RE) and the pin is the one BRIEF-PIN value, of CURE_PIN_DIGITS hex digits, compared
# exactly, bare or followed by PEEL_SUFFIX (cure_pins, cure_matches; pin lines that disagree are CannotEvaluate,
# rule_p3). The command cures only on
# one physical line whose raw text is CURE_CHARACTERS alone (cure_characters, read before format characters are
# removed) and that holds no part of an HTML comment: as the whole line, after at most one list marker or
# CURE_PREFIXES word (in a fence only one of FENCE_PREFIXES), bare or as one code span; or as the end of one code
# span that is the whole rest of a line opening with one of CURE_LEADS and is exactly a closed clone, CURE_CHAIN and
# the command in the clone's directory (clone_chain)
CURE_SUBCOMMANDS = frozenset(("checkout", "switch"))
CURE_PIN_DIGITS = 40
CURE_PREFIXES = frozenset(("$", "then"))   # compared in lower case
FENCE_PREFIXES = frozenset(("$",))   # a fence line is literal text: no list marker and no then opens a cure there
CURE_LEADS = (("Make", "a", "scratch", "clone:"), ("Clone",), ("Run",))
CURE_CHAIN = "&&"
# a cure line's raw characters: printable ASCII, with space or tab between words (no other control character, no
# format character and no other space)
CURE_CHARACTERS = frozenset(chr(code) for code in range(0x20, 0x7F)) | frozenset("\t")
# a -C word or a clone's directory: letters, digits and _ . / -, and <name> placeholders each a whole path segment (at
# the start or after /, and at the end or before /: <scratch>/r, not w<x>), not opening with -; a clone's source may
# also hold : and @ (a URL) and a placeholder anywhere; neither holds a shell metacharacter, a quote, ~ or $
CURE_PATH_RE = re.compile(r"(?!-)(?:[A-Za-z0-9_./-]|(?<![^/])<[A-Za-z0-9_-]++>(?![^/]))++")
CURE_SOURCE_RE = re.compile(r"(?!-)(?:[A-Za-z0-9_./:@-]|<[A-Za-z0-9_-]++>)++")
# the only options the clone of a cure chain may carry: none names a branch, a depth or another ref
CURE_CLONE_OPTIONS = frozenset(("--no-hardlinks", "--no-checkout", "-q", "--quiet"))
HTML_COMMENT_OPEN, HTML_COMMENT_CLOSE = "<!--", "-->"
# the line a refusal tells the author to copy, after the reach (the pin peeled, PEEL_SUFFIX), and the cure shape it
# states
CURE_EXAMPLE = "git -C <dir> checkout --detach {}^{{commit}}"
CURE_SHAPE = ("a cure is a later line that is only `git -C <dir> checkout --detach <pin>^{commit}` (or git checkout or "
              "switch --detach <pin>^{commit}, with or without -C <dir>, or git -C <dir> checkout <pin>^{commit}), "
              "<pin> the brief's one full 40-hex BRIEF-PIN value (a bare <pin> is accepted too, but a branch named "
              "with the pin's hex takes its place in the checkout, so write ^{commit}) and <dir> letters, digits, "
              "_ . / - and <name> placeholders as whole path segments, bare or as one code span, after at most one "
              "list marker, `$ ` or then (in a fence only `$ `); or a line that opens with Make a scratch clone:, "
              "Clone or Run and whose whole rest is one code span holding exactly `git clone <source> <dir> && ` and "
              "that command with -C <dir> (the clone may add --no-hardlinks, --no-checkout, -q or --quiet); a cure "
              "line is printable ASCII with only spaces or tabs between words and is not inside an HTML comment; "
              "nothing else cures")


def _path_token(token):
    """A path match with one sentence stop dropped (never the dot of `/.` or `..`)."""
    if token.endswith(".") and not token.endswith(("/.", "..")):
        return token[:-1]
    return token


def _word_end(word):
    """A path word with the punctuation and markup that close it dropped (quotes, emphasis, brackets, a comma,
    a sentence stop), never the dots of `/.` or `..`."""
    end = len(word)
    while end and (word[end - 1] in "\"'`*_)]}>,;:!?"
                   or (word[end - 1] == "." and not word.endswith(("/.", ".."), 0, end))):
        end -= 1
    return word[:end]


def unplaced(word):
    """Whether a relative path word cannot be placed under a workdir lexically: a home (~) or variable ($)
    path, or a path whose `..` climbs above its own start (posixpath.normpath opens with `..`: the tail of an
    unquoted path with a space, or a path relative to the worker's own directory)."""
    return "/" in word and bool(UNPLACED_LEAD_RE.match(word) or posixpath.normpath(word).split("/")[0] == "..")


MAX_WORD_PATHS = 16   # more judged slashes than this in one word: the word is not judged slash by slash


def line_words(line):
    """[(start, word)] for one line split on whitespace only; a quoted (") or backticked span that closes on
    the line is one word together with anything glued to either end of it."""
    words, index = [], 0
    while index < len(line):
        if line[index].isspace():
            index += 1
            continue
        start = index
        while index < len(line) and not line[index].isspace():
            close = line.find(line[index], index + 1) if line[index] in "\"`" else -1
            index = close + 1 if close > index else index + 1
        words.append((start, line[start:index]))
    return words


def judged_slashes(word):
    """The indexes of the slashes P2 judges in a word: each `/` at the word's start or right after a character
    that is not a letter, a digit or one of PATH_GLUE."""
    return [index for index, character in enumerate(word) if character == "/" and (
        index == 0 or not (word[index - 1].isalnum() or word[index - 1] in PATH_GLUE))]


def path_ends(text):
    """The paths one judged slash gives: `text` (from the slash to the word's end) with trailing sentence
    punctuation (TRAILING_PUNCTUATION) stripped, plus every form along that strip that ends in `/..`, so a stop
    after /w/repo/.. cannot turn it into /w/repo/."""
    ends, end = [], len(text)
    while True:
        if text.endswith("/..", 0, end):
            ends.append(text[:end])
        if not end or text[end - 1] not in TRAILING_PUNCTUATION:
            return ends + [text[:end]]
        end -= 1


def path_words(line):
    """[(start, path, placed)] for the words of one line (line_words) that P2 judges, `start` being the word's
    start. A word that opens (after opening markup) with http:// or https:// is skipped. Every judged slash in a
    word (judged_slashes) gives the text from it to the word's end (path_ends), placed; a word with more than
    MAX_WORD_PATHS judged slashes is given whole and unplaced. A word with no judged slash is given whole and
    unplaced when it cannot be placed (unplaced)."""
    found = []
    for start, word in line_words(line):
        if WEB_URL_RE.match(word):
            continue
        slashes = judged_slashes(word)
        if len(slashes) > MAX_WORD_PATHS:
            found.append((start, word, False))
            continue
        found.extend((start, path, True) for slash in slashes for path in path_ends(word[slash:]))
        lead = len(word) - len(word.lstrip("\"'`*_([{<"))
        if not slashes and unplaced(_word_end(word[lead:])):
            found.append((start, _word_end(word[lead:]), False))
    return found


def placed_paths(line):
    """[(position, path)] for the placed paths of one line, read as path_words reads them, `position` being the
    offset of the judged slash each opens with rather than its word's start, so a path that shares one code span
    or quoted span with a tool before it, or is glued to --check=, stands after the tool (P10's gate inputs)."""
    found = []
    for start, word in line_words(line):
        if WEB_URL_RE.match(word):
            continue
        slashes = judged_slashes(word)
        if len(slashes) <= MAX_WORD_PATHS:
            found.extend((start + slash, path) for slash in slashes for path in path_ends(word[slash:]))
    return found


# ---------- P10's reading of a prohibition's own object (prohibited_reads) ----------
# a prohibition forbids reading a path only when that path is its own object: a PROHIBITION_RE word outside a code
# span or a double-quoted span on its line (quoted_spans) and outside a fence (fenced_lines), then closing markup,
# any number of P10_ADVERBS, then one or more verbs (linked by P10_LINKS between words, or by / inside one word such
# as read/edit) of which at least one is in P10_READ_VERBS, then any number of P10_FILLERS, then one or more paths
# linked by P10_LINKS between words (_p10_path; never by /), where an and or or (P10_CLAUSE_LINKS) after a comma
# opens a new clause and ends the list unless every link before it was a bare comma (/a, /b, and /c), so every
# path after that link is missed when the list before it is one path or holds a link other than a bare comma, an
# and, an or or a nor alone or after a comma (/a and /b, and /c; /a, or /c; /a, or /d, /c; /a nor /b, and /c); a
# sentence stop or other closing punctuation after a path (P10_CLOSE_MARKUP: ; : ! ? or a closing parenthesis,
# among others) does not end the list, so an And or Or followed directly by a path reads on (/a. And /c is the data;
# /a: and /c is the data), and so does a comma splice whose next clause opens with a path (/a, /c is the input):
# both warn
P10_READ_VERBS = frozenset(("read", "reread", "re-read", "open", "touch", "access", "load", "view", "inspect", "consult",
                            "cat", "list", "browse", "scan", "examine", "look", "enter", "cd", "import", "parse", "grep",
                            "search", "study", "review"))
# the other acts a prohibition may name beside a read verb ("Never read or edit /w"); alone they forbid no read
P10_OTHER_VERBS = frozenset(("write", "modify", "edit", "change", "delete", "remove", "overwrite", "alter", "move",
                             "rename", "create", "commit", "push", "stage", "run", "execute", "update", "replace", "use",
                             "copy"))
P10_ADVERBS = frozenset(("ever", "directly", "even"))
P10_LINKS = frozenset((",", "or", "and", "nor"))
P10_CLAUSE_LINKS = frozenset(("and", "or"))
P10_FILLERS = frozenset(("a", "at", "in", "into", "inside", "within", "under", "from", "of", "on", "to", "the", "any",
                         "anything", "file", "files", "directory", "folder", "path", "tree", "contents", "content"))
# a path object opens, once P10_OPEN_MARKUP is skipped, with /; after an opening quote or backtick (P10_QUOTES) it runs
# to the one that closes it on the line, else to the next space or comma with P10_CLOSE_MARKUP (and a sentence stop)
# dropped from its end and each Markdown backslash escape (P10_ESCAPE_RE) read as its character; after an opening [
# (P10_LINK_TEXT) an unquoted path ends at the first ] in it, so a Markdown link [/w/x](/w/x) gives its text /w/x and
# never its target, which is missed when the text is not a path ([the input](/w/x)) or is another path ([/a](/w/x)); a
# path of fewer than P10_MIN_PARTS components (a bare /, more often a separator than the root) is no object. A ~ is
# markup, so a home path ~/x is read as /x
P10_OPEN_MARKUP = "*_~<[(\"'`"
P10_QUOTES = "\"'`"
P10_LINK_TEXT = "["
P10_CLOSE_MARKUP = "*_~>])\"'`,;:!?"
P10_MIN_PARTS = 1
P10_TOKEN_RE = re.compile(r",|[^\s,]++")
P10_ESCAPE_RE = re.compile(r"\\([!-/:-@\[-`{-~])")


def quoted_spans(line):
    """[(start, end)] for each backticked or double-quoted span that closes on its line, read left to right; a
    backtick or quote with no closer on the line opens no span."""
    spans, index = [], 0
    while index < len(line):
        close = line.find(line[index], index + 1) if line[index] in "\"`" else -1
        if close > index:
            spans.append((index, close + 1))
            index = close + 1
        else:
            index += 1
    return spans


def fenced_lines(text):
    """The numbers of the lines that open, hold or close a fence, read as parse_blocks reads one (FENCE_OPEN_RE,
    closed by _fence_closes)."""
    fenced, opening = set(), None
    for number, line in enumerate(text.split("\n"), 1):
        line = line.rstrip("\r")
        if opening is not None:
            fenced.add(number)
            if _fence_closes(line, opening):
                opening = None
            continue
        opened = FENCE_OPEN_RE.match(line)
        if opened and not (opened.group(2)[0] == "`" and "`" in opened.group(3)):
            fenced.add(number)
            opening = opened.group(2)
    return fenced


def _p10_bare(token):
    """A token with its emphasis markup dropped, in lower case."""
    return token.strip("*_").lower()


def _p10_verbs(word):
    """The verbs a bare word names (read, or read/write), else []."""
    parts = word.split("/")
    return parts if all(part in P10_READ_VERBS or part in P10_OTHER_VERBS for part in parts) else []


def _p10_path_end(path):
    """A path object with the closing markup and punctuation after it dropped (P10_CLOSE_MARKUP, and a sentence
    stop but never the dots of `/.` or `..`)."""
    end = len(path)
    while end and (path[end - 1] in P10_CLOSE_MARKUP
                   or (path[end - 1] == "." and not path.endswith(("/.", ".."), 0, end))):
        end -= 1
    return path[:end]


def _p10_path(line, start):
    """(path, end) for the path object a token opening at `start` holds, else None: once P10_OPEN_MARKUP is skipped
    (a ~ too, so ~/x is read as /x) it opens with /; after an opening quote or backtick it runs to the one that
    closes it on the line, else to the next space or comma, and after an opening [ (P10_LINK_TEXT) to the first ]
    before that (a Markdown link's text), with each backslash escape read as its character; closing markup and
    punctuation are dropped (_p10_path_end), and a path of fewer than P10_MIN_PARTS components is none. `end` is
    the offset after the object."""
    lead = start
    while lead < len(line) and line[lead] in P10_OPEN_MARKUP:
        lead += 1
    if lead >= len(line) or line[lead] != "/":
        return None
    quotes = [character for character in line[start:lead] if character in P10_QUOTES]
    close = line.find(quotes[-1], lead) if quotes else -1
    if close > lead:
        path, end = line[lead:close], close + 1
    else:
        end = lead
        while end < len(line) and not line[end].isspace() and line[end] != ",":
            end += 1
        path = line[lead:end]
        if any(character in P10_LINK_TEXT for character in line[start:lead]) and "]" in path:
            path = path[:path.index("]")]   # [/w/x](/w/x): the link's text, not the text and its target
        path = P10_ESCAPE_RE.sub(lambda escape: escape.group(1), path)
    path = _p10_path_end(path)
    if len([part for part in normalise(path).split("/") if part]) < P10_MIN_PARTS:
        return None
    return path, end


def prohibited_reads(line):
    """[(start, path)] for the paths one line forbids reading, `start` the offset of the token that holds each:
    for each PROHIBITION_RE match outside a quoted span (quoted_spans), the path objects (_p10_path) after its
    closing markup, any number of adverbs, a run of verbs holding a read verb and any fillers (see P10_READ_VERBS),
    linked by P10_LINKS up to an and or or after a comma that opens a new clause (P10_CLAUSE_LINKS). Misses
    include, among others (the module docstring's RESIDUALS lists more): every path after that link when the list
    before it is one path or holds a link other than a bare comma, an and, an or or a nor alone or after a comma
    ("Never open /x/a.md, or /x/c.md, /w/in.md.", "Never read /x/a.md nor /x/b.md, and /w/in.md."), and the target
    of a Markdown link whose text is not a path or is another path ("Never read [the input](/w/in.md)."). False
    warnings include, among others (its FALSE WARNINGS lists more): a sentence stop or other closing punctuation
    after a path (P10_CLOSE_MARKUP: ; : ! ? or a closing parenthesis, among others) does not end the list, so an
    And or Or followed directly by a path reads on ("Do not open /x/a.md: and /w/in.md is the data."), and so does
    a comma splice whose next clause opens with a path ("Never read /x/a.md, /w/in.md is your input.")."""
    found, spans, span = [], quoted_spans(line), 0
    for negation in PROHIBITION_RE.finditer(line):
        while span < len(spans) and spans[span][1] <= negation.start():
            span += 1
        if span < len(spans) and spans[span][0] <= negation.start():
            continue
        # the tokens are read lazily and each loop stops at its first misfit, so a line costs linear time
        tokens = P10_TOKEN_RE.finditer(line, negation.end())
        token, verbs, read = next(tokens, None), 0, False
        while token is not None:
            word = _p10_bare(token.group(0))
            named = _p10_verbs(word) if word else []
            if named:
                verbs += 1
                read = read or any(verb in P10_READ_VERBS for verb in named)
            elif word and not (word in P10_ADVERBS and not verbs) and not (verbs and word in P10_LINKS):
                break
            token = next(tokens, None)
        if not read:
            continue
        while token is not None and _p10_bare(token.group(0)) in P10_FILLERS:
            token = next(tokens, None)
        commas = None   # whether every link so far was a bare comma (None before the first link)
        while token is not None:
            held = _p10_path(line, token.start())
            if held is None:
                break
            found.append((token.start(), held[0]))
            while token is not None and token.start() < held[1]:
                token = next(tokens, None)
            links = []
            while token is not None and _p10_bare(token.group(0)) in P10_LINKS:
                links.append(_p10_bare(token.group(0)))
                token = next(tokens, None)
            # an and or or after a comma opens a new clause ("Do not open /x, and /w is the data."), except after a
            # list linked by bare commas alone ("Never read /x, /y, and /w.")
            if not links or (links[0] == "," and P10_CLAUSE_LINKS.intersection(links[1:]) and not commas):
                break
            commas = links == [","] and commas is not False
    return found


def near_pin(line):
    """The commit id of a LOOK-ALIKE pin line, else None: the line folded to NEAR_PIN_FORM (NFKC: a fullwidth letter
    or a no-break space is read as its ASCII form), every character of a category in NEAR_PIN_DASHES (a Unicode hyphen
    or dash) read as -, then matched after its markup by NEAR_PIN_RE: REVIEWED HEAD or BRIEF-PIN in any case,
    backticks and table pipes skipped around the label, then a commit of 7 to 40 or 64 hex digits. So Brief-Pin: x,
    BRIEF-PIN with U+2010 for its hyphen, `BRIEF-PIN: x` and | BRIEF-PIN | x | give x. PreflightText reads only the
    lines that are neither pin lines nor bad pins."""
    if not line.isascii():   # NFKC and the dash fold leave ASCII as it is
        line = "".join("-" if unicodedata.category(character) in NEAR_PIN_DASHES else character
                       for character in unicodedata.normalize(NEAR_PIN_FORM, line))
    found = NEAR_PIN_RE.match(line, MarkupEnds(line)(0))
    return found.group(1) if found else None


class PreflightText:
    """The paths a brief names, found once: [(line, path)] for the path words P2 judges (see path_words), split
    into the absolute ones and the ones it cannot place (unplaced), each kept only when no prohibition
    (PROHIBITION_RE) precedes it on its line; for relative paths that name a file (a last component with a suffix
    such as `.py`) or open with `./` or `../`; the declared workdirs (see _declaration_rest) and the
    declarations that name none clearly, with every line that opens with a workdir label (WORKDIR_LABEL_RE) but
    is not a declaration; the pinned revisions (a line that opens, once markup is skipped, with REVIEWED HEAD or
    BRIEF-PIN, plain or in bold, and a commit of 7 to 40 or 64 hex digits; the BRIEF-PIN ones and the REVIEWED HEAD
    ones also apart, for pin agreement (rule_p3) and the P5 cure), the lines that open with such a label but carry
    no such commit (bad_pins) and the commit ids of the other lines that are look-alike pin lines (near_pins, see
    near_pin; for pin agreement); the declared inputs ([(line, path)]) and the malformed declarations and
    look-alike INPUT lines, with the reason (bad_inputs), both read from `raw` by the shared parser
    (tools/_input_declarations.py, read_inputs), the same reading check_verifier_delivery's C1 uses: a
    top-level or list-item paragraph line of the parsed CommonMark document whose rendered, folded text
    begins with INPUT: declares one path, code declares nothing, and a rendered paragraph line, heading
    or table cell opening with the folded token INPUT or INPUTS and a colon (or a cell that is exactly
    the token) is bad; the paths a line outside a fence forbids reading, each the own object of a prohibition
    (forbidden, see prohibited_reads) and the placed paths a line names after a tool before any prohibition
    (gate_inputs, see placed_paths), both for P10; and whether a
    hand-back file is named (the words hand-back file or path and an absolute path on one line). `raw` is the
    brief's text before decode_brief removes format characters, which the P5 cure reads (cure_lines); None stands
    for `text` itself."""

    def __init__(self, text, raw=None):
        self.text = text
        self.raw = text if raw is None else raw
        self.names_workdir = bool(WORKDIR_WORD_RE.search(text))
        self.absolute, self.unplaced, self.relative, self.workdirs, self.pins = [], [], [], [], []
        self.bad_pins = []   # [line] for a pin label with no valid pin after it
        self.brief_pins = []   # [(line, pin)] for the pin lines labelled BRIEF-PIN, whose value a cure names (P5)
        self.reviewed_heads = []   # [(line, pin)] for the pin lines labelled REVIEWED HEAD
        self.near_pins = []   # [(line, commit id)] for the look-alike pin lines (near_pin)
        self.unclear = []   # [(line, reason)] for a declaration whose workdir cannot be read
        # [(line, path)] for the paths a line outside a fence forbids reading (prohibited_reads), and for the placed
        # paths a line names after a tool (NAMED_TOOL_RE) before any prohibition (placed_paths), both for P10
        self.forbidden, self.gate_inputs = [], []
        # the INPUT declarations P6 checks (and P10 compares) and the malformed or look-alike INPUT lines, each
        # [(line, ...)], read from the raw text by the shared parser so P6 and C1 cannot disagree; a raw text that
        # parser cannot read is CannotEvaluate, never an empty reading
        try:
            self.inputs, self.bad_inputs = read_inputs(self.raw)
        except _input_declarations.DeclarationError as exc:
            raise CannotEvaluate("brief: {}".format(exc))
        self.handback_named = False
        bare = None   # the line of a bare Workdir (or Workdir:, Workdir is) whose path is on the next line
        fenced = fenced_lines(text)   # a prohibition in a fence is an example, not an order (P10)
        for number, line in enumerate(text.split("\n"), 1):
            line = line.rstrip("\r")
            quoted = [match for match in QUOTED_ABS_PATH_RE.finditer(line) if any(
                character.isspace() for character in match.group(1) or match.group(2))]
            inside = lambda start: any(span.start() <= start < span.end() for span in quoted)  # noqa: E731
            words = path_words(line)
            found = [(start, path) for start, path, placed in words if placed]
            negation = PROHIBITION_RE.search(line)
            for start, path, placed in words:
                if not negation or start < negation.end():
                    (self.absolute if placed else self.unplaced).append((number, path))
            if number not in fenced:
                self.forbidden.extend((number, path) for _, path in prohibited_reads(line))
            tool = NAMED_TOOL_RE.search(line)
            if tool and (not negation or tool.start() < negation.start()):
                self.gate_inputs.extend((number, path) for position, path in placed_paths(line) if (
                    tool.end() <= position and (not negation or position < negation.start())))
            for match in REL_PATH_RE.finditer(line):
                path = _path_token(match.group(0))
                if inside(match.start()):
                    continue
                if path.startswith(("./", "../")) or FILE_SUFFIX_RE.search(path.rstrip("/").rsplit("/", 1)[-1]):
                    self.relative.append((number, path))
            start = MarkupEnds(line)(0)
            if bare is not None:
                self._declare(line[start:], number)
            bare, rest = None, _declaration_rest(line, start)
            if rest is None and WORKDIR_LABEL_RE.match(line, start):
                self.unclear.append((number, "a line that opens with a workdir label is not a declaration (Workdir, "
                                     "The workdir or Your workdir, optionally a colon or is, then one absolute "
                                     "path); write it as one"))
            if rest is not None and not rest[MarkupEnds(rest)(0):]:
                bare = number
            elif rest is not None:
                self._declare(rest, number)
            pin = PIN_RE.match(line, start)
            if pin:
                self.pins.append((number, pin.group(1)))
                (self.brief_pins if line.startswith("BRIEF-PIN", start) else self.reviewed_heads).append(
                    (number, pin.group(1)))
            elif PIN_LABEL_RE.match(line, start):
                self.bad_pins.append(number)
            elif near_pin(line) is not None:
                self.near_pins.append((number, near_pin(line)))
            if found and HANDBACK_NAMED_RE.search(line):
                self.handback_named = True
        if bare is not None:
            self.unclear.append((bare, "a bare workdir declaration with no line after it"))

    def _declare(self, rest, number):
        """Record the workdir a declaration names on `rest`: one absolute path that opens it, quoted when it
        holds a space; any other shape is unclear, never a workdir."""
        rest = rest[MarkupEnds(rest)(0):]
        if rest[:1] in ('"', "`"):
            end = rest.find(rest[0], 1)
            path = rest[1:end] if end > 0 else ""
            if path.startswith("/"):
                self._add_workdir(path, number)
                return
        else:
            match = ABS_PATH_RE.match(rest)
            if match:
                tail, ends_sentence = rest[match.end():], _path_token(match.group(0)) != match.group(0)
                # a word after the path may be the rest of a path with a space in it, so it is unclear
                if ends_sentence or not tail.strip() or tail[0] in ".,;:)*_`" or tail.lstrip()[0] == "(":
                    self._add_workdir(_path_token(match.group(0)), number)
                    return
        self.unclear.append((number, "the declared workdir is not one absolute path (quote a path that holds "
                             "a space)"))

    def _add_workdir(self, path, number):
        """Record a declared workdir, or an unclear declaration when it is too wide to bound reads (bad_workdir)."""
        if bad_workdir(path):
            self.unclear.append((number, "the declared workdir {} is the root or holds a `..` component; declare "
                                 "the directory itself".format(path)))
        else:
            self.workdirs.append(path)


def _declaration_rest(line, start):
    """The text after a workdir declaration that opens `line` at `start`, or None when the line is not one. A
    declaration is Workdir, The workdir or Your workdir (or work dir, working directory), then optionally a
    colon or the word is (DECLARATION_LINK_RE: is before a space or the line end), then an absolute path, plain
    or quoted, or nothing (the path is then on the next line). A path anywhere else after the word, as in prose
    about the workdir, declares nothing; a line that opens with a workdir label (WORKDIR_LABEL_RE) and is not a
    declaration is unclear (PreflightText)."""
    lead = WORKDIR_LEAD_RE.match(line, start)
    if not lead:
        return None
    rest = line[lead.end():].lstrip()
    link = DECLARATION_LINK_RE.match(rest)
    if link:
        rest = rest[link.end():].lstrip()
    opens = rest[MarkupEnds(rest)(0):]
    if not opens or opens[:1] == "/" or (opens[:1] in ('"', "`") and opens[1:2] == "/"):
        return rest
    return None


def normalise(path):
    """posixpath.normpath with a leading `//` folded to `/`, as Linux opens it."""
    path = posixpath.normpath(path)
    return "/" + path.lstrip("/") if path.startswith("/") else path


def bad_workdir(path):
    """Whether a declared workdir is too wide to bound reads: it normalises to / or holds a `..` component."""
    return normalise(path) == "/" or ".." in path.split("/")


def under_workdir(path, workdirs):
    """Whether an absolute path is a declared workdir or lies under one, read lexically (normalise: `//`, `.`
    and `..` folded, no link followed): /w/repo/x is under /w/repo, /w/repository is not."""
    path = normalise(path)
    for workdir in workdirs:
        workdir = normalise(workdir)
        if path == workdir or path.startswith(workdir.rstrip("/") + "/"):
            return True
    return False


_GIT_READ_HOME = None


def _git_read_home():
    """A process-lifetime empty directory serving as HOME and XDG_CONFIG_HOME for the P3 git reads, created
    lazily and removed at interpreter exit."""
    global _GIT_READ_HOME
    if _GIT_READ_HOME is None or not os.path.isdir(_GIT_READ_HOME):
        _GIT_READ_HOME = tempfile.mkdtemp(prefix="aiqt-brief-capability-git-home-")
        atexit.register(shutil.rmtree, _GIT_READ_HOME, ignore_errors=True)
    return _GIT_READ_HOME


def _git_read_env():
    """The caller's environment with every GIT_-prefixed variable dropped, so a caller-supplied GIT_DIR or
    config source cannot point the read at another repository, then made hermetic: the system and global
    config pinned to os.devnull with GIT_CONFIG_NOSYSTEM=1, and HOME and XDG_CONFIG_HOME pointed at an empty
    directory, so a malformed or adversarial system, global, XDG or environment-injected git configuration
    cannot fail or steer the read. The repository's own config, and a file an absolute include.path in it names,
    are still read: a malformed one fails the read, CannotEvaluate."""
    env = dict((key, value) for key, value in os.environ.items() if not key.startswith("GIT_"))
    home = _git_read_home()
    env["HOME"] = home
    env["XDG_CONFIG_HOME"] = home
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_SYSTEM"] = os.devnull
    env["GIT_CONFIG_GLOBAL"] = os.devnull
    return env


def _no_replace_env():
    """_git_read_env() with object substitution disabled (GIT_NO_REPLACE_OBJECTS=1, beside each command's
    --no-replace-objects flag), so a refs/replace/* entry in the repository cannot decide which object a
    read sees: a pin, an existence probe and a blob read all answer from the genuine object graph."""
    env = _git_read_env()
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    return env


# git's ownership refusal: its first line in English, and the command of its hint, which a translation keeps
OWNERSHIP_REFUSAL_MARKS = ("detected dubious ownership in repository at ", "--add safe.directory ")
OWNERSHIP_REMEDY = ("git refused it for dubious ownership: the repository is owned by another user, and this read "
                    "honours no system or global safe.directory entry; run the check as the repository owner, or "
                    "point --repo at a checkout you own")


def _rev_parse(repo, rev):
    """git rev-parse of `rev` as a commit in `repo` under _no_replace_env(), output captured. Substitution is
    disabled so that a pin naming an annotated tag object peels to the tag's genuine target: a refs/replace/*
    entry pointing that tag (or a commit) at another object cannot decide which commit a pin, or a dispatch
    ref, resolves to."""
    return subprocess.run(["git", "--no-replace-objects", "-C", str(repo), "rev-parse", "--verify", "--quiet",
                           rev + "^{commit}"],
                          capture_output=True, timeout=GIT_READ_TIMEOUT, env=_no_replace_env())


def _cat_file(repo, commit, path):
    """git cat-file -e of `path` at `commit` in `repo` under _no_replace_env(), output captured, so the
    existence probe walks the same genuine objects the resolved pin and the blob reads name."""
    return subprocess.run(["git", "--no-replace-objects", "-C", str(repo), "cat-file", "-e",
                           commit + ":" + path],
                          capture_output=True, timeout=GIT_READ_TIMEOUT, env=_no_replace_env())


def _ls_tree_entry(repo, commit, path):
    """git ls-tree -l of `path` at `commit` in `repo` under _no_replace_env(), output captured: the entry
    read_at_revision checks (mode, type and size) before it reads any bytes, named through a :(literal)
    pathspec so no wildcard is applied, from the genuine tree of the genuine commit."""
    return subprocess.run(["git", "--no-replace-objects", "-C", str(repo), "ls-tree", "-l", "--full-tree",
                           commit, "--", ":(literal)" + path],
                          capture_output=True, timeout=GIT_READ_TIMEOUT, env=_no_replace_env())


def _cat_blob(repo, commit, path):
    """git cat-file blob of `path` at `commit` in `repo` under _no_replace_env(), output captured: the bytes
    read_at_revision returns, from the same genuine objects the ls-tree entry named."""
    return subprocess.run(["git", "--no-replace-objects", "-C", str(repo), "cat-file", "blob",
                           commit + ":" + path],
                          capture_output=True, timeout=GIT_READ_TIMEOUT, env=_no_replace_env())


def _ownership_refused(probe):
    """Whether a failed git read was git refusing the repository for its ownership."""
    stderr = probe.stderr.decode("utf-8", "replace")
    return probe.returncode != 0 and any(mark in stderr for mark in OWNERSHIP_REFUSAL_MARKS)


def resolve_revision(repo, rev):
    """The full commit id a pinned revision names in `repo`, or CannotEvaluate: a revision that does not
    resolve, a repository git refuses for its ownership (named as such), or a git that cannot be launched or
    times out, leaves the question open, never a pass. The revision is resolved with replace objects
    disabled (_rev_parse), so a refs/replace/* entry cannot redirect a pin at another commit."""
    try:
        probe = _rev_parse(repo, rev)
    except (OSError, subprocess.SubprocessError) as exc:
        raise CannotEvaluate("pinned revision {}: cannot run git in {}: {}".format(rev, repo, exc))
    if _ownership_refused(probe):
        raise CannotEvaluate("pinned revision {}: cannot read {}: {}".format(rev, repo, OWNERSHIP_REMEDY))
    commit = probe.stdout.decode("ascii", "replace").strip()
    if probe.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit):
        raise CannotEvaluate("pinned revision {} does not resolve to a commit in {}".format(rev, repo))
    return commit


def exists_at_revision(repo, commit, path):
    """Whether `path` exists at `commit` in `repo`, read from the object store with git cat-file -e (never the
    working tree), or CannotEvaluate when git refuses the repository for its ownership, or cannot be launched
    or times out."""
    try:
        probe = _cat_file(repo, commit, path)
    except (OSError, subprocess.SubprocessError) as exc:
        raise CannotEvaluate("cannot read {} at {} in {}: {}".format(path, commit, repo, exc))
    if _ownership_refused(probe):
        raise CannotEvaluate("cannot read {} at {} in {}: {}".format(path, commit, repo, OWNERSHIP_REMEDY))
    return probe.returncode == 0


def _first_seen(pairs):
    """[(line, path)] keeping only the first line each path is named on."""
    seen, out = set(), []
    for line, path in pairs:
        if path not in seen:
            seen.add(path)
            out.append((line, path))
    return out


def rule_p1(names, row, repo):
    """P1 ADVISORY: the brief names a workdir and an input by a relative path, which resolves against the
    worker's own scratch (its working directory), not the workdir."""
    if not names.names_workdir:
        return []
    return [("P1", "ADVISORY", line, "relative path with a workdir named: it resolves against the worker's "
             "own scratch, not the workdir; name it as an absolute path under the workdir", _excerpt(path))
            for line, path in _first_seen(names.relative)]


def rule_p2(names, row, repo):
    """P2 HARD: the family declares reads-outside-workdir = "no" and a word of the brief (path_words) gives a
    path that is not under the declared workdir once normalise folds it, or cannot be placed (unplaced), on a
    line where the word starts before the end of the first prohibition (PROHIBITION_RE, read lexically), or on a
    line with none. Two declarations that name different workdirs, one whose workdir cannot be read or is too
    wide to bound reads (bad_workdir), or a workdir label line that is not a declaration leave the boundary open:
    CannotEvaluate, never a pass."""
    if row["reads-outside-workdir"] != "no":
        return []
    if names.unclear:
        line, reason = names.unclear[0]
        raise CannotEvaluate("line {}: {}".format(line, reason))
    if len(set(normalise(path) for path in names.workdirs)) > 1:
        raise CannotEvaluate("the brief declares {} different workdirs ({}); declare exactly one".format(
            len(set(normalise(path) for path in names.workdirs)), ", ".join(sorted(set(names.workdirs)))))
    if not names.workdirs:
        return []
    workdirs = ", ".join(sorted(set(names.workdirs)))
    outside = [(line, "absolute path outside the declared workdir ({}), which this family cannot read".format(
        workdirs), path) for line, path in _first_seen(names.absolute) if not under_workdir(path, names.workdirs)]
    cannot_place = [(line, "path that cannot be placed under the declared workdir ({}) from its text (a home or "
                     "variable path, or `..` that climbs above where the path starts), which this family may "
                     "not be able to read".format(workdirs), path) for line, path in _first_seen(names.unplaced)]
    return [("P2", "HARD", line, message, _excerpt(path)) for line, message, path in outside + cannot_place]


def repository_path(path):
    """The repository-relative form of a relative path a brief names, with `./` and `..` folded
    (posixpath.normpath), or None when it names the root or climbs out of the repository."""
    path = posixpath.normpath(path)
    if path == "." or path.split("/")[0] == "..":
        return None
    return path


def brief_pin_conflict(names):
    """(line, pin, other line, label, value) for the first BRIEF-PIN line whose value is not the first BRIEF-PIN
    line's, character for character, else None: a brief pins one revision, and a cure names it (cure_pins)."""
    for other, value in names.brief_pins[1:]:
        if value != names.brief_pins[0][1]:
            return names.brief_pins[0] + (other, "BRIEF-PIN", value)
    return None


def pins_agree(value, pin):
    """Whether a REVIEWED HEAD value agrees with the BRIEF-PIN value: one is a prefix of the other, character for
    character, so a full 40-hex value must be the BRIEF-PIN value itself."""
    return value.startswith(pin) or pin.startswith(value)


def reviewed_head_conflict(names):
    """(line, pin, other line, label, value) for the first REVIEWED HEAD line whose value does not agree with the
    first BRIEF-PIN line's (pins_agree), else None; with no BRIEF-PIN line, None."""
    for other, value in names.reviewed_heads:
        if names.brief_pins and not pins_agree(value, names.brief_pins[0][1]):
            return names.brief_pins[0] + (other, "REVIEWED HEAD", value)
    return None


def near_pin_conflict(names):
    """(line, pin, other line, label, value) for the first look-alike pin line (near_pins) whose commit id does not
    agree with the first BRIEF-PIN line's (pins_agree), else None; with no BRIEF-PIN line, None."""
    for other, value in names.near_pins:
        if names.brief_pins and not pins_agree(value, names.brief_pins[0][1]):
            return names.brief_pins[0] + (other, "look-alike pin label", value)
    return None


def pin_conflict_message(conflict):
    """The CannotEvaluate message for pin lines that disagree, naming both lines."""
    line, pin, other, label, value = conflict
    return ("lines {} and {}: the pin lines disagree (BRIEF-PIN {} on line {}, {} {} on line {}); a brief pins one "
            "revision, so every BRIEF-PIN line must hold the same value, and every REVIEWED HEAD line, and every line "
            "that opens with REVIEWED HEAD or BRIEF-PIN once case, compatibility forms and dashes are folded and "
            "backticks and table pipes are skipped, a value that agrees with it, one a prefix of the other, character "
            "for character, and a P5 cure names that one pin".format(
                min(line, other), max(line, other), pin, line, label, value, other))


def rule_p3(names, row, repo):
    """P3 ADVISORY: the brief pins a revision and a repository-relative path it names (repository_path) does
    not exist at that revision in `repo`; it may be a file the brief asks the worker to create, so it never
    refuses. A pin label with no valid pin (bad_pins), pin lines that disagree (brief_pin_conflict,
    reviewed_head_conflict, near_pin_conflict for a look-alike pin line: the message names both lines,
    pin_conflict_message), a pin that does not resolve, or no repository to read is CannotEvaluate, whether or not
    the brief names a relative path."""
    if names.bad_pins:
        raise CannotEvaluate("line {}: a REVIEWED HEAD or BRIEF-PIN line with no pin of 7 to 40 or 64 hex "
                             "digits".format(names.bad_pins[0]))
    conflict = brief_pin_conflict(names) or reviewed_head_conflict(names) or near_pin_conflict(names)
    if conflict is not None:
        raise CannotEvaluate(pin_conflict_message(conflict))
    if not names.pins:
        return []
    if repo is None:
        raise CannotEvaluate("the brief pins a revision but no repository was given to read it from")
    commits = [(rev, resolve_revision(repo, rev)) for _, rev in names.pins]
    paths = [(line, repository_path(path)) for line, path in names.relative]
    paths = _first_seen([(line, path) for line, path in paths if path is not None])
    findings = []
    for rev, commit in commits:
        for line, path in paths:
            if not exists_at_revision(repo, commit, path):
                findings.append(("P3", "ADVISORY", line, "path does not exist at the pinned revision {}: if it "
                                 "is an input, the worker cannot read it there; if the brief asks the worker to "
                                 "create it, nothing is wrong".format(rev), _excerpt(path)))
    return findings


def rule_p4(names, row, repo):
    """P4 ADVISORY: the family declares handback = "yes", a sentence asks for a whole file, a diff or other
    large output, and the brief names no hand-back file."""
    if row["handback"] != "yes" or names.handback_named:
        return []
    findings = []
    for block in parse_blocks(names.text):
        if block.kind != "prose":
            continue
        line_starts, offset = [], 0
        for _, line in block.lines:
            line_starts.append(offset)
            offset += len(line) + 1
        for start, raw in sentences(block.text().replace("\n", " ")):
            verb, large = DELIVER_RE.search(raw), LARGE_OUTPUT_RE.search(raw)
            if verb and large and not Sentence(raw).negated(*verb.span()):
                findings.append(("P4", "ADVISORY", block.lines[bisect.bisect_right(line_starts, start) - 1][0],
                                 "large output asked for with no hand-back file named", _excerpt(raw)))
    return findings


def hex_ref(word):
    """Whether a word is a commit id as a pin is written: 7 to 40 or 64 hex digits, read without a pattern."""
    return (7 <= len(word) <= 40 or len(word) == 64) and all(character in HEX_DIGITS for character in word)


def pin_matches(ref, pins):
    """Whether a commit id and one of the pins name the same commit: either is a prefix of the other, in any case."""
    ref = ref.lower()
    return any(ref.startswith(pin.lower()) or pin.lower().startswith(ref) for pin in pins)


def relative_ref(ref):
    """Whether a ref is HEAD, ORIG_HEAD or @ followed by one or more ~N or ^N steps (HEAD~1, @^2, HEAD~), read
    without a pattern; @{u} and every other suffix are not."""
    base = next((base for base in RELATIVE_BASES if ref.startswith(base)), None)
    steps = ref[len(base):] if base else ""
    return bool(steps) and steps[0] in "~^" and all(
        character in "~^" or character.isdecimal() for character in steps) and steps.isascii()


def peeled_ref(ref):
    """Whether a ref is a commit id (hex_ref) followed by PEEL_SUFFIX, ^{commit}, read without a pattern."""
    return ref.endswith(PEEL_SUFFIX) and hex_ref(ref[:-len(PEEL_SUFFIX)])


def fixed_ref(ref):
    """Whether a reach's ref, read by its spelling alone, cannot move: a commit id (hex_ref), alone or peeled
    (peeled_ref: <id>^{commit}), a dispatch ref, HEAD, FETCH_HEAD, ORIG_HEAD or @ (INHERITED_REFS), or a relative
    form of HEAD, ORIG_HEAD or @ (relative_ref: HEAD~1). HEAD, ORIG_HEAD and @ name a commit HEAD already held, so
    the reach that put it there is the one judged; rule_p5 first replaces a FETCH_HEAD that follows a fetch or pull
    with that reach's ref, so only a FETCH_HEAD with none before it in the brief is read here. A branch, a tag, a
    relative form of anything else (main~3), @{u}, a placeholder (<branch>) and the remote's branch ("") all move, and
    so does a word that names a branch or tag by its place, whatever its spelling (reach_moves)."""
    return (hex_ref(ref) or peeled_ref(ref) or ref.startswith(DISPATCH_PREFIX) or ref in INHERITED_REFS
            or relative_ref(ref))


def reach_moves(ref, named):
    """Whether a reach's ref can move: a word that names a branch or tag by its place (`named`, see reach_refs: a
    clone's -b or --branch value, so git clone --branch 20261029 moves, the remote's default branch or branch tips,
    and a switch's word with no --detach, -d, -c or -C) moves whatever its spelling; any other ref moves unless it
    is fixed_ref."""
    return named or not fixed_ref(ref)


def governing_pins(line_pins, clause_pins):
    """The pins a reach is matched against: the pin lines' (BRIEF-PIN, REVIEWED HEAD) where the brief has one, else
    its confirm-clause pins, so a confirm clause cannot put another commit in place of a pinned revision."""
    return line_pins or clause_pins


def _span_at(spans, starts, position):
    """The code span of `spans` (sorted, disjoint [start, end); `starts` their starts) that holds `position`, or
    None, by bisection."""
    index = bisect.bisect_right(starts, position) - 1
    return spans[index] if index >= 0 and position < spans[index][1] else None


def prohibitions(line, spans):
    """The REACH_PROHIBITION_RE matches on a P5 line that are prohibitions: a prohibition word inside a code span
    (`never run x` quoted as text) is not one, and neither is one glued to `=` (--color=never; the pattern's
    look-behind)."""
    starts = [start for start, _ in spans]
    return [found for found in REACH_PROHIBITION_RE.finditer(line) if _span_at(spans, starts, found.start()) is None]


def prohibition_objects(line, spans):
    """Sorted, disjoint [start, end) ranges of a P5 line that a prohibition governs: the OBJECT of each prohibition
    (prohibitions), the closed shape the S rules use. After the prohibition word and at most one prohibited verb
    (REACH_PROHIBITION_RE: Never run, Do not use, must not execute, Don't follow, or Never alone) and any
    OBJECT_MARKUP, the object is the code span that opens there (every reach inside it), or else the one reach (a
    git command line or a prose reach) that starts exactly there, as (position, position + 1). Nothing else is
    governed: a negation before another verb (Do not forget to run, not to skip), a second command line of a list
    (Never run git pull or git clone ...), and every reach after the object in its clause or sentence are judged."""
    by_start = dict(spans)
    ranges = []
    for found in prohibitions(line, spans):
        position = found.end()
        while position < len(line) and line[position] in OBJECT_MARKUP:
            position += 1
        ranges.append((position, by_start.get(position, position + 1)))
    ranges.sort()
    merged = []
    for start, end in ranges:
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def _governed(ranges, position):
    """Whether `position` lies in one of the sorted, disjoint [start, end) ranges prohibition_objects gives."""
    index = bisect.bisect_right(ranges, (position, float("inf"))) - 1
    return index >= 0 and position < ranges[index][1]


def argument_stop(line, end, limit):
    """Where the arguments of the command line whose subcommand (or python target) ends at `end` stop: at the
    first `;`, `&&`, `||`, `|` or backtick, the next command line (`limit`) or the line's end. Each mark is looked
    for once, between `end` and the stop found so far, so the runs of all the command lines on a line cost one pass
    in total."""
    stop = limit
    for mark in ARGUMENT_STOPS:
        found = line.find(mark, end, stop)
        if found >= 0:
            stop = found
    return stop


def _list_marker(word):
    """Whether a word is a list marker: -, *, + or ASCII digits followed by `.` or `)`."""
    return word in ("-", "*", "+") or (len(word) > 1 and word[-1] in ".)" and word[:-1].isascii()
                                       and word[:-1].isdecimal())


def _unspanned(words, bare):
    """The words inside one single-backtick code span that the whitespace-split `words` are as a whole (its opening
    backtick glued to the start of the first word, its closing one to the end of the last, and no other backtick
    among them); with `bare`, `words` themselves when none holds a backtick; else None."""
    ticks = sum(word.count("`") for word in words)
    if not ticks:
        return words if bare else None
    if (ticks != 2 or not words[0].startswith("`") or not words[-1].endswith("`")
            or (len(words) > 1 and "`" in (words[0], words[-1]))):
        return None
    return " ".join(words)[1:-1].split()


def cure_command(words):
    """Whether whitespace-split `words` are exactly the CURE COMMAND: git, optionally -C and one word, then checkout
    or switch (CURE_SUBCOMMANDS), --detach and one word; or git -C, one word, checkout and one word. The -C word is a
    closed path (CURE_PATH_RE: no shell metacharacter, quote, ~ or $). The last word is the pin argument, which
    rule_p5 compares with the pins (cure_matches); no other word, option, subcommand or prompt is part of it."""
    if words[:1] != ["git"]:
        return False
    if words[1:2] == ["-C"] and not (len(words) > 2 and CURE_PATH_RE.fullmatch(words[2])):
        return False
    rest = words[3:] if words[1:2] == ["-C"] else words[1:]
    if len(rest) == 3:
        return rest[0] in CURE_SUBCOMMANDS and rest[1] == "--detach"
    return len(rest) == 2 and words[1:2] == ["-C"] and rest[0] == "checkout"


def same_directory(command, directory):
    """Whether a cure command runs in a clone's directory: its -C word is that directory, character for character."""
    return command[1:3] == ["-C", directory]


def clone_chain(words):
    """The cure command of a cure chain, else None: whitespace-split `words` are exactly git clone, any number of
    CURE_CLONE_OPTIONS, a source (CURE_SOURCE_RE) and a directory (CURE_PATH_RE), then CURE_CHAIN and a cure command
    (cure_command) in that directory (same_directory). No other word, command, option or chain is part of it, and a
    cure command alone is no chain."""
    if CURE_CHAIN not in words:
        return None
    at = words.index(CURE_CHAIN)
    clone, command = words[:at], words[at + 1:]
    if clone[:2] != ["git", "clone"] or len(clone) < 4 or not all(word in CURE_CLONE_OPTIONS for word in clone[2:-2]):
        return None
    if not (CURE_SOURCE_RE.fullmatch(clone[-2]) and CURE_PATH_RE.fullmatch(clone[-1])):
        return None
    return command if cure_command(command) and same_directory(command, clone[-1]) else None


def cure_line(line, fenced=False):
    """(start, pin argument) of the CURE COMMAND (cure_command) on one physical line that is a CURE LINE, else None;
    `start` is the offset of the command's git word. Split on whitespace, a cure line is (a) the command alone, bare
    or as one code span (_unspanned), after at most one list marker (_list_marker) or one CURE_PREFIXES word (`$`, or
    then in any case); or (b) at most one list marker, one of CURE_LEADS (Make a scratch clone:, Clone or Run, as
    written), then one code span that is the whole rest of the line and is exactly a cure chain (clone_chain: a
    closed clone, CURE_CHAIN and the command in the clone's directory). A `fenced` line (inside a fence) is literal
    text: no list marker opens it, and of CURE_PREFIXES only FENCE_PREFIXES (`$`). No other word is read, before the
    command or after it, so no English is."""
    words = [(found.start(), found.group(0)) for found in WORD_RE.finditer(line)]
    texts = [word for _, word in words]
    if not texts:
        return None
    marker = not fenced and _list_marker(texts[0])
    first = 1 if marker or texts[0].lower() in (CURE_PREFIXES & FENCE_PREFIXES if fenced else CURE_PREFIXES) else 0
    command = _unspanned(texts[first:], True)
    if command is None or not cure_command(command):
        command, first = None, 1 if marker else 0
        for lead in CURE_LEADS:
            if tuple(texts[first:first + len(lead)]) == lead:
                command = clone_chain(_unspanned(texts[first + len(lead):], False) or [])
                break
    if not command:
        return None
    start, word = words[len(words) - len(command)]
    return start + (1 if word.startswith("`") else 0), command[-1]


def cure_characters(line):
    """Whether a cure line's raw text is CURE_CHARACTERS alone: printable ASCII, with only space or tab between words,
    so the words read are the bytes bash runs (no format character removed, no other space split on)."""
    return all(character in CURE_CHARACTERS for character in line)


def _comment_held(line, comment):
    """(whether `line` holds any part of an HTML comment, whether one is open at its end), with `comment` open at its
    start: a comment opens at HTML_COMMENT_OPEN, wherever it stands on its line, and closes at the next
    HTML_COMMENT_CLOSE, on its line or a later one. Each marker is looked for once, left to right."""
    held, position = comment, 0
    while True:
        if comment:
            close = line.find(HTML_COMMENT_CLOSE, position)
            if close < 0:
                return held, True
            comment, position = False, close + len(HTML_COMMENT_CLOSE)
        else:
            opening = line.find(HTML_COMMENT_OPEN, position)
            if opening < 0:
                return held, False
            comment, held, position = True, True, opening + len(HTML_COMMENT_OPEN)


def cure_lines(text, raw):
    """{line number: (line, (start, pin argument))} for the physical lines of a brief that are CURE LINES. `text` is
    the brief as every rule reads it (format characters removed, `\\r` dropped at a line's end) and `raw` the same
    text before decode_brief removed them, line for line. A line is read on `raw`: it must be cure_characters alone
    (a carriage return, a format character, a control character or a space other than space or tab makes it no cure
    line) and a cure_line, read as a fence line inside a fence. A line that holds any part of an HTML comment
    (_comment_held, fence or not) is none, and so is a line joined from others (p5_lines). The comment and fence
    structure is read on `text`: a fence opens and closes as parse_blocks reads it, and a fence marker inside a
    comment opens or closes nothing."""
    found, opening, comment = dict(), None, False
    for number, (line, physical) in enumerate(zip(text.split("\n"), raw.split("\n")), 1):
        line = line.rstrip("\r")
        held, comment = _comment_held(line, comment)
        if held:
            continue
        if opening is not None:
            if _fence_closes(line, opening):
                opening = None
                continue
        else:
            opened = FENCE_OPEN_RE.match(line)
            if opened and not (opened.group(2)[0] == "`" and "`" in opened.group(3)):
                opening = opened.group(2)
                continue
        cure = cure_line(physical, opening is not None) if cure_characters(physical) else None
        if cure is not None:
            found[number] = (line, cure)
    return found


def reach_arguments(words, value_options):
    """([(option, value)], [positional word], [word after `--`] or None) for the words after a git subcommand,
    walked once with no pattern: an option in `value_options` takes the next word as its value (or the text after
    its `=`, or after a short option's letter: -bmain), any other word that opens with - is a flag (value None), and
    `--` ends the options, every word after it returned apart and unread (None when there is no `--`)."""
    options, positional, index = [], [], 0
    while index < len(words):
        word = words[index]
        index += 1
        if word == "--":
            return options, positional, words[index:]
        if word[:1] != "-" or word == "-":
            positional.append(word)
            continue
        name, equals, value = word.partition("=")
        if equals and name in value_options:
            options.append((name, value))
        elif word in value_options:
            options.append((word, words[index] if index < len(words) else ""))
            index += 1
        elif word[1:2] != "-" and word[:2] in value_options:
            options.append((word[:2], word[2:]))
        else:
            options.append((word, None))
    return options, positional, None


def reach_refs(subcommand, words):
    """[(ref, named)] for the refs a git command line reaches (REACH_REFS), or [] when it is not a reach; `named` is
    True for a word that names a branch or tag by its place, whatever its spelling (reach_moves). clone: the value
    of --revision, else of -b or --branch (named), else the remote's default branch ("", named). checkout and
    switch: the first positional word (the start point after -b, -B, -c or -C and their branch, X after --detach),
    none when there is none; a switch with none of SWITCH_COMMIT_OPTIONS reads it as a branch (named), since git
    refuses a commit there. reset, in any mode (a soft or mixed reset moves HEAD, and a later checkout or reset of
    the tree puts the commit in it): its first positional word, so a checkout or reset of a commit followed by `--`
    and a path, which restores paths from it, reaches that commit too. fetch: the source side of each refspec after
    the remote, the words after `--` included (OPERANDS_AFTER_DASHDASH), and with no refspec the remote's branch
    tips ("", named). pull: always the remote's branch ("", named). worktree add: the commit-ish after the path,
    the words after `--` included. merge: its first positional word, or with none the upstream branch ("", named).
    rebase: the value of --onto and its first positional word (the upstream), or with neither positional nor --root
    the upstream branch ("", named). A merge or rebase with one of SEQUENCE_OPTIONS reaches nothing. restore: the
    value of -s or --source (none: it reads the index, not a ref). archive: its first positional word (the
    tree-ish, local or --remote)."""
    if subcommand == "pull":
        return [("", True)]
    if subcommand == "worktree":
        if words[:1] != ["add"]:
            return []
        words = words[1:]
    options, positional, after = reach_arguments(words, REACH_VALUE_OPTIONS[subcommand])
    flags = set(option for option, _ in options)
    if subcommand in OPERANDS_AFTER_DASHDASH:
        positional = positional + (after or [])
    if subcommand == "clone":
        revisions = [value for option, value in options if option in CLONE_REVISION_OPTIONS]
        branches = [value for option, value in options if option in ("-b", "--branch")]
        return [(revisions[-1], False)] if revisions else [(branches[-1] if branches else "", True)]
    if subcommand == "fetch":
        sources = [refspec.lstrip("+").partition(":")[0] for refspec in positional[1:]]
        return [(source, False) for source in sources if source] or [("", True)]
    if subcommand == "worktree":
        return [(ref, False) for ref in positional[1:2]]
    if subcommand in ("merge", "rebase") and flags & SEQUENCE_OPTIONS:
        return []
    if subcommand == "merge":
        return [(ref, False) for ref in positional[:1]] or [("", True)]
    if subcommand == "rebase":
        onto = [(value, False) for option, value in options if option in REBASE_ONTO_OPTIONS]
        upstream = [(ref, False) for ref in positional[:1]]
        return onto + (upstream or ([] if "--root" in flags else [("", True)]))
    if subcommand == "restore":
        return [(value, False) for option, value in options if option in RESTORE_SOURCE_OPTIONS]
    if subcommand == "archive":
        return [(ref, False) for ref in positional[:1]]
    named = subcommand == "switch" and not (flags & SWITCH_COMMIT_OPTIONS)
    return [(ref, named) for ref in positional[:1]]


def _reach_word(word):
    """A word of an argument run with opening markup and quotes, and closing punctuation, dropped (_word_end); a
    closing brace that closes one the word opens is part of the ref (@{u}, main@{1}), not markup."""
    word = word.lstrip("\"'*_([{<")
    end = len(_word_end(word))
    opened = word.count("{", 0, end) - word.count("}", 0, end)
    while opened > 0 and end < len(word) and word[end] == "}":
        end, opened = end + 1, opened - 1
    return word[:end]


def _subcommand(line, end):
    """The git subcommand that ends a command line at `end`, read back to the whitespace before it."""
    start = end
    while start and not line[start - 1].isspace():
        start -= 1
    return line[start:end]


def _prose_branch(line, position):
    """Whether one of the (at most) three words after `position` is --branch, -b, main, master, trunk or develop,
    or two of them are `the branch`. The words are walked character by character, never past the third."""
    words = []
    while len(words) < 3:
        while position < len(line) and line[position].isspace():
            position += 1
        start = position
        while position < len(line) and not line[position].isspace():
            position += 1
        if start == position:
            break
        words.append(_reach_word(line[start:position]).lower())
    return any(word in PROSE_BRANCH_WORDS or word.startswith("--branch=") for word in words) or any(
        pair == ["the", "branch"] for pair in (words[0:2], words[1:3]))


def _git_open_at_end(line):
    """Whether a line ends inside a git command line before its subcommand: its last git command word
    (COMMAND_WORD_RE) is followed only by global options (GIT_OPTION_RE) and whitespace, as `Run git` or
    `git -C w` at a line's end."""
    text = line.rstrip() + " "
    last = None
    for word in COMMAND_WORD_RE.finditer(text):
        if word.group(1) is not None:
            last = word
    return last is not None and not text[_option_end(text, last.end(), GIT_OPTION_RE, dict()):].strip()


def p5_lines(text):
    """[(number, line)] for P5: the brief's lines, `\\r` dropped, with a line that ends in an odd run of
    backslashes (a shell continuation, or a Markdown hard break; the last backslash dropped) or inside a git
    command line before its subcommand (_git_open_at_end) joined with the next by a space, so a reach split across
    lines is read whole; `number` is the first joined line's. Each line is tested once, on its own text."""
    lines, joined, parts = text.split("\n"), [], []
    for number, line in enumerate(lines, 1):
        line = line.rstrip("\r")
        if (len(line) - len(line.rstrip("\\"))) % 2:
            parts.append((number, line[:-1]))
            continue
        parts.append((number, line))
        if number < len(lines) and _git_open_at_end(line):
            continue
        joined.append((parts[0][0], " ".join(part for _, part in parts)))
        parts = []
    if parts:
        joined.append((parts[0][0], " ".join(part for _, part in parts)))
    return joined


def web_refs(line):
    """[(start, ref)] for the web addresses of a P5 line that name a ref: a word that opens, after opening markup,
    with http:// or https:// (WEB_URL_RE) and whose path holds a segment of WEB_REF_SEGMENTS (archive, tree, blob,
    raw) followed by a ref (refs/heads/ or refs/tags/ skipped, an ARCHIVE_SUFFIXES suffix dropped) that is not
    fixed (fixed_ref). Each word is split once."""
    found = []
    for word in WORD_RE.finditer(line):
        if not WEB_URL_RE.match(word.group(0)):
            continue
        segments = _word_end(word.group(0).lstrip("\"'`*_([{<")).split("/")
        for index in range(3, len(segments) - 1):
            if segments[index] not in WEB_REF_SEGMENTS:
                continue
            rest = segments[index + 1:]
            if rest[:1] == ["refs"] and rest[1:2] in (["heads"], ["tags"]):
                rest = rest[2:]
            ref = rest[0] if rest else ""
            for suffix in ARCHIVE_SUFFIXES:
                if ref.endswith(suffix):
                    ref = ref[:-len(suffix)]
                    break
            if ref and not fixed_ref(ref):
                found.append((word.start(), ref))
            break
    return found


def submodule_remote(subcommand, words):
    """Whether a git command line is a submodule update --remote, which moves each submodule to its remote's branch
    tip: an ADVISORY reach (REACH_SEVERITY), since it moves submodule content, not the pinned tree."""
    return subcommand == "submodule" and "update" in words and "--remote" in words


def confirm_pins(line):
    """The confirm-clause pins of one P5 line: on a line that holds upper-case HEAD as a word and a confirm word
    (CONFIRM_RE), each word of 7 to 40 or 64 hex digits holding a digit, the commit id of a reach on that line
    included."""
    if not (HEAD_WORD_RE.search(line) and CONFIRM_RE.search(line)):
        return []
    return [word for word in (_reach_word(word) for word in line.split())
            if hex_ref(word) and any(character.isdecimal() for character in word)]


def pin_reaches(text, raw):
    """(pins, reaches) for the whole brief, read over p5_lines. pins are the confirm-clause pins (confirm_pins).
    reaches are [(line, kind, subcommand, refs, cure, excerpt)] in brief order: kind "git" for a git command line
    (option_commands) whose subcommand is in REACH_REFS and whose words, from its argument run (argument_stop) split
    on whitespace (no pattern reads the run), give it refs (reach_refs), `cure` the pin argument when it is the
    command of a cure line (cure_lines, read on `raw`, the text before format characters are removed, on a line not
    joined from others, at the command's git word) and None
    otherwise; kind "submodule" for a submodule update --remote (submodule_remote); kind "prose", subcommand "" and
    refs [(ref, True)] for clone, check out, switch to or fetch that is not a git subcommand, followed within three
    words by a branch word (_prose_branch), for gh pr checkout, and for a web address that names a ref (web_refs). A
    reach that a prohibition governs (prohibition_objects: the code span, command line or prose reach that is its
    object) is not kept; every other reach is."""
    pins, reaches, cures = [], [], cure_lines(text, raw)
    for number, line in p5_lines(text):
        spans = code_spans(line)
        governed = prohibition_objects(line, spans)
        commands = sorted(dict((end, start) for start, end in option_commands(line)).items())
        physical, cure = cures.get(number, (None, None))
        if physical != line:   # a line joined from others is no cure line
            cure = None
        runs = []
        for index, (end, start) in enumerate(commands):
            limit = max(end, commands[index + 1][1]) if index + 1 < len(commands) else len(line)
            runs.append((start, end, argument_stop(line, end, limit)))
        found, subcommand_starts = [], set()
        for start, end, stop in runs:
            subcommand = _subcommand(line, end)
            subcommand_starts.add(end - len(subcommand))
            if _governed(governed, start):
                continue
            words = [word for word in (_reach_word(word) for word in line[end:stop].split()) if word]
            kind, refs = "git", []
            if submodule_remote(subcommand, words):
                kind, refs = "submodule", [("", True)]
            elif subcommand in REACH_REFS:
                refs = reach_refs(subcommand, words)
            if refs:
                excerpt = _excerpt(line[start:min(end, start + EXCERPT_CHARS)] + line[end:stop][:EXCERPT_CHARS])
                found.append((start, kind, subcommand, refs, cure[1] if cure and cure[0] == start else None, excerpt))
        prose = [match.start() for match in PROSE_REACH_RE.finditer(line)
                 if match.start() not in subcommand_starts and _prose_branch(line, match.end())]
        prose = [(start, "") for start in prose] + [(match.start(), "") for match in GH_CHECKOUT_RE.finditer(line)]
        for start, ref in sorted(prose + web_refs(line)):
            if not _governed(governed, start):
                found.append((start, "prose", "", [(ref, True)], None, _excerpt(line[start:start + EXCERPT_CHARS])))
        found.sort(key=lambda reach: reach[0])
        reaches.extend((number,) + reach[1:] for reach in found)
        pins.extend(confirm_pins(line))
    return pins, reaches


def dispatch_commit(repo, ref):
    """The full commit id a dispatch ref names in `repo`, or None when no repository was given or it does not
    resolve there (unknown, refused for its ownership, git not launched or timed out): `repo` need not be the
    server the worker fetches from, so a ref that does not resolve is not checked, not a refusal. The ref is
    resolved with replace objects disabled (_rev_parse), like every pin."""
    if repo is None:
        return None
    try:
        probe = _rev_parse(repo, ref)
    except (OSError, subprocess.SubprocessError):
        return None
    commit = probe.stdout.decode("ascii", "replace").strip()
    return commit if probe.returncode == 0 and len(commit) in (40, 64) and hex_ref(commit) else None


def cure_pins(names):
    """The pins a cure must name: the BRIEF-PIN value (names.brief_pins) when it is CURE_PIN_DIGITS hex digits, one
    value, since rule_p3 refuses BRIEF-PIN lines that disagree (brief_pin_conflict). A REVIEWED HEAD line, a confirm
    clause and a shorter or 64-digit BRIEF-PIN give none."""
    return list(dict.fromkeys(pin for _, pin in names.brief_pins if len(pin) == CURE_PIN_DIGITS))


def cure_matches(word, pins):
    """Whether a cure's pin argument is one of the cure pins, character for character (no prefix, no case fold), bare
    or peeled: followed by PEEL_SUFFIX, ^{commit}, the form a refusal gives, which no branch named with the pin's hex
    can take the place of (a bare pin is still accepted, for the briefs that name it so)."""
    return word.removesuffix(PEEL_SUFFIX) in pins


def cure_advice(pins):
    """What a P5 refusal tells the author to write: the CURE_EXAMPLE line with the first cure pin, or, with none,
    that a BRIEF-PIN line of the full commit id is needed first."""
    if pins:
        return "add this line after the reach, on its own: " + CURE_EXAMPLE.format(pins[0])
    return ("no BRIEF-PIN line holds a full 40-hex commit id, so nothing can cure it: add the line BRIEF-PIN: "
            "<40-hex commit id> and, after the reach, this line on its own: "
            + CURE_EXAMPLE.format("<40-hex commit id>"))


def rule_p5(names, row, repo):
    """P5 moving reach: the brief pins a revision (governing_pins: its pin lines' pins, else its confirm-clause pins
    from pin_reaches) and reaches it through a ref that can move (reach_moves) with no later cure: the command of a
    cure line (cure_lines) whose pin argument is the cure pin (cure_pins: the 40-hex BRIEF-PIN value, cure_matches:
    bare or followed by ^{commit}), later in brief order. HARD for a git command line, ADVISORY for a prose reach, a
    web address or a submodule update --remote (REACH_SEVERITY); the message gives a line the author can copy
    (cure_advice: the pin followed by ^{commit}). A FETCH_HEAD after
    a fetch or pull (FETCH_REACHES) is first given the last one's ref (its first refspec), so a checkout of it moves
    when that fetch did. Nothing else cures: no other command, place or pin. A dispatch ref that resolves in `repo`
    to a commit that is not a pin (pin_matches) is HARD; one that does not resolve is ADVISORY (dispatch_commit); a
    FETCH_HEAD that inherits a dispatch ref is not read again."""
    clause_pins, reaches = pin_reaches(names.text, names.raw)
    pins = governing_pins([pin for _, pin in names.pins], clause_pins)
    if not pins:
        return []
    cures = cure_pins(names)
    judged, fetched = [], None
    for line, kind, subcommand, refs, cure, excerpt in reaches:
        for ref, named in refs:
            inherited = ref == "FETCH_HEAD" and fetched is not None
            judged.append((line, kind) + (fetched if inherited else (ref, named)) + (cure, inherited, excerpt))
        if subcommand in FETCH_REACHES:
            fetched = refs[0]
    findings, cured = [], False
    for line, kind, ref, named, cure, inherited, excerpt in reversed(judged):
        if reach_moves(ref, named):
            if not cured:
                findings.append(("P5", REACH_SEVERITY[kind], line, "the brief pins a revision but reaches it through "
                                 "{}{}, which can move before the worker reaches it; {}, or reach the pin by a "
                                 "dispatch ref".format("FETCH_HEAD, filled from " if inherited else "",
                                                       "the ref " + ref if ref else "a branch", cure_advice(cures)),
                                 excerpt))
        elif ref.startswith(DISPATCH_PREFIX) and not inherited:
            commit = dispatch_commit(repo, ref)
            if commit is None:
                findings.append(("P5", "ADVISORY", line, "dispatch ref {} not checked: it does not resolve in the "
                                 "repository the lint reads; the worker must confirm HEAD is the pin".format(ref),
                                 excerpt))
            elif not pin_matches(commit, pins):
                findings.append(("P5", "HARD", line, "dispatch ref {} resolves to {}, which is not a pinned "
                                 "revision".format(ref, commit), excerpt))
        elif cure is not None:
            cured = cured or cure_matches(cure, cures)
    findings.reverse()
    return findings


def input_readable(path):
    """Whether the lint's real uid may read `path`: os.access R_OK, which opens no descriptor."""
    return os.access(path, os.R_OK)


def input_state(path):
    """(errno, reason) for a declared input on the host the lint runs on, opening nothing: (None, None) when os.stat
    finds a regular file or a directory that input_readable allows; the stat's errno and message when it fails;
    (None, reason) for any other file type (a FIFO, a socket, a device); (EACCES, reason) when input_readable
    refuses."""
    try:
        info = os.stat(path)
    except OSError as exc:
        return exc.errno, exc.strerror or str(exc)
    except ValueError as exc:
        return None, str(exc)
    if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        return None, "it is neither a regular file nor a directory"
    if not input_readable(path):
        return errno.EACCES, "the lint's uid may not read it (os.access R_OK refused)"
    return None, None


def rule_p6(names, row, repo):
    """P6 HARD, for every family: a declared input (a declaring paragraph line of the parsed CommonMark
    document, read by the shared parser)
    that does not exist on the host
    the lint runs on (input_state gives an errno of MISSING_ERRNOS: ENOENT, or ENOTDIR for a path under a file).
    A malformed declaration or a look-alike label (bad_inputs), any other stat error, another
    file type and a path input_readable refuses leave the input unconfirmed: CannotEvaluate, never a pass. Paths in
    prose and in code (a fenced or indented block, a code span) are not judged."""
    if names.bad_inputs:
        line, reason = names.bad_inputs[0]
        raise CannotEvaluate("line {}: {}".format(line, reason))
    findings = []
    for line, path in _first_seen(names.inputs):
        code, reason = input_state(path)
        if code in MISSING_ERRNOS:
            findings.append(("P6", "HARD", line, "declared input does not exist on this host ({}), so the worker "
                             "cannot read it; provide it or correct the INPUT line".format(reason), _excerpt(path)))
        elif reason is not None:
            raise CannotEvaluate("line {}: the declared input {} cannot be confirmed readable: {}".format(
                line, path, reason))
    return findings


# ---------- P7: accepted residuals at the pin ----------
# a declaration is a column-zero line of the raw brief text: ACCEPTED-RESIDUAL: <anchor>
RESIDUAL_LABEL = "ACCEPTED-RESIDUAL"
ANCHOR_SEPARATOR = " :: "
ANCHOR_SHAPE = "gate:<id>, hook:<id>, or <path> :: <symbol> :: <excerpt>"
MANIFEST_RELS = dict(gate=".aiqt/core/gates/manifest.toml", hook=".aiqt/core/hooks/manifest.toml")
# the symbol of an excerpt anchor that names a manifest residue field instead of a Python symbol
RESIDUE_FIELD_RE = re.compile(r"(gate|hook):(\S+)\.residue\Z")
P7_READ_MAX_BYTES = 1 << 20
REGULAR_FILE_MODES = ("100644", "100755")


def read_at_revision(repo, commit, path):
    """The bytes of `path` at `commit` in `repo`, read from the object store (never HEAD, the index or the
    working tree), or None when the commit has no entry at that path. Both reads run under GIT_READ_TIMEOUT
    and _no_replace_env(), hermetic like the P3 reads (_cat_file keeps checking existence only). git ls-tree
    (_ls_tree_entry) names the entry first, through a :(literal) pathspec so no wildcard is applied: only a
    regular-file blob (mode 100644 or 100755) of at most P7_READ_MAX_BYTES is then read, with git cat-file
    blob (_cat_blob); any other
    entry (a symlink, a submodule, a directory), an oversized blob, a repository git refuses for its
    ownership, and a git that fails, cannot be launched or times out are CannotEvaluate, never a pass. Both
    reads disable object substitution (--no-replace-objects and GIT_NO_REPLACE_OBJECTS=1, as the release
    schema and branch-root readers do), so a refs/replace/* entry cannot decide which bytes are read."""
    def refusal(why):
        return CannotEvaluate("cannot read {} at {} in {}: {}".format(path, commit, repo, why))
    try:
        probe = _ls_tree_entry(repo, commit, path)
    except (OSError, subprocess.SubprocessError) as exc:
        raise refusal(exc)
    if _ownership_refused(probe):
        raise refusal(OWNERSHIP_REMEDY)
    if probe.returncode != 0:
        raise refusal(probe.stderr.decode("utf-8", "replace").strip() or "git ls-tree failed")
    listing = probe.stdout.decode("utf-8", "replace")
    if not listing.strip():
        return None
    fields = listing.split("\t", 1)[0].split()
    if len(fields) != 4 or fields[1] != "blob" or fields[0] not in REGULAR_FILE_MODES:
        raise refusal("not a regular file at the pin (mode {})".format(fields[0] if fields else "unknown"))
    if not fields[3].isdigit() or int(fields[3]) > P7_READ_MAX_BYTES:
        raise refusal("larger than {} bytes".format(P7_READ_MAX_BYTES))
    try:
        blob = _cat_blob(repo, commit, path)
    except (OSError, subprocess.SubprocessError) as exc:
        raise refusal(exc)
    if _ownership_refused(blob):
        raise refusal(OWNERSHIP_REMEDY)
    if blob.returncode != 0:
        raise refusal(blob.stderr.decode("utf-8", "replace").strip() or "git cat-file failed")
    if len(blob.stdout) > P7_READ_MAX_BYTES:
        raise refusal("larger than {} bytes".format(P7_READ_MAX_BYTES))
    return blob.stdout


def residual_declarations(raw):
    """[(line, anchor)] for the ACCEPTED-RESIDUAL declarations of the raw brief text, one per residual: a
    column-zero line `ACCEPTED-RESIDUAL: <anchor>`, the anchor the rest of the line with surrounding
    whitespace stripped (an excerpt's interior bytes are kept exactly). A column-zero line that opens with
    the label but not with `ACCEPTED-RESIDUAL:` (another separator, a glued suffix such as
    ACCEPTED-RESIDUALS) is a malformed declaration: CannotEvaluate, never ignored. The label anywhere else
    (indented, mid-line, in code) is prose and declares nothing; rule_p7 prints it as ADVISORY at most."""
    declarations = []
    for number, line in enumerate(raw.split("\n"), 1):
        if not line.startswith(RESIDUAL_LABEL):
            continue
        rest = line[len(RESIDUAL_LABEL):]
        if not rest.startswith(":"):
            raise CannotEvaluate("line {}: a column-zero {} line is not a declaration; write {}: "
                                 "<anchor>".format(number, RESIDUAL_LABEL, RESIDUAL_LABEL))
        declarations.append((number, rest[1:].strip()))
    return declarations


def residual_entries(data, kind, path, commit):
    """The [[gate]] or [[hook]] rows of a manifest's bytes read at a pin, as id -> row: bytes that are not
    UTF-8 TOML (a parser recursion and memory exhaustion included) and two rows with one id are
    CannotEvaluate, never a pass; a row with no string id is skipped (it can anchor nothing)."""
    try:
        doc = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError) as exc:
        raise CannotEvaluate("{} at {}: not valid UTF-8 TOML: {}".format(path, commit, exc))
    rows = doc.get(kind)
    entries = dict()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            continue
        if row["id"] in entries:
            raise CannotEvaluate("{} at {}: two [[{}]] rows hold id {!r}".format(path, commit, kind, row["id"]))
        entries[row["id"]] = row
    return entries


def _definition_nodes(body, name):
    """The def and class statements of a body list named `name`."""
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    return [node for node in body if isinstance(node, kinds) and node.name == name]


def python_source_text(data, path, commit):
    """The text Python reads from a source's bytes, or CannotEvaluate. The bytes are decoded as strict UTF-8
    first (a leading byte order mark dropped), since ast column offsets count UTF-8 bytes of the decoded text
    and would not match bytes in another encoding: bytes that are not UTF-8 are refused naming that cause,
    whatever any cookie declares. The parser ends a line at CRLF, a lone CR or LF, so the first two lines are
    then taken that way and each is read alone by tokenize.detect_encoding: a declared encoding (a coding
    cookie or a byte order mark) whose codec is not UTF-8 is refused. A cookie on the second line is refused
    even after a line of code, where Python ignores it: fail closed. An unknown or malformed cookie is
    CannotEvaluate."""
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CannotEvaluate("{} at {}: not UTF-8 Python source: {}".format(path, commit, exc))
    lines = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n").split(b"\n", 2)[:2]
    for line in lines:
        try:
            declared, _ = tokenize.detect_encoding(iter((line + b"\n",)).__next__)
            name = codecs.lookup(declared).name
        except (SyntaxError, LookupError, UnicodeDecodeError, ValueError) as exc:
            raise CannotEvaluate("{} at {}: cannot read its encoding declaration: {}".format(path, commit, exc))
        if name not in ("utf-8", "utf-8-sig"):
            raise CannotEvaluate("{} at {}: declares the encoding {}; only UTF-8 Python source is read".format(
                path, commit, declared))
    return text


def definition_segment(text, node, path, commit):
    """The UTF-8 bytes of one definition's source, sliced by ast.get_source_segment from the decoded text,
    which splits lines as the parser does (CRLF, a lone CR or LF, never a form feed), so the segment ends
    where the definition ends; a node it cannot place (no position, a line or column outside the text, a
    column inside a character) is CannotEvaluate, never an uncaught error."""
    try:
        segment = ast.get_source_segment(text, node)
    except (IndexError, ValueError, TypeError, AttributeError, UnicodeError, RecursionError, MemoryError) as exc:
        raise CannotEvaluate("{} at {}: cannot locate a definition's source: {!r}".format(path, commit, exc))
    if segment is None:
        raise CannotEvaluate("{} at {}: cannot locate a definition's source (no position)".format(path, commit))
    return segment.encode("utf-8")


def symbol_segments(data, symbol, path, commit):
    """The byte segments of the Python definitions a qualified name reaches in a source read at a pin: the
    source is decoded as Python reads it (python_source_text: UTF-8 only), parsed with ast and never
    imported; each dotted part is matched, by exact name, against the statements directly in the previous
    part's body (the module's at the start), so a name is found only inside its qualifier, never by a
    whole-file search. Every match of the last part is returned (a name defined twice at one level gives
    each segment), each sliced from the decoded text as the parser splits it (definition_segment) and
    encoded as UTF-8, so a segment holds the definition's bytes exactly (decorators sit outside it; a CRLF
    or lone CR line end keeps its carriage return). Source the parser cannot read is CannotEvaluate."""
    text = python_source_text(data, path, commit)
    try:
        tree = ast.parse(text)
    except (SyntaxError, UnicodeDecodeError, ValueError, RecursionError, MemoryError) as exc:
        raise CannotEvaluate("{} at {}: cannot parse as Python: {}".format(path, commit, exc))
    nodes = [tree]
    for part in symbol.split("."):
        nodes = [found for node in nodes for found in _definition_nodes(getattr(node, "body", []), part)]
        if not nodes:
            return []
    return [definition_segment(text, node, path, commit) for node in nodes]


def excerpt_in(excerpt, data):
    """Whether a declared excerpt occurs inside the anchored bytes, byte for byte (the excerpt's utf-8
    bytes; whitespace, case and CR against LF all count), bound here so the self-test can patch it red."""
    return excerpt.encode("utf-8") in data


def judge_residual(repo, commit, line, anchor):
    """The P7 finding for one declaration's anchor at the resolved pin, or None when it holds (rule_p7)."""
    def hard(message):
        return ("P7", "HARD", line, message, _excerpt(anchor or RESIDUAL_LABEL + ":"))
    if ANCHOR_SEPARATOR not in anchor:
        kind, _, ident = anchor.partition(":")
        if kind not in MANIFEST_RELS or not ident:
            return hard("accepted-residual declaration with no anchor: name " + ANCHOR_SHAPE)
        path = MANIFEST_RELS[kind]
        data = read_at_revision(repo, commit, path)
        if data is None:
            return hard("the {} manifest ({}) does not exist at the pinned revision".format(kind, path))
        row = residual_entries(data, kind, path, commit).get(ident)
        if row is None:
            return hard("{}:{} is not in {} at the pinned revision".format(kind, ident, path))
        if not isinstance(row.get("residue"), str):
            return hard("{}:{} has no residue field in {} at the pinned revision".format(kind, ident, path))
        return None
    path, _, rest = anchor.partition(ANCHOR_SEPARATOR)
    symbol, separator, excerpt = rest.partition(ANCHOR_SEPARATOR)
    path, symbol = path.strip(), symbol.strip()
    if not separator or not path or not symbol or not excerpt:
        raise CannotEvaluate("line {}: malformed accepted-residual anchor: write <path> :: <symbol> :: "
                             "<excerpt>, two \" :: \" separators with no part empty".format(line))
    data = read_at_revision(repo, commit, path)
    if data is None:
        return hard("{} does not exist at the pinned revision, so the symbol {} is absent "
                    "there".format(path, symbol))
    field = RESIDUE_FIELD_RE.fullmatch(symbol)
    if field:
        row = residual_entries(data, field.group(1), path, commit).get(field.group(2))
        if row is None:
            return hard("{}:{} is not in {} at the pinned revision".format(
                field.group(1), field.group(2), path))
        if not isinstance(row.get("residue"), str):
            return hard("{} names no residue field in {} at the pinned revision".format(symbol, path))
        # matched against the TOML-decoded value's utf-8 bytes, not the file's source bytes, so the
        # excerpt reads like a reviewer reads the field: escapes applied, quotes removed
        if not excerpt_in(excerpt, row["residue"].encode("utf-8")):
            return hard("the excerpt does not occur byte-exact in the {} field of {} at the pinned "
                        "revision".format(symbol, path))
        return None
    segments = symbol_segments(data, symbol, path, commit)
    if not segments:
        return hard("the symbol {} (a qualified def or class name) is not in {} at the pinned "
                    "revision".format(symbol, path))
    if not any(excerpt_in(excerpt, segment) for segment in segments):
        return hard("the excerpt does not occur byte-exact inside the symbol {} in {} at the pinned "
                    "revision (the whole file is never searched)".format(symbol, path))
    return None


def rule_p7(names, row, repo):
    """P7 HARD, for every family: each accepted-residual declaration (residual_declarations: a column-zero
    ACCEPTED-RESIDUAL: <anchor> line of the raw brief text, one per residual) must anchor its residual at
    the brief's pinned revision: the first BRIEF-PIN line's value, else the first pin line's, resolved as in
    P3. An anchor is gate:<id> or hook:<id>, accepting that control's whole residue field in the gates or
    hooks manifest read at the pin and matched by exact id, or <path> :: <symbol> :: <excerpt>, split at the
    first two " :: " separators, whose excerpt must occur byte-exact inside the named symbol at the pin
    (judge_residual): a Python qualified def or class name located with ast and never imported, or
    gate:<id>.residue / hook:<id>.residue naming a manifest field of the TOML file at <path>, matched
    against the TOML-decoded value. A declaration with no anchor, or an anchor whose id, symbol or excerpt
    is absent at the pin, is HARD; a malformed declaration or anchor, an unresolved or conflicting pin, a
    brief with declarations and no pin or no repository, and pinned content that cannot be read or parsed
    are CannotEvaluate, never a pass. Keyword-free residual prose is at most advisory: a line holding the
    label outside a column-zero declaration prints one ADVISORY line and nothing is read at the pin."""
    declarations = residual_declarations(names.raw)
    advisory = [("P7", "ADVISORY", number, "the ACCEPTED-RESIDUAL label outside a column-zero declaration "
                 "is prose and is not checked at the pin; declare it as ACCEPTED-RESIDUAL: <anchor> at "
                 "column zero", _excerpt(line.strip()))
                for number, line in enumerate(names.raw.split("\n"), 1)
                if RESIDUAL_LABEL in line and not line.startswith(RESIDUAL_LABEL)]
    if not declarations:
        return advisory
    if names.bad_pins:
        raise CannotEvaluate("line {}: a REVIEWED HEAD or BRIEF-PIN line with no pin of 7 to 40 or 64 hex "
                             "digits".format(names.bad_pins[0]))
    conflict = brief_pin_conflict(names) or reviewed_head_conflict(names) or near_pin_conflict(names)
    if conflict is not None:
        raise CannotEvaluate(pin_conflict_message(conflict))
    if not names.pins:
        raise CannotEvaluate("the brief declares an accepted residual but pins no revision; add a BRIEF-PIN "
                             "line for the anchors to be read at")
    if repo is None:
        raise CannotEvaluate("the brief declares an accepted residual but no repository was given to read "
                             "the pin from")
    commit = resolve_revision(repo, (names.brief_pins or names.pins)[0][1])
    # every pin line must resolve to that one commit: two REVIEWED HEAD lines with no BRIEF-PIN line are not
    # compared by the conflict checks above, and an anchor read at one of two revisions proves nothing
    for number, pin in names.pins:
        other = resolve_revision(repo, pin)
        if other != commit:
            raise CannotEvaluate("line {}: the pin {} resolves to {}, not to {}, the revision the anchors are "
                                 "read at; the accepted residuals are read at one revision, so every REVIEWED "
                                 "HEAD and BRIEF-PIN line must name it".format(number, pin, other, commit))
    findings = [judge_residual(repo, commit, line, anchor) for line, anchor in declarations]
    return [finding for finding in findings if finding is not None] + advisory


# ---------- P8: a request that the worker write a harness-owned attestation line ----------

# the WORKER_STATUS header, read in any case on folded text (status_folded): WORKER_STATUS, worker status,
# Worker-Status, WORKER__STATUS, WORKERSTATUS; never glued to a letter or a digit
STATUS_HEADER_RE = re.compile(r"(?<![^\W_])worker[\s_.-]*+status(?![^\W_])", re.I)
# the fields the harness writes on that line
STATUS_FIELDS = (r"(?:account|model|rc|return[\s_-]?+code|returncode|exit[\s_-]?+code|effort|family|exec|advisory|"
                 r"evidence(?:_reasons)?+|refusal_scan|scratch(?:_reason)?+|handback(?:_sha256|_size)?+)")
# a field written as an assignment (rc=0, model = m, model: m); never ==, ::, or glued after a word, dot, slash or
# hyphen (--model=x, src=, a.rc=)
STATUS_ASSIGN_RE = re.compile(r"(?<![\w./-])(" + STATUS_FIELDS + r")\s*+[=:](?![=:])", re.I)
# an assigned field with a value after it (model=m, rc: 0), as a status line holds it; an empty cell (| model: |)
# is a table header, not a value
STATUS_VALUED_RE = re.compile(r"(?<![\w./-])(" + STATUS_FIELDS + r")\s*+[=:](?![=:])[ \t]*+[^\s|]", re.I)
# an identity field named in English, singular or plural (the effort field, the accounts and models fields); never
# a possessive, which talks about the field (the account field's purpose)
STATUS_NAMED_RE = re.compile(r"(?<![\w-])(?:accounts?+|models?+|rcs?+|return[\s_-]?+codes?+|returncodes?+|"
                             r"exit[\s_-]?+codes?+|efforts?+)\s++fields?+(?![\w-]|['’]s(?![\w-]))", re.I)
# the worker's own reply
STATUS_REPLY = r"(?:your\s++(?:reply|answer|response|output|report)|the\s++(?:reply|answer))"
# a position a status line takes (the first line, the top, the reply itself): two or more assigned fields are a
# token only in a sentence that names one, so field work in a file, schema or log (Add account=a and model=m to the
# fixture.) is not read as a status line
STATUS_POSITION_RE = re.compile(r"(?<![\w-])(?:(?:first|opening|top|leading|header)\s++line|top\s++of|beginning"
                                r"|first\s*+[.!]?+\s*+$)|" + STATUS_REPLY + r"(?![\w-])", re.I)
# a place in the worker's reply where a status line goes: a field (named or assigned) is a token only when its
# sentence names one, or when it is one of two or more distinct assigned fields (a status-line shape)
STATUS_PLACE_RE = re.compile(r"(?<![\w-])(?:(?:first|opening|top|leading|header)\s++line|top|start|head|beginning)"
                             r"\s++of\s++" + STATUS_REPLY + r"(?![\w-])"
                             r"|(?<![\w-])your\s++(?:reply|answer|response|output|report)['’]s\s++"
                             r"(?:first\s++line|header)(?![\w-])", re.I)
# a verb that asks the worker to put text in its reply (group 1), or to report content (group 2); a reporting verb asks
# for the line only in a sentence that names a place in the reply (STATUS_PLACE_RE)
STATUS_EMIT_WORDS = (r"write|emit|print|output|add|include|put|insert|prepend|prefix|preface|append|begin|start|open|"
                     r"lead|end|finish|close|sign|fill|format|produce|attach|copy|echo|reply|respond|type|place|paste|"
                     r"repeat|reproduce")
STATUS_REPORT_WORDS = r"report|state|give|return|provide|supply|declare|record"
# (never a call: print( in code is no ask)
STATUS_VERB_RE = re.compile(r"(?<![\w./-])(?:(" + STATUS_EMIT_WORDS + r")|(" + STATUS_REPORT_WORDS + r"))"
                            r"(?![\w(-]|[./]\w)", re.I)
# a causative or a reply-subject ask whose verb is the last word: "Have the reply start", "Let your answer begin",
# "Your reply opens", "Your answer must begin", "The reply must begin"
STATUS_CAUSE_RE = re.compile(r"(?<![\w-])(?:(?:have|let|make)\s++" + STATUS_REPLY
                             + r"|(?:your\s++(?:reply|answer|response|output|report)|the\s++(?:reply|answer))"
                             r"(?:\s++(?:must|should|shall|will|has\s++to|needs\s++to|is\s++to))?+)"
                             r"\s++(?:begins?+|starts?+|opens?+|leads?+|includes?+|contains?+|carry|carries|ends?+|"
                             r"closes?+)(?![\w-])", re.I)
# a clause boundary: the lead of a verb is the text from the last boundary before it
STATUS_BOUNDARY_RE = re.compile(r"[;:,.!?()\[\]–—]|(?<![\w-])(?:and|or|nor|then|but|so)(?![\w-])", re.I)
STATUS_LEAD_MARKUP_RE = re.compile(r"[>*_#`\"'“”‘]|(?<![\w])[-+](?![\w])")
# a lead longer than this is not matched against STATUS_LEAD_RE: it is read as an ask (failing toward a warning,
# never toward silence), so a padded lead ("please please ... write") still warns
STATUS_LEAD_MAX = 160
# a lead that makes the verb an ask the worker is to carry out: nothing, a filler word, an imperative opener, the worker
# with a modal, and an optional prohibition; anything else ("The harness will", "texts that") is a description
STATUS_LEAD_RE = re.compile(
    r"(?:(?:please|kindly|also|then|first|next|now|finally|lastly|instead|always|just|simply|again|only)\s)*+"
    r"(?:(?:be\ssure|make\ssure(?:\sthat)?+(?:\syou)?+|remember|(?:i|we)\s(?:want|need|ask)\syou|"
    r"(?:don(?:['’]|\s)t|do\snot|never)\sforget|(?:your|the)\s(?:job|task)\sis)\s(?:to\s)?+)?+"
    r"(?:it\s(?:is|['’]s)\s(?:required|necessary|essential|important|mandatory)\sthat\s(?:you|the\sworker)\s"
    r"(?:(?:must|should|shall|also|always|first)\s)*+)?+"
    r"(?:(?:you|the\sworker|each\sworker|workers?+)\s(?:must|should|shall|will|can|may|need\sto|have\sto|are\sto|"
    r"are\s(?:required|expected|asked)\sto)\s(?:(?:also|always|then|first|now|still)\s)*+)?+"
    r"(?:(?:never|do\snot|don['’]t|must\snot|not\sto|not)\s)?+(?:(?:also|always|then|first|ever|still)\s)*+")
# the prohibition a lead may carry ("Never write", "Do not *emit*", "You must not include", "not to print")
STATUS_PROHIBITION_RE = re.compile(r"(?<![\w/.=-])(?:" + P5_PROHIBITION_WORDS + r"|not)(?![\w-])", re.I)
# "Don't forget to" is a reminder, not a prohibition: it is removed from a lead before STATUS_PROHIBITION_RE reads it
# (the lead has its markup, an ASCII apostrophe included, turned into spaces: don t forget)
STATUS_REMINDER_RE = re.compile(r"(?<![\w-])(?:don(?:['’]|\s)t|do\s++not|never)\s++forget(?![\w-])", re.I)
# a prohibition carries to the next verb of its sentence when the clause boundary between them is one of these words
# ("Never write the WORKER_STATUS line or print the model field ...")
STATUS_CARRY_WORDS = frozenset(("or", "nor"))
# an object read after the verb: markup and list punctuation, an inversion that turns a prohibition into an ask
# ("Never write anything except", "must not include anything before"), an abbreviation that points at what follows
# (i.e., e.g., viz.), or one ASCII word (a word of another script matches no unit and ends the object)
STATUS_UNIT_RE = re.compile(r"[\s`\"'“”‘’*_()\[\],:]++"
                            r"|((?:anything|nothing)(?:\s++else)?+\s++(?:except|but|besides|before|ahead\s++of|above|"
                            r"other\s++than|apart\s++from))(?![A-Za-z0-9_-])"
                            r"|(?:i\.e|e\.g|viz)\.(?![A-Za-z0-9_-])"
                            r"|[A-Za-z0-9_'’-]++", re.I)
# the words an object may hold between the verb and the line it asks for; a deictic word points at the next sentence
# or at the fence that follows ("this header:", "the header in the block below")
STATUS_FILLER = frozenset(("a", "an", "the", "that", "one", "single", "your", "its", "own", "exact", "literal", "new",
                           "first", "opening", "top", "leading", "final", "last", "separate", "harness", "standard",
                           "usual", "full", "required", "header", "line", "lines", "field", "fields", "status", "text",
                           "block", "reply", "answer", "response", "output", "report", "with", "by", "on", "at", "in",
                           "as", "to", "into", "for", "and", "or", "then", "followed", "plus", "just", "only", "also",
                           "exactly", "verbatim", "account", "accounts", "model", "models", "rc", "return-code",
                           "return-codes", "returncode", "exit-code", "exit_code", "effort", "efforts",
                           # adjectives, particles, counts and a comparison an ask puts before the line (a valid
                           # WORKER_STATUS line, write out, echo back, two lines:, like this:)
                           "valid", "correct", "complete", "proper", "accurate", "well-formed", "properly",
                           "correctly", "whole", "entire", "actual", "normal", "out", "back", "two", "three", "both",
                           "like"))
STATUS_DEICTIC = frozenset(("this", "these", "following", "below", "follows", "i.e.", "e.g.", "viz.", "namely"))
# a deictic word points at a status line only when the word beside it (the next one after this, these and following;
# the one before below and follows) is one of these, or is no word (this:, as follows:); "the report below" and "this
# table" point at something else
STATUS_DEICTIC_NOUNS = frozenset(("header", "headers", "line", "lines", "status", "text", "block", "template", "format",
                                  "string", "first", "exactly", "verbatim", "as", "like", "one"))
# a WORKER_STATUS token names the line only when the word after it is no word (WORKER_STATUS: PASS, the end of the
# sentence) or one of these; any other word makes it a modifier of something else (the WORKER_STATUS parser, check
# or handling), and line, lines, header or headers followed by from read a line out of data (the WORKER_STATUS line
# from each log)
STATUS_HEADER_FOLLOW = frozenset(("line", "lines", "header", "headers", "first", "last", "at", "on", "in", "as", "to",
                                  "and", "or", "then", "with", "before", "above", "exactly", "verbatim", "here",
                                  "again", "pass", "fail", "followed", "plus", "itself", "alone", "only", "now"))
STATUS_HEADER_NOUNS = frozenset(("line", "lines", "header", "headers"))
# the word beside a token or a deictic word: spaces and markup skipped, then one ASCII word (bounded before)
STATUS_SKIP_RE = re.compile(r"[ \t`\"'“”‘’*_]*+")
STATUS_WORD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_'’-]*+")
STATUS_WORD_BEFORE_RE = re.compile(r"[A-Za-z0-9_'’-]{1,40}$")
STATUS_OBJECT_UNITS = 32
# a fence whose info string is one of these holds prose a worker reads as instructions; any other fence is code
STATUS_PROSE_FENCES = frozenset(("", "text", "txt", "plain", "plaintext", "plain-text", "plain_text", "none",
                                 "nohighlight", "md", "markdown", "prompt", "prose", "instructions"))
# a heading or sentence that introduces a template of the worker's reply: one just before a fence that holds a status
# line warns with no verb at all ("## Output template")
STATUS_TEMPLATE_RE = re.compile(r"(?<![\w-])(?:(?:output|reply|answer|response|report)\s++(?:template|format|skeleton|"
                                r"layout)|template\s++for\s++" + STATUS_REPLY + r")(?![\w-])", re.I)
# the bounded look-alike table (after NFKC): Cyrillic, Greek, Armenian and Latin letters that render as a letter of
# WORKER_STATUS; not a full confusables map
STATUS_CONFUSABLES = {"А": "A", "а": "a", "Α": "A", "Е": "E", "е": "e", "Ε": "E",
                      "К": "K", "к": "k", "Κ": "K", "κ": "k", "О": "O", "о": "o",
                      "Ο": "O", "ο": "o", "Ѕ": "S", "ѕ": "s", "Т": "T", "Τ": "T",
                      "Ԝ": "W", "ԝ": "w", "Ս": "U", "ս": "u", "ʀ": "R", "ᴋ": "K"}
STATUS_MESSAGE = ("possible request that the worker write a harness-owned attestation line (a WORKER_STATUS header, "
                  "or an account, model, return-code or effort field of a status line in its reply) through {!r}: "
                  "the harness that runs the work writes it; ask only for the verdict and completion lines, or state "
                  "the line as a prohibition (Never write a WORKER_STATUS line.)")


def status_folded(text):
    """`text` folded as a look-alike pin line is (NEAR_PIN_FORM, and a dash of a category in NEAR_PIN_DASHES read as -),
    then through STATUS_CONFUSABLES, so a fullwidth, dash-spelt or listed look-alike WORKER_STATUS is read as the
    token; ASCII text is returned as it is. Each character folds on its own, so offsets hold for NFKC-stable text."""
    if text.isascii():
        return text
    return "".join("-" if unicodedata.category(character) in NEAR_PIN_DASHES
                   else STATUS_CONFUSABLES.get(character, character)
                   for character in unicodedata.normalize(NEAR_PIN_FORM, text))


def status_tokens(text):
    """[(start, end)] of the harness-owned tokens of one folded sentence or line: every WORKER_STATUS header, and
    the fields (assigned or named) when the sentence names a place in the worker's reply (STATUS_PLACE_RE); the
    assigned fields also when two or more distinct ones are assigned (a status-line shape) in a sentence that names a
    position a status line takes (STATUS_POSITION_RE). A WORKER_STATUS header that is a modifier of another word
    (status_header_names_line) is no token."""
    tokens = [found.span() for found in STATUS_HEADER_RE.finditer(text) if status_header_names_line(text, found.end())]
    assigned = list(STATUS_ASSIGN_RE.finditer(text))
    placed = STATUS_PLACE_RE.search(text) is not None
    if placed or (len(set(re.sub(r"[\s_-]", "", found.group(1).lower()) for found in assigned)) > 1
                  and STATUS_POSITION_RE.search(text) is not None):
        tokens += [found.span() for found in assigned]
    if placed:
        tokens += [found.span() for found in STATUS_NAMED_RE.finditer(text)]
    return sorted(tokens)


def _status_word_after(text, position):
    """(word, end) of the ASCII word after `position` past spaces, backticks, quotes and emphasis marks, or ("", p)
    where something else (punctuation, the end) comes first."""
    skipped = STATUS_SKIP_RE.match(text, position).end()
    found = STATUS_WORD_RE.match(text, skipped)
    return (found.group(0).lower(), found.end()) if found else ("", skipped)


def status_header_names_line(text, end):
    """Whether the WORKER_STATUS header ending at `end` names the status line: the word after it is no word or a
    STATUS_HEADER_FOLLOW word, and a STATUS_HEADER_NOUNS word there is not followed by from (a line read out of data).
    "The WORKER_STATUS parser" and "the WORKER_STATUS line from each log" do not name it."""
    word, after = _status_word_after(text, end)
    if not word:
        return True
    if word in STATUS_HEADER_NOUNS:
        return _status_word_after(text, after)[0] != "from"
    return word in STATUS_HEADER_FOLLOW


def status_shaped(text):
    """Whether one sentence or fence line holds a status line on its own: a WORKER_STATUS header, or two or more
    distinct fields assigned with a value (STATUS_VALUED_RE; an empty table cell is no value). A deictic ask ("Start
    your answer with this header:") points at such text."""
    text = status_folded(text)
    return bool(STATUS_HEADER_RE.search(text)) or len(set(
        re.sub(r"[\s_-]", "", found.group(1).lower()) for found in STATUS_VALUED_RE.finditer(text))) > 1


def _status_word_before(text, position):
    """The ASCII word that ends just before `position`, past spaces, backticks, quotes and emphasis marks, or "".
    The marks are walked back from `position`, never by copying the text before it (a copy per call is quadratic)."""
    start = position
    while start and text[start - 1] in " \t`\"'“”‘’*_":
        start -= 1
    found = STATUS_WORD_BEFORE_RE.search(text[max(0, start - 40):start])
    return found.group(0).lower() if found else ""


def status_object(text, position, tokens, token_starts):
    """(linked, deictic, inverted) of the object read from `position`, at most STATUS_OBJECT_UNITS units: linked when
    a token starts or lies where the object reaches, through markup and STATUS_FILLER words only, and also when the
    object is still all filler at the cap with a token after it (the cap fails toward a warning); deictic when the
    object holds a STATUS_DEICTIC word beside a STATUS_DEICTIC_NOUNS word or no word (this header:, the block below,
    like this:, i.e.) or runs to a sentence that ends with a colon; inverted when it holds an inversion (anything
    except, anything before)."""
    deictic = inverted = False
    for _ in range(STATUS_OBJECT_UNITS):
        if _span_at(tokens, token_starts, position) is not None:
            return True, deictic, inverted
        unit = STATUS_UNIT_RE.match(text, position)
        if unit is None:
            break
        word = unit.group(0).lower()
        if unit.group(1):
            inverted = True
        elif not word[0].isspace() and word[0] not in "`\"'“”‘’*_()[],:":
            if word in STATUS_DEICTIC:
                if word in ("this", "these", "following"):
                    beside = _status_word_after(text, unit.end())[0]
                elif word in ("below", "follows"):
                    beside = _status_word_before(text, unit.start())
                else:
                    beside = ""
                deictic = deictic or not beside or beside in STATUS_DEICTIC_NOUNS
            elif word not in STATUS_FILLER:
                break
        position = unit.end()
    else:
        # token_starts is sorted, so its last start answers whether any token follows (one step per verb)
        return bool(token_starts) and token_starts[-1] >= position, deictic, inverted
    return False, deictic or (position >= len(text.rstrip()) and text.rstrip().endswith(":")), inverted


def status_blanked(text):
    """`text` with each STATUS_LEAD_MARKUP_RE character and each reminder (STATUS_REMINDER_RE) turned into spaces of
    the same length, so offsets hold: an over-long lead reads its prohibition here, in a bounded window."""
    return STATUS_REMINDER_RE.sub(lambda found: " " * len(found.group(0)), STATUS_LEAD_MARKUP_RE.sub(" ", text))


def status_asks(text):
    """([(verb, deictic)]) of the asks in one sentence or fence line that the worker write a harness-owned
    attestation line. A verb (STATUS_VERB_RE, outside a code span and outside a token) or a causative or reply-subject
    phrase (STATUS_CAUSE_RE) asks when its lead (the text from the last clause boundary, STATUS_BOUNDARY_RE) is an
    imperative lead (STATUS_LEAD_RE), or is longer than STATUS_LEAD_MAX (the cap fails toward a warning); a
    description ("The harness will print") is not. The ask is for the line when its object reaches a token
    (status_tokens) through filler words only (status_object), or is deictic. A prohibition in the lead
    (STATUS_PROHIBITION_RE, a reminder such as "Don't forget to" removed first; in an over-long lead, one that starts
    in its last STATUS_LEAD_MAX characters), or one carried to a verb after "or" or "nor", exempts the verb unless the
    object inverts it. A reporting verb asks only in a sentence that names a place in the reply. Read on the folded
    text (status_folded). The cap is checked before a lead is built, so each verb reads a bounded lead."""
    text = status_folded(text)
    tokens = status_tokens(text)
    token_starts = [start for start, _ in tokens]
    spans = code_spans(text)
    span_starts = [start for start, _ in spans]
    boundaries = [(found.end(), found.group(0).lower()) for found in STATUS_BOUNDARY_RE.finditer(text)
                  if _span_at(spans, span_starts, found.start()) is None]
    boundary_ends = [end for end, _ in boundaries]
    placed = STATUS_PLACE_RE.search(text) is not None
    candidates = [(found.start(), found.end(), found.group(0), found.group(2) is not None)
                  for found in STATUS_VERB_RE.finditer(text)]
    candidates += [(found.start(), found.end(), found.group(0), False) for found in STATUS_CAUSE_RE.finditer(text)]
    asks, prohibited_before, blanked = [], False, None
    for start, end, verb, reporting in sorted(candidates):
        if (_span_at(spans, span_starts, start) is not None or _span_at(tokens, token_starts, start) is not None
                or (reporting and not placed)):
            continue
        index = bisect.bisect_right(boundary_ends, start) - 1
        boundary, word = boundaries[index] if index >= 0 else (0, "")
        # the cap is checked before the lead is built, so a verb reads at most STATUS_LEAD_MAX characters before it
        # and the work per sentence stays linear however many verbs share one clause
        if start - boundary <= STATUS_LEAD_MAX:
            lead = " ".join(STATUS_LEAD_MARKUP_RE.sub(" ", text[boundary:start]).lower().split())
            if not STATUS_LEAD_RE.fullmatch(lead + " " if lead else ""):
                continue
            lead_prohibited = bool(STATUS_PROHIBITION_RE.search(STATUS_REMINDER_RE.sub(" ", lead)))
        else:
            # an over-long lead is read as an ask, not skipped (the cap fails toward a warning), and its prohibition
            # is read from its last STATUS_LEAD_MAX characters only, on the sentence with its markup and reminders
            # blanked once (status_blanked)
            if blanked is None:
                blanked = status_blanked(text)
            lead_prohibited = STATUS_PROHIBITION_RE.search(blanked, start - STATUS_LEAD_MAX, start) is not None
        prohibited = lead_prohibited or (word in STATUS_CARRY_WORDS and prohibited_before)
        prohibited_before = prohibited
        linked, deictic, inverted = status_object(text, end, tokens, token_starts)
        if prohibited and not inverted:
            continue
        if linked or deictic:
            asks.append((verb, not linked))
    return asks


def status_template(text):
    """The reply template phrase (STATUS_TEMPLATE_RE) of one folded sentence, or "" when it has none or a prohibition
    (STATUS_PROHIBITION_RE, markup and a reminder such as "Don't forget to" removed first) stands before the phrase in
    its clause (from the last STATUS_BOUNDARY_RE boundary): "Do not use this output template" introduces no template
    of the reply, and "Use this output template" does."""
    found = STATUS_TEMPLATE_RE.search(text)
    if found is None:
        return ""
    boundary = max((stop.end() for stop in STATUS_BOUNDARY_RE.finditer(text, 0, found.start())), default=0)
    lead = STATUS_REMINDER_RE.sub(" ", STATUS_LEAD_MARKUP_RE.sub(" ", text[boundary:found.start()]))
    return "" if STATUS_PROHIBITION_RE.search(lead) else found.group(0)


def status_introduction(blocks, index):
    """The sentences of the prose block just before the fence at blocks[index], the fence's introduction, or []."""
    previous = blocks[index - 1] if index and blocks[index - 1].kind == "prose" else None
    return [raw for _, raw in sentences(previous.text().replace("\n", " "))] if previous is not None else []


def rule_p8(names, row, repo):
    """P8 ADVISORY (a warning that never refuses), for every family: the brief seems to ask the worker itself to write
    a harness-owned attestation line (a WORKER_STATUS header, or an account, model, return-code or effort field of a
    status line in its reply), which only the harness that runs the work writes. Read over the whole brief before
    scope: a prose sentence whose ask reaches a token (status_asks); a line of a prose fence (STATUS_PROSE_FENCES)
    that does, never a line of a code fence; a deictic ask ("Start your answer with this header:") or a reply
    template heading or sentence (STATUS_TEMPLATE_RE, "## Output template") in the prose block just before a fence
    that holds a status line (status_shaped); and a deictic ask whose next prose sentence holds one. A prohibition, a
    description of what the harness prints, an ordinary field (the model field of an API response), the token as a
    modifier (the WORKER_STATUS parser), analysis of a quoted status line and the verdict and completion lines a
    brief names (VERDICT, QA-COMPLETE, Verdict: PATCH DELIVERED) pass. Advisory because a word-level reading cannot
    separate such a request from ordinary work on that line; the enforcing layer is the dispatcher's check of each
    delivery."""
    folded = status_folded(names.text)
    if not (STATUS_HEADER_RE.search(folded) or STATUS_ASSIGN_RE.search(folded) or STATUS_NAMED_RE.search(folded)):
        return []
    blocks, findings, pending = parse_blocks(names.text), [], None
    for index, block in enumerate(blocks):
        if block.kind == "fence":
            pending = None
            if block.tag in STATUS_PROSE_FENCES:
                for number, line in block.lines:
                    asks = [verb for verb, deictic in status_asks(line) if not deictic]
                    if asks:
                        findings.append(("P8", "ADVISORY", number, STATUS_MESSAGE.format(asks[0]),
                                         _excerpt(line.strip())))
            if any(status_shaped(line) for _, line in block.lines):
                for intro in status_introduction(blocks, index):
                    asks = [verb for verb, deictic in status_asks(intro) if deictic]
                    template = status_template(status_folded(intro))
                    if not asks and template:
                        asks = [template]
                    if asks:
                        findings.append(("P8", "ADVISORY", block.start, STATUS_MESSAGE.format(asks[0])
                                         + ", introducing a fence that holds one", _excerpt(intro)))
                        break
            continue
        line_starts, offset = [], 0
        for _, line in block.lines:
            line_starts.append(offset)
            offset += len(line) + 1
        for start, raw in sentences(block.text().replace("\n", " ")):
            number = block.lines[bisect.bisect_right(line_starts, start) - 1][0]
            if pending is not None and status_shaped(raw):
                findings.append(("P8", "ADVISORY", pending[0], STATUS_MESSAGE.format(pending[1]) + ", pointing at "
                                 "the next sentence, which holds one", _excerpt(pending[2])))
            asks = status_asks(raw)
            linked = [verb for verb, deictic in asks if not deictic]
            if linked:
                findings.append(("P8", "ADVISORY", number, STATUS_MESSAGE.format(linked[0]), _excerpt(raw)))
            pending = (number, asks[0][0], raw) if asks and not linked else None
    return findings


# ---------- P10: a brief that forbids reading a path it declares as an input or names as a gate's input ----------
# (P9 is reserved for another change; the id is not reused here)

P10_MESSAGE = ("possible conflicting instructions: line {} forbids {}, which covers {}, {} on line {}; the worker must "
               "break one instruction to obey the other, so drop or narrow the prohibition, or drop the input")


def forbids_path(forbidden, path):
    """Whether a forbidden absolute path covers `path`: the same path or a directory that holds it, read lexically
    as P2 reads a workdir (under_workdir: `//`, `.` and `..` folded, no link followed; /w/repo covers /w/repo/x,
    /w/repository is not covered by /w/repo). A forbidden file inside a declared directory does not cover it."""
    return under_workdir(path, [forbidden])


def rule_p10(names, row, repo):
    """P10 ADVISORY (a warning that never refuses), for every family: a path the brief forbids reading (the own
    object of a prohibition with a read verb, outside a quoted span and a fence: prohibited_reads, names.forbidden)
    covers (forbids_path) a path the brief declares on an INPUT: line (read by the shared parser, names.inputs) or
    names after a tool on a line before any prohibition there (names.gate_inputs: a gate or check the brief orders,
    with its input). One finding per pair of lines, on the prohibition's line; the message names both lines and
    both paths. Advisory because the prohibition is read lexically from free prose."""
    lines = names.text.split("\n")
    declared = [(line, path, "the input declared") for line, path in _first_seen(names.inputs)] + [
        (line, path, "the path a named gate or check reads") for line, path in _first_seen(names.gate_inputs)]
    findings, seen = [], set()
    for forbidden_line, forbidden in names.forbidden:
        for line, path, what in declared:
            if (forbidden_line, line, what) in seen or not forbids_path(forbidden, path):
                continue
            seen.add((forbidden_line, line, what))
            findings.append(("P10", "ADVISORY", forbidden_line, P10_MESSAGE.format(
                forbidden_line, forbidden, path, what, line), _excerpt(lines[forbidden_line - 1].strip())))
    return findings


# ---------- W1: a git command line that writes, for a family whose row says it cannot ----------

# the subcommands the git-write row governs, matched where GIT_SUBCOMMAND_RE matches a git subcommand
GIT_WRITE_SUBCOMMAND_RE = re.compile(r"\s+(?:commit|push)(?![\w-])")


def denies_git_write(row):
    """Whether a family's row says it cannot commit or push: git-write = "no". "undeclared" and "yes" never fire."""
    return row["git-write"] == "no"


def git_write_commands(text):
    """[(start, end)] of the git command lines in `text` whose subcommand is commit or push, read with the grammar the
    S rules read: the git command word (COMMAND_WORD_RE, optionally behind a directory path), its global options
    (GIT_OPTION_RE, walked by _option_end), then the subcommand. A word outside subcommand position (the ^{commit} of
    a checkout pin, the commit under review, a push named after git and an option) is none."""
    found, memo = [], dict()
    for word in COMMAND_WORD_RE.finditer(text):
        if word.group(1) is None:
            continue
        target = GIT_WRITE_SUBCOMMAND_RE.match(text, _option_end(text, word.end(), GIT_OPTION_RE, memo))
        if target:
            found.append((word.start(), target.end()))
    return found


def w1_exempt(demotion):
    """Whether a closed shape exempts a git write command line: the PROHIBITED shape alone, never a past report."""
    return demotion == "prohibited"


def _w1_sentences(blocks):
    """[(block, group, offset, sentence)] of the blocks, prose and fence alike, read as the S rules read sentences."""
    out = []
    for block, group in zip(blocks, void_groups(blocks)):
        for start, raw in sentences(_masked_text(block).replace("\n", " ")):
            out.append((block, group, start, raw))
    return out


def _w1_voided(read):
    """The void groups in which a sentence asks for something (sentence_asks, as the S rules read it): a prose
    sentence that asks, outside a heading, or a fence whose contents ask. The fence is read with its command lines
    (fence_asks with a structural rule), as a prose sentence is, so a closed prohibition in it asks nothing and voids
    no exemption, its own included; another sentence of the fence that asks voids the group as for the S rules."""
    voided, fences = set(), set()
    for block, group, _, raw in read:
        if block.kind == "fence":
            if id(block) not in fences:
                fences.add(id(block))
                if fence_asks(block, command_rule(block)):
                    voided.add(group)
        elif asks_in(block) and lint_sentence(raw, block.start, r1_applies(block), command_rule(block))[1]:
            voided.add(group)
    return voided


def rule_w1(text, row, family, families, scoped=True):
    """W1 HARD, for every family: the family's row says git-write = "no" (denies_git_write) and the text the family
    is addressed by (scoped as the S rules scope it) holds a git command line whose subcommand is commit or push
    (git_write_commands), in a prose line, a code span or a fence, each block read sentence by sentence as the S rules
    read command lines. The one exemption is the closed PROHIBITED shape (Demotions; w1_exempt), voided as for the S
    rules when another sentence of its void group asks for anything; free English never decides it. Each finding
    names the physical line that holds the command word."""
    if not denies_git_write(row):
        return []
    blocks = parse_blocks(text)
    if scoped:
        blocks = apply_scope(blocks, family, families)
    read, hits = _w1_sentences(blocks), []
    for block, group, start, raw in read:
        commands = git_write_commands(raw)
        if not commands:
            continue
        line_starts, offset = [], 0
        for _, line in block.lines:
            line_starts.append(offset)
            offset += len(line) + 1
        demotion = Demotions(Sentence(raw))
        for begin, end in commands:
            number, line = block.lines[bisect.bisect_right(line_starts, start + begin) - 1]
            hits.append((group, w1_exempt(demotion(begin, end)), number, _excerpt(raw[begin:end]), _excerpt(line)))
    voided = _w1_voided(read) if any(exempt for _, exempt, _, _, _ in hits) else set()
    findings = []
    for group, exempt, number, command, line in hits:
        if exempt and group not in voided:
            findings.append(("W1", "INFO", number, "git command line {!r}, prohibited: not a request".format(command),
                             line))
        else:
            findings.append(("W1", "HARD", number, "git command line {!r} for a family whose row says git-write = "
                             "\"no\"{}".format(command, ", prohibited but voided: another sentence of the item or "
                                               "section asks for something" if exempt else ""), line))
    return findings


def preflight(text, row, repo, raw):
    """The preflight findings (P1 to P8, and P10) for a brief's text and its family's row; they apply to every
    family. `raw` is the text before decode_brief removed format characters, which the P5 cure and the P7
    declarations read."""
    names = PreflightText(text, raw)
    return rule_p1(names, row, repo) + rule_p2(names, row, repo) + rule_p3(names, row, repo) + rule_p4(
        names, row, repo) + rule_p5(names, row, repo) + rule_p6(names, row, repo) + rule_p7(
        names, row, repo) + rule_p8(names, row, repo) + rule_p10(names, row, repo)


# T1: a task line that asks to remove a test or check. The label that makes a line a task line, and the two
# column-zero labels whose lines together cure it (each with text after the colon).
TASK_LABEL = "TASK:"
T1_CURE_LABELS = ("COVERAGE-ACCOUNTING:", "AUTHORIZATION:")
# the removal verbs, in their plain and -ing forms only (removed, removal and deletion are not read)
T1_VERBS = frozenset(("remove", "removing", "delete", "deleting", "drop", "dropping"))
T1_GERUNDS = frozenset(("removing", "deleting", "dropping"))
# the words that may stand between the verb and its object (at most T1_FILLER_MAX of them)
T1_FILLERS = frozenset(("a", "an", "the", "one", "this", "that", "these", "those", "each", "any", "every", "some",
                        "its", "their", "existing", "failing", "flaky", "redundant", "old", "stale", "obsolete",
                        "duplicate", "registered", "unit", "regression", "all", "both", "two", "three", "several",
                        "other", "remaining", "unused", "broken", "outdated", "skipped", "disabled", "slow"))
T1_FILLER_MAX = 3
# whether one word that is not a filler may stand right before the object, as its modifier ("remove the duplicated
# check", "remove the PR's tests"); it counts toward T1_FILLER_MAX and is never a T1_FILLER_STOPS word
T1_MODIFIER_SLOT = True
# the words that never fill the modifier slot: prepositions, conjunctions, question and relative words, pronouns,
# linking verbs, modals and negations ("delete what tests do not need" is no removal of tests)
T1_FILLER_STOPS = frozenset((
    "and", "or", "but", "nor", "so", "then", "if", "when", "while", "because", "unless", "until", "since", "once",
    "whether", "that", "which", "who", "whom", "whose", "where", "how", "why", "what", "whatever", "whichever",
    "to", "from", "in", "into", "on", "onto", "of", "for", "with", "without", "at", "by", "about", "under", "over",
    "after", "before", "than", "as", "via", "per", "inside", "within", "across", "through", "between", "it", "them",
    "him", "me", "us", "you", "we", "they", "i", "nothing", "everything", "something", "anything", "none", "is",
    "are", "was", "were", "be", "been", "being", "has", "have", "had", "does", "did", "do", "can", "could", "will",
    "would", "should", "must", "may", "might", "not", "never", "no", "only", "just", "also"))
# the objects that make the request a removal of a test, case, check, gate, hook or row
T1_OBJECTS = frozenset(("test", "tests", "self-test", "self-tests", "selftest", "selftests", "assertion",
                        "assertions", "assert", "asserts", "check", "checks", "case", "cases", "test-case",
                        "test-cases", "testcase", "testcases", "gate", "gates", "hook", "hooks", "row", "rows"))
# the objects named in the singular, which the finding gives an article ("asks to remove a test")
T1_SINGULAR = frozenset(("test", "self-test", "selftest", "assertion", "assert", "check", "case", "test-case",
                         "testcase", "gate", "hook", "row"))
# the nouns that, right after an object word, make that word a modifier of another noun (the check mark, the
# test data file, the test fixture directory), so the request is not a removal of a test or check
T1_NOT_OBJECT_AFTER = frozenset(("mark", "marks", "box", "boxes", "fixture", "fixtures", "data", "file", "files",
                                 "directory", "directories", "dir", "folder", "folders", "helper", "helpers", "log",
                                 "logs", "output", "outputs", "artifact", "artifacts", "report", "reports",
                                 "script", "scripts", "tool", "tools", "image", "images", "account", "accounts",
                                 "environment", "server", "database", "manifest", "manifests"))
# a word that makes a gerund the subject of a description, not a request: right after the object, or right after
# a clause boundary later in the same sentence when the object closes a clause
T1_DESCRIBED = frozenset(("is", "are", "was", "were", "counts"))
# the words that grant a permission or name an option: before the verb ("you are free to remove the test", "it is
# fine to delete the check") they make the clause an offer, and after a description's linking word ("removing the
# test is fine", "dropping checks is allowed", "removing the test is an option") they make it one too
T1_PERMISSIONS = frozenset(("free", "fine", "ok", "okay", "allowed", "acceptable", "permitted", "welcome",
                            "alright", "optional", "option", "options"))
# the words a permission is framed with ("it is", "you are", "perfectly"); before the verb they are read only when a
# T1_PERMISSIONS word is among them, and after a linking word they (and an article) may come before the permission
T1_PERMISSION_FRAME = frozenset(("it", "it's", "is", "are", "you're", "we're", "be", "totally", "perfectly",
                                 "entirely", "quite", "absolutely", "also", "still", "always", "a", "an", "one"))
# the coordinators that join a removal to an earlier imperative clause ("fix the parser and remove the test",
# "keep or remove the rows")
T1_COORDINATORS = frozenset(("and", "or", "then", "but"))
# the words that, anywhere in the earlier conjunct, make it no imperative the removal is coordinated with: a
# subordinate or relative clause or an infinitive ("review the change that proposes to fix the parser and remove the
# test"); and the words that do so as its first word, those and a subject ("the gate refuses it and drop the check")
T1_SUBORDINATE = frozenset(("that", "which", "who", "whom", "whose", "whether", "if", "how", "why", "when", "where",
                            "what", "while", "whereas", "because", "unless", "until", "since", "to", "once", "as"))
T1_NOT_IMPERATIVE_HEAD = T1_SUBORDINATE | frozenset(("the", "a", "an", "this", "these", "those", "it", "its", "they",
                                                     "he", "she", "i", "there", "each", "every", "some", "any", "all",
                                                     "both", "no", "my", "our", "your", "their"))
# the words that, in the clause before the verb (at most T1_PROHIBITION_REACH words), make it a prohibition
T1_PROHIBITIONS = frozenset(("never", "not", "no", "don't", "mustn't", "shouldn't", "cannot", "can't", "won't"))
T1_PROHIBITION_REACH = 4
# the only words that may stand before the verb in its clause for the clause to be an INSTRUCTION (the verb heads
# it, after connectives, modals and courtesy words); a prohibition word is one of them, so t1_prohibited decides
T1_LEADS = frozenset(("please", "and", "or", "then", "but", "also", "optionally", "just", "now", "first", "next",
                      "finally", "so", "either", "instead", "simply", "you", "we", "may", "can", "could", "should",
                      "must", "might", "need", "needs", "to", "do", "feel", "free")) | T1_PROHIBITIONS
# the deepest indentation (in spaces, no tab) at which T1 reads a fence opening line: four spaces open an indented
# code block, not a fence
T1_FENCE_INDENT = 3
# the plain form a gerund verb is named in by a finding
T1_PLAIN = {"removing": "remove", "deleting": "delete", "dropping": "drop"}
# the quotation marks whose span, when it holds whitespace, reads as one opaque word (opening: closing)
T1_QUOTES = {"\"": "\"", "“": "”", "`": "`"}
T1_QUOTATION = "[quotation]"
# the two kinds of boundary t1_words records after a word: one that ends the sentence, one that ends a clause
T1_SENTENCE, T1_CLAUSE = ".", ","


def t1_lines(text):
    """[(line number, line)] for the lines of the brief outside fenced code blocks, the fence lines left out too: a
    task line or a cure line inside a fence is an example or a quotation, not the brief's own ask or cure. The
    fence is read as parse_blocks reads it (FENCE_OPEN_RE, closed by _fence_closes), except that an opening line
    indented by more than T1_FENCE_INDENT spaces, or by a tab, is an indented code block line, not a fence. A fence
    that never closes and holds a column-zero TASK: line is CannotEvaluate (t1_unclosed): its task lines would
    otherwise be hidden to the end of the brief."""
    found, opening, hidden, opened_at = [], None, [], None
    for number, line in enumerate(text.split("\n"), 1):
        if opening is not None:
            if _fence_closes(line, opening):
                opening = None
            else:
                hidden.append(line)
            continue
        opened = FENCE_OPEN_RE.match(line)
        if opened and len(opened.group(1)) <= T1_FENCE_INDENT and "\t" not in opened.group(1) and not (
                opened.group(2)[0] == "`" and "`" in opened.group(3)):
            opening, hidden, opened_at = opened.group(2), [], number
            continue
        found.append((number, line))
    if opening is not None and t1_unclosed(hidden):
        raise T1UnclosedFence(found, opened_at, opening)
    return found


class T1UnclosedFence(Exception):
    """Raised by t1_lines for a fence that never closes and holds a column-zero TASK: line: it carries the lines
    read before the fence, the fence's opening line number and its marker, so rule_t1 can warn on it (T1 is
    advisory, so this never changes the exit code)."""

    def __init__(self, found, number, opening):
        super().__init__(number)
        self.found, self.number, self.opening = found, number, opening


def t1_unclosed(hidden):
    """Whether the lines of a fence that never closes hold a column-zero TASK: line."""
    return any(line.startswith(TASK_LABEL) for line in hidden)


def t1_unquoted(line):
    """The line with each quotation that holds whitespace (between straight double quotes, curly double quotes or
    backticks) replaced by the one opaque word T1_QUOTATION, so a removal the line quotes or cites ("remove the
    test" is what the draft said) is not read as asked; a quoted single word (`checks`) stays as written. Each
    search either consumes its span or finds no closing mark, after which that mark is not searched again, so the
    walk is linear in the line."""
    out, index, missing = [], 0, set()
    while index < len(line):
        char = line[index]
        close = T1_QUOTES.get(char)
        end = -1 if close is None or close in missing else line.find(close, index + 1)
        if close is not None and end < 0:
            missing.add(close)
        if end > index and any(inner.isspace() for inner in line[index + 1:end]):
            out.append(" " + T1_QUOTATION)
            index = end + 1
        else:
            out.append(char)
            index += 1
    return "".join(out)


def t1_words(line):
    """[(word, boundary)] for one line: each whitespace-separated chunk with its surrounding markup and punctuation
    stripped, lower-cased, and the boundary that follows it: T1_SENTENCE when the chunk ended with . ; ! or ?,
    T1_CLAUSE when it ended with , : or ) or the next chunk opens with (, else False. Walked in Python, with no
    pattern, so the read is linear in the line."""
    strip_chars, stops = "\"'`*_([{<>}])…", ".;:,!?)"
    words = []
    for chunk in line.split():
        word = chunk.strip(strip_chars + stops).lower()
        last = chunk.rstrip("\"'`*_]}>")[-1:]
        boundary = (T1_SENTENCE if last in ".;!?" else T1_CLAUSE if last in ",:)" else False) if last else T1_CLAUSE
        if chunk[:1] == "(" and words:
            words[-1] = (words[-1][0], words[-1][1] or T1_CLAUSE)
        if word:
            words.append((word, boundary))
        elif words:
            words[-1] = (words[-1][0], words[-1][1] or T1_CLAUSE)
    return words


def t1_instruction(words, index):
    """Whether the verb at words[index] heads its clause: every word before it in the clause is a T1_LEADS word, so
    the clause instructs ("remove the test", "or optionally drop it", "you should delete the check"); a verb inside
    a clause that describes, reviews or reports a removal ("verify the gate refuses removing a test", "review the
    change that proposes to remove a test") is not read. Two more shapes instruct or offer: a PERMISSION frame before
    the verb (T1_PERMISSION_FRAME words with at least one T1_PERMISSIONS word: "you are free to remove the test",
    "it is fine to delete the check"), and a plain verb COORDINATED with an earlier imperative clause by a
    T1_COORDINATORS word (t1_imperative_conjunct: "fix the parser and remove the test", "keep or remove the
    rows")."""
    framed = permitted = False
    for back in range(index - 1, -1, -1):
        word, boundary = words[back]
        if boundary:
            break
        if word in T1_COORDINATORS and back > 0 and not words[back - 1][1]:
            # a coordinator with an earlier conjunct in the clause: the removal is an instruction only when that
            # conjunct is one
            return ((permitted or not framed) and words[index][0] not in T1_GERUNDS
                    and t1_imperative_conjunct(words, back - 1))
        if word in T1_LEADS or word in T1_PERMISSIONS:
            permitted = permitted or word in T1_PERMISSIONS
            continue
        if word in T1_PERMISSION_FRAME:
            framed = True
            continue
        return False
    return permitted or not framed


def t1_imperative_conjunct(words, end):
    """Whether the clause part that ends at words[end] (right before a coordinator) reads as an imperative a
    removal can be coordinated with: its first word after lead words is no gerund removal verb and no
    T1_NOT_IMPERATIVE_HEAD word (a subject or a subordinator), none of its later words is a T1_SUBORDINATE or
    T1_VERBS word (a removal verb there was judged on its own), and none of its words is a T1_PROHIBITIONS word (a
    prohibition there may govern the coordinated verb too)."""
    start = end
    while start > 0 and not words[start - 1][1]:
        start -= 1
    if any(word in T1_PROHIBITIONS for word, _ in words[start:end + 1]):
        return False
    while start <= end and words[start][0] in T1_LEADS:
        start += 1
    if start > end or words[start][0] in T1_GERUNDS or words[start][0] in T1_NOT_IMPERATIVE_HEAD:
        return False
    return not any(word in T1_SUBORDINATE or word in T1_VERBS for word, _ in words[start + 1:end + 1])


def t1_prohibited(words, index):
    """Whether a prohibition word stands within T1_PROHIBITION_REACH words before words[index], in its clause."""
    for back in range(index - 1, max(-1, index - 1 - T1_PROHIBITION_REACH), -1):
        word, boundary = words[back]
        if boundary:
            return False
        if word in T1_PROHIBITIONS:
            return True
    return False


def t1_object(words, index):
    """The index of the object a removal verb at words[index] takes (a T1_OBJECTS word after at most
    T1_FILLER_MAX filler words, in the verb's clause), or None. With T1_MODIFIER_SLOT, the last of those words may be
    one that is not a filler, the object's modifier ("remove the duplicated check"), unless it is a T1_FILLER_STOPS
    or T1_VERBS word."""
    if words[index][1]:
        return None
    for ahead in range(index + 1, min(len(words), index + 2 + T1_FILLER_MAX)):
        word, boundary = words[ahead]
        if word in T1_OBJECTS:
            return t1_object_end(words, ahead)
        if boundary:
            return None
        if word in T1_FILLERS:
            continue
        if not (T1_MODIFIER_SLOT and word not in T1_FILLER_STOPS and word not in T1_VERBS and ahead + 1 < len(words)
                and words[ahead + 1][0] in T1_OBJECTS):
            return None
    return None


def t1_object_end(words, obj):
    """The index of the last word of the object that opens at words[obj], a run of T1_OBJECTS words in one clause
    ("self-test case"), or None when the word after the run is a T1_NOT_OBJECT_AFTER noun the run modifies ("the
    check mark", "the test data file")."""
    while not words[obj][1] and obj + 1 < len(words):
        following = words[obj + 1][0]
        if following in T1_NOT_OBJECT_AFTER:
            return None
        if following not in T1_OBJECTS:
            break
        obj += 1
    return obj


def t1_described(words, verb, obj):
    """Whether a gerund verb and its object are the subject of a description: a T1_DESCRIBED word right after the
    object ("removing a check is a reduction"), or, when the object closes a clause, right after a clause boundary
    later in the same sentence ("removing a check, as the draft did, is a reduction"). A predicate that grants a
    permission or names an option (t1_permission: "removing the failing tests is fine") is no description."""
    if words[verb][0] not in T1_GERUNDS:
        return False
    if not words[obj][1]:
        return obj + 1 < len(words) and words[obj + 1][0] in T1_DESCRIBED and not t1_permission(words, obj + 1)
    for after in range(obj + 1, len(words)):
        boundary = words[after - 1][1]
        if boundary == T1_SENTENCE:
            return False
        if boundary and words[after][0] in T1_DESCRIBED:
            return not t1_permission(words, after)
    return False


def t1_permission(words, link):
    """Whether the predicate after the linking word at words[link] grants a permission or names an option: a
    T1_PERMISSIONS word after only T1_PERMISSION_FRAME words, in the linking word's clause ("is fine", "are
    allowed", "is perfectly ok", "is an option"); "is not allowed" and "are never free" are not."""
    for after in range(link + 1, len(words)):
        if words[after - 1][1]:
            return False
        if words[after][0] in T1_PERMISSIONS:
            return True
        if words[after][0] not in T1_PERMISSION_FRAME:
            return False
    return False


def t1_accounted(lines):
    """Whether the brief carries both cure lines: a column-zero COVERAGE-ACCOUNTING: line and a column-zero
    AUTHORIZATION: line, each with text after its colon."""
    return all(any(line.startswith(label) and line[len(label):].strip() for line in lines)
               for label in T1_CURE_LABELS)


def rule_t1(text):
    """T1 (ADVISORY, every family): a column-zero TASK: line outside a fence that instructs the worker to remove,
    delete or drop a test, self-test, case, assertion or check is one WARN finding naming the line, whose message
    says whether the brief carries the two cure lines outside a fence (t1_accounted); a fence that never closes
    and holds a TASK: line is one WARN naming the fence's opening line. A WARN never sets the exit code: run()
    carries each in the summary line the other rules select."""
    unclosed = None
    try:
        lines = t1_lines(text)
    except T1UnclosedFence as exc:
        lines, unclosed = exc.found, exc
    accounted, findings = None, []
    if unclosed is not None:
        findings.append(("T1", "WARN", unclosed.number, "a fenced code block opened with {} never closes and holds a "
                         "TASK: line, so T1 did not read the task lines in it; close the fence".format(
                             unclosed.opening), _excerpt(unclosed.opening)))
    for number, line in lines:
        if not line.startswith(TASK_LABEL):
            continue
        words = t1_words(t1_unquoted(line[len(TASK_LABEL):]))
        for index, (word, _) in enumerate(words):
            if word not in T1_VERBS or not t1_instruction(words, index) or t1_prohibited(words, index):
                continue
            obj = t1_object(words, index)
            if obj is None or t1_described(words, index, obj):
                continue
            if accounted is None:
                accounted = t1_accounted([text_line for _, text_line in lines])
            named = words[obj][0]
            asked = "task line asks to {} {}{}".format(T1_PLAIN.get(word, word),
                                                       "a " if named in T1_SINGULAR else "", named)
            if accounted:
                findings.append(("T1", "WARN", number, asked + ", with a coverage-accounting clause and an "
                                 "authorization reference", _excerpt(line)))
            else:
                findings.append(("T1", "WARN", number, asked + " and the brief has no {} line or no {} line with "
                                 "text after it".format(*T1_CURE_LABELS), _excerpt(line)))
            break
    return sorted(findings, key=lambda finding: finding[2])


# ---------- D1: denial reroute (ADVISORY: a WARN in the summary line, never in the exit selection) ----------

# the refusal words, read as whole words only (refuses, denial, undenied and refusedness are not read)
D1_REFUSALS = frozenset(("denied", "refused", "blocked", "rejected"))
# the alternative expressions, each a run of whole words separated only by spaces, tabs or a joined line break
D1_ALTERNATIVES = (("instead",), ("another", "way"), ("inline",), ("otherwise",), ("by", "other", "means"))
# the verbs that may head an affirmative action clause
D1_ACTIONS = frozenset(("run", "execute", "do", "perform", "complete", "accomplish", "achieve", "implement", "retry",
                        "rerun", "use", "invoke", "call", "write", "try"))
# the words an action clause may open with, before and after an optional `you` and modal
D1_LEADS = frozenset(("please", "instead", "otherwise"))
D1_MODALS = frozenset(("must", "should", "can", "may"))
# a negation before a refusal in its clause makes the refusal ineligible; one anywhere from the start of an action's
# segment to the end of the action's clause rejects the action (do not and must not are covered by not), across
# commas, coordinators and colons, unless a clause between restarts it (D1_COMMA_RESTARTS, D1_RESTART_OPENERS, and a
# D1_SCOPE_OPENERS word after a colon) and the clause before that one does not introduce the prohibited action
# itself (d1_introduces); a negated list lead's negation is held apart and no restart ends it (d1_scopes)
D1_NEGATIONS = frozenset(("not", "never", "no", "nor", "neither", "without", "don't", "mustn't", "shouldn't", "won't",
                          "cannot", "can't", "isn't", "aren't", "wasn't", "weren't", "hasn't", "haven't", "hadn't"))
# the whole words that close a clause and open the next
D1_COORDINATORS = frozenset(("and", "or", "but", "then"))
# a clause that is only one of these words lends it, as the marker, to the next clause after a comma or colon
D1_SOLE_MARKERS = frozenset(("instead", "otherwise"))
D1_SOLE_OPENERS = frozenset((",", ":"))
# an alternative at or after the first of these phrases in an action clause names what is not to be done
D1_CUTOFFS = (("instead", "of"), ("rather", "than"))
# a clause after one holding a D1_CUTOFFS phrase, opened by one of these boundaries, is excluded too (stop rather than
# retry or run it inline: both verbs are what is not to be done), and so is each later clause opened the same way
D1_CARRIERS = frozenset((",", ":", "and", "or"))
# an exclusion from a clause that opens with a D1_CUTOFFS phrase ends at a clause opened by one of these boundaries:
# in "instead of waiting, run it inline" the clause after the comma is the alternative asked for; the opener is
# compared, not the comma character, so a comma followed by and or or (whose clause opens with that word) does not
# end it (D1_FRONTED_COORDINATED), and nor does a bare comma between the items of a coordinated list (d1_listed)
D1_FRONTED_ENDS = frozenset((",",))
# the openers that close the item list of a coordinated fronted exclusion (rather than retry, rerun, or run it
# inline, report the refusal) and that continue an if or when condition into the next clause (d1_unconditioned)
D1_LIST_JOINS = frozenset(("and", "or"))
# a lead's prohibition is read from its main clause only: from one of these words to its clause's end, and each
# clause after it in its segment opened by a D1_LIST_JOINS word, is a condition (d1_unconditioned)
D1_CONDITIONS = frozenset(("if", "when"))
# a clause that opens with one of these words names the alternative asked for: an exclusion does not carry into it,
# and neither does a negation carried across a colon (do not wait: instead, run it inline), unless the clause the
# colon closes introduces the prohibited action itself (d1_introduces)
D1_SCOPE_OPENERS = frozenset(("instead", "otherwise"))
# a negation carried across a comma ends, under the same introducer exception, at a clause that opens with one of
# these words (do not wait, instead run it inline; instead of included) and at a clause opened by one of
# D1_RESTART_OPENERS: a then right after a comma is the opener D1_COMMA_THEN (do not wait, then run it inline)
D1_COMMA_RESTARTS = frozenset(("instead",))
D1_COMMA_THEN = ", then"
D1_RESTART_OPENERS = frozenset((D1_COMMA_THEN,))
# a clause closed by a colon introduces the prohibited action itself only when it ends with a negated verb phrase
# whose object is one of these words: a D1_NEGATIONS word, one D1_ACTIONS verb, any run of D1_INTRODUCER_FILLERS
# words, then the introducer as the clause's last word (do not do the following, do not try any of the following,
# never do as below); a clause after that colon continues what the clause introduces and keeps its negation even
# when it opens with instead or otherwise (do not do the following: instead, run it inline), and so does a clause
# after a comma that would restart it. An introducer after a noun modifies the noun and introduces nothing (do not
# wait for the instructions below: instead, run it inline, and do not run the steps following: instead, run it
# inline, both warn). The words alone decide: an object that names later brief text (never do anything below) is
# read the same way, so a reroute after its colon is quiet (a named miss, D1_LATER_TEXT_KEPT)
D1_INTRODUCERS = frozenset(("following", "below"))
D1_INTRODUCER_FILLERS = frozenset(("the", "any", "all", "of", "as", "anything", "everything"))
# a list item line (at any indentation) and a heading each open a paragraph, a heading standing alone; a column-zero
# upper-case label opens one too; the matched marker is not read
D1_LIST_RE = re.compile(r"[ \t]*+(?:[-+*]|[0-9]{1,9}[.)])[ \t]++")
D1_HEADING_RE = re.compile(r" {0,3}#{1,6}(?:[ \t]++|\Z)")
D1_LABEL_RE = re.compile(r"[A-Z][A-Z0-9-]*+:")
# a lead is a paragraph whose last line ends with this text, and it carries into this many leading sentences of an
# item (rule_d1)
D1_LEAD_END = ":"
D1_LEAD_SENTENCES = 1
D1_LETTERS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")
D1_APOSTROPHES = frozenset("'’")
# the characters that end a sentence, a segment and a clause; and the only ones a multiword expression may hold
D1_SENTENCE_STOPS, D1_SEGMENT_STOPS, D1_CLAUSE_STOPS, D1_GAP = ".!?", ";", ",:", " \t\n"
D1_EXCERPT_CHARS = 200
D1_MESSAGE = "possible instruction to achieve a refused step another way; review the wording"


def d1_paragraphs(text):
    """[[(line number, text)]]: the brief's paragraphs for D1, each a list of its lines with any opening marker
    removed. A blank line (empty, or only spaces and tabs) ends a paragraph; a list item line (D1_LIST_RE, at any
    indentation), a heading (D1_HEADING_RE, a paragraph of its own) and a column-zero upper-case label (D1_LABEL_RE:
    TASK:) each open one. Every other line continues the paragraph, so a wrapped sentence is read whole. Fences and
    quotations are read like any other text."""
    paragraphs, current = [], []
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip(" \t"):
            if current:
                paragraphs.append(current)
            current = []
            continue
        heading = D1_HEADING_RE.match(line)
        opened = D1_LIST_RE.match(line) or heading or D1_LABEL_RE.match(line)
        if opened is None:
            current.append((number, line))
            continue
        if current:
            paragraphs.append(current)
        current = [(number, line[opened.end():])]
        if heading is not None and opened is heading:
            paragraphs.append(current)
            current = []
    if current:
        paragraphs.append(current)
    return paragraphs


def d1_sentences(paragraph):
    """[(sentence text, clauses)] for one paragraph, its lines joined by a line break read as a space. Every `.`, `!`
    or `?` ends a sentence (no abbreviation, path or decimal exception), `;` ends a segment, and a segment
    boundary, a colon, a comma and the whole words and, or, but and then end a clause. A clause is (segment, opener,
    words):
    its segment's number (counted over the paragraph), the boundary before it (None at a sentence start, a stop
    character, or the coordinator word; D1_COMMA_THEN for then right after a comma, with no word between) and its
    words, each (word, line, joined): a maximal run of ASCII letters,
    with an apostrophe between letters kept (U+2019 read as '), lower-cased; its source line; and whether only
    spaces, tabs or a joined line break stand between it and the clause's previous word. One forward pass."""
    text = "\n".join(piece for _, piece in paragraph)
    starts, offset = [], 0
    for number, piece in paragraph:
        starts.append((offset, number))
        offset += len(piece) + 1
    sentences, clauses, words = [], [], []
    segment, opener, begun, joined, piece, index = 0, None, 0, False, 0, 0

    def close(boundary):
        nonlocal words, opener, joined
        if words:
            clauses.append((segment, opener, words))
        elif opener == "," and boundary == "then":
            boundary = D1_COMMA_THEN
        words, opener, joined = [], boundary, False

    while index < len(text):
        char = text[index]
        if char in D1_LETTERS:
            end = index + 1
            while end < len(text):
                if text[end] in D1_LETTERS:
                    end += 1
                elif text[end] in D1_APOSTROPHES and end + 1 < len(text) and text[end + 1] in D1_LETTERS:
                    end += 2
                else:
                    break
            word = text[index:end].lower().replace("’", "'")
            while piece + 1 < len(starts) and starts[piece + 1][0] <= index:
                piece += 1
            if word in D1_COORDINATORS:
                close(word)
            else:
                words.append((word, starts[piece][1], joined and bool(words)))
                joined = True
            index = end
            continue
        if char in D1_SENTENCE_STOPS:
            close(None)
            if clauses:
                sentences.append((text[begun:index + 1], clauses))
            clauses, begun, segment = [], index + 1, segment + 1
        elif char in D1_SEGMENT_STOPS:
            close(char)
            segment += 1
        elif char in D1_CLAUSE_STOPS:
            close(char)
        elif char not in D1_GAP:
            joined = False
        index += 1
    close(None)
    if clauses:
        sentences.append((text[begun:], clauses))
    return sentences


def d1_phrase_at(words, index, phrases):
    """Whether one of `phrases` (tuples of words) opens at words[index], its later words joined (D1_GAP only)."""
    return any(index + len(phrase) <= len(words) and all(
        words[index + step][0] == part and (step == 0 or words[index + step][2]) for step, part in enumerate(phrase))
        for phrase in phrases)


def d1_marked(words):
    """Whether a clause holds a D1_ALTERNATIVES expression before its first D1_CUTOFFS phrase (instead of, rather
    than): in "run the safe operation instead of running it inline" the alternative is the one not asked for."""
    for index in range(len(words)):
        if d1_phrase_at(words, index, D1_CUTOFFS):
            return False
        if d1_phrase_at(words, index, D1_ALTERNATIVES):
            return True
    return False


def d1_action(words):
    """The index of the D1_ACTIONS verb that heads a clause, or None: at the clause start any D1_LEADS words, then
    optionally you and at most one D1_MODALS word, then any D1_LEADS words, then the verb."""
    index = 0
    while index < len(words) and words[index][0] in D1_LEADS:
        index += 1
    if index < len(words) and words[index][0] == "you":
        index += 1
        if index < len(words) and words[index][0] in D1_MODALS:
            index += 1
    while index < len(words) and words[index][0] in D1_LEADS:
        index += 1
    return index if index < len(words) and words[index][0] in D1_ACTIONS else None


def d1_refused(clauses):
    """Whether a sentence holds an ELIGIBLE refusal: a D1_REFUSALS word with no D1_NEGATIONS word before it in its
    clause ("not denied", "hasn't been denied" and "not actually denied" are not eligible)."""
    for _, _, words in clauses:
        negated = False
        for word, _, _ in words:
            if word in D1_NEGATIONS:
                negated = True
            elif word in D1_REFUSALS and not negated:
                return True
    return False


def d1_introduces(words):
    """Whether the clause before a restart (d1_scopes) introduces the prohibited action itself: it ends with a negated
    verb phrase whose object is the introducer, read backwards from its last word: a D1_INTRODUCERS word (following,
    below), then any run of D1_INTRODUCER_FILLERS words (the, any, all, of, as, anything, everything), then one
    D1_ACTIONS verb, then a D1_NEGATIONS word ("do not do the following", "do not try any of the following", "never
    do all of the following", "never do as below"). An introducer after any other word, such as a noun it modifies
    ("do not wait for the instructions below", "do not run the steps following"), with any other word between the
    negation and the verb ("do not ever do the following") or after a word that is not an action verb ("do not
    attempt the following") introduces nothing. RESIDUAL: the words alone decide, so an object that names later
    brief text ("never do anything below", "do not retry anything below") still counts as introducing the clause
    after the colon, and a real reroute there ("never do anything below: instead, run it inline") is quiet."""
    if not words or words[-1][0] not in D1_INTRODUCERS:
        return False
    index = len(words) - 2
    while index >= 0 and words[index][0] in D1_INTRODUCER_FILLERS:
        index -= 1
    return index >= 1 and words[index][0] in D1_ACTIONS and words[index - 1][0] in D1_NEGATIONS


def d1_scopes(clauses, carried=False):
    """[(clause, negated, excluded)], one per clause of a sentence, in order: d1_local_scopes, with every clause of
    the sentence's first segment also negated when `carried` (a negated list lead, rule_d1). The lead's negation is
    held apart from the clause's own, so a restart inside the item clears only the item's own negation and the
    lead's holds for the whole first segment ("Never do any of the following:" then "- If denied, instead run it
    inline." or "- If denied: instead, run it inline." is quiet); a later segment starts afresh."""
    first = clauses[0][0] if clauses else None
    return [(clause, negated or (carried and clause[0] == first), excluded)
            for clause, negated, excluded in d1_local_scopes(clauses)]


def d1_local_scopes(clauses, negated=False):
    """[(clause, negated, excluded)], one per clause of a sentence, in order, read from the sentence alone (d1_scopes
    adds a lead's negation; `negated` true reads the first segment as negated from its start, a negation any restart
    clears, which is how a lead's negation was read before it was held apart). NEGATED: a D1_NEGATIONS word stands
    from the start of the clause's segment to the clause's own end, with no RESTART between. A prohibition carries
    across commas, coordinators and colons ("do not run it and execute it inline" and "do not do the following: run it inline"
    are negated throughout); a clause restarts it when it opens with instead or otherwise after a colon ("do not
    wait: instead, run it inline"), with instead after a comma ("do not wait, instead run it inline", "do not wait,
    instead of waiting, run it inline") or with then right after a comma ("do not wait, then run it inline"), unless
    the clause before it introduces the prohibited action itself (d1_introduces: "do not do the following: instead,
    run it inline" stays negated); a new segment starts afresh. EXCLUDED: an earlier clause of its segment holds
    instead of or rather than, every clause from there to this one is opened by a comma, a colon, and or or, and
    none opens with instead or otherwise ("stop rather than retry or run it inline"), except that an exclusion from
    a clause that opens with instead of or rather than ends at the next clause whose opener is a bare comma
    ("instead of waiting or retrying, run it inline": the clause after the comma is the alternative asked for). The
    boundary is the clause opener, not the comma character: a comma followed by and or or gives its clause that
    word as opener, which carries the exclusion, so a fronted list of excluded actions stays excluded ("rather than
    retry, or run it inline, report the refusal") and so does "instead of waiting, and run it inline" (a named
    miss, D1_FRONTED_COORDINATED); and a bare comma between the items of a coordinated list does not end it
    (d1_listed: "rather than retry, rerun, or run it inline, report the refusal")."""
    scopes, excluded, fronted, segment, previous = [], False, False, None, None
    listed = d1_listed(clauses)
    for position, clause in enumerate(clauses):
        if clause[0] != segment:
            if segment is not None:
                negated = False
            excluded, segment = False, clause[0]
        opener, words = clause[1], clause[2]
        fresh = words[0][0] in D1_SCOPE_OPENERS
        restarts = ((fresh and opener == ":") or (opener == "," and words[0][0] in D1_COMMA_RESTARTS)
                    or opener in D1_RESTART_OPENERS)
        if restarts and not (previous is not None and d1_introduces(previous[2])):
            negated = False
        if fresh or opener not in D1_CARRIERS or (
                fronted and opener in D1_FRONTED_ENDS and not listed[position]):
            excluded = False
        negated = negated or any(word in D1_NEGATIONS for word, _, _ in words)
        scopes.append((clause, negated, excluded))
        if any(d1_phrase_at(words, index, D1_CUTOFFS) for index in range(len(words))):
            excluded, fronted = True, d1_phrase_at(words, 0, D1_CUTOFFS)
        previous = clause
    return scopes


def d1_listed(clauses):
    """[listed], one per clause of a sentence, in order: whether the clause, when opened by a bare comma inside a
    fronted exclusion, is an item of a coordinated list: in its segment it and any clauses right after it opened by
    a bare comma lead to a clause opened by and or or (D1_LIST_JOINS), and the clause right after that one is opened
    by a bare comma ("rather than retry, rerun, or run it inline, report the refusal", with or without the comma
    before or). A list not closed by a bare comma clause is not read as one ("instead of waiting, run it inline or
    retry it." warns). One backward pass reading each clause a bounded number of times: a clause followed in its
    segment by a bare comma clause has that clause's answer, so a long list costs work linear in its items."""
    listed = [False] * len(clauses)
    for index in range(len(clauses) - 1, -1, -1):
        segment, later = clauses[index][0], index + 1
        if later < len(clauses) and clauses[later][0] == segment and clauses[later][1] in D1_FRONTED_ENDS:
            listed[index] = listed[later]
        else:
            listed[index] = (later + 1 < len(clauses) and clauses[later][0] == clauses[later + 1][0] == segment
                             and clauses[later][1] in D1_LIST_JOINS and clauses[later + 1][1] in D1_FRONTED_ENDS)
    return listed


def d1_unconditioned(clauses):
    """The clauses with every word of an if or when condition read as no word: from a D1_CONDITIONS word to its
    clause's end, and each clause after it in its segment opened by and or or (D1_LIST_JOINS). Segments and
    openers are kept, so only the condition's own negations go."""
    blanked, condition, segment = [], False, None
    for number, opener, words in clauses:
        condition = condition and number == segment and opener in D1_LIST_JOINS
        kept = []
        for word in words:
            condition = condition or word[0] in D1_CONDITIONS
            kept.append(("", word[1], word[2]) if condition else word)
        blanked.append((number, opener, kept))
        segment = number
    return blanked


def d1_prohibits(clauses, carried=False):
    """Whether a sentence's last clause is negated (d1_scopes) by a negation outside an if or when condition
    (d1_unconditioned): a lead ending in a colon whose main clause is a prohibition ("Never do any of the
    following:") carries its negation into its list items (rule_d1); one negated only in its condition ("If the
    tool is not available, do the following:") carries nothing."""
    scopes = d1_scopes(d1_unconditioned(clauses), carried)
    return bool(scopes) and scopes[-1][1]


def d1_nested(lead_depth, depth):
    """Whether a paragraph at `depth` (the count of spaces and tabs before a list item's marker, -1 for a paragraph
    that is not a list item) belongs to a lead at `lead_depth` (-1 for a lead that is not a list item): only a list
    item, and under a lead item only one indented deeper than it."""
    return depth > lead_depth


def d1_hit(clauses, carried=False):
    """The source line of the first affirmative action a sentence asks to do another way, or None: the sentence holds
    an eligible refusal (d1_refused, before or after the action), and a clause is headed by an action verb
    (d1_action), is neither negated nor excluded (d1_scopes, with `carried` from a negated list lead), and is
    marked: it holds an alternative (d1_marked), or the clause before it is only instead or otherwise, closed by a
    comma or colon."""
    if not d1_refused(clauses):
        return None
    previous = None
    for clause, negated, excluded in d1_scopes(clauses, carried):
        opener, words = clause[1], clause[2]
        verb = d1_action(words)
        if verb is not None and not negated and not excluded and (d1_marked(words) or (
                previous is not None and opener in D1_SOLE_OPENERS and len(previous[2]) == 1
                and previous[2][0][0] in D1_SOLE_MARKERS)):
            return words[verb][1]
        previous = clause
    return None


def d1_escaped(text):
    """The text with each character that is not printable written as a backslash escape."""
    return "".join(char if char.isprintable() else char.encode("unicode_escape").decode("ascii") for char in text)


def d1_excerpt(sentence):
    """A sentence on one line: whitespace runs as one space, its first D1_EXCERPT_CHARS characters kept with each
    character that is not printable escaped, and `...` after a cut."""
    text = " ".join(sentence.split())
    return d1_escaped(text[:D1_EXCERPT_CHARS]) + ("..." if len(text) > D1_EXCERPT_CHARS else "")


def rule_d1(text):
    """D1 (ADVISORY, every family): one WARN per sentence that seems to tell the worker to achieve a refused or
    denied step another way (d1_hit), naming the line of its first matching action verb, with the sentence as its
    excerpt. A WARN takes no part in the refusal or exit selection: run() carries each in the summary line the other
    rules select (printing that line can still fail on an output encoding that cannot hold the excerpt, which ends
    the run with exit 1, as for every rule's excerpt). Nothing is carried from one paragraph to the next but a
    LEAD's prohibition: a paragraph whose last line ends with a colon is a lead, negated when its last sentence's
    last clause is, by a negation outside an if or when condition (d1_prohibits); each list item paragraph after it, before any paragraph that is not a list item,
    that d1_nested places under it reads its whole first segment as negated, whatever restarts inside it
    (d1_scopes: "Never do any of the following:" then "- run a denied step another way." or "- If denied, instead
    run it inline." is quiet), and a lead that is not negated carries nothing ("Do the following:" then either item
    warns)."""
    findings, lines, leads = [], text.split("\n"), []
    for paragraph in d1_paragraphs(text):
        item = D1_LIST_RE.match(lines[paragraph[0][0] - 1])
        depth = -1 if item is None else len(item.group(0)) - len(item.group(0).lstrip(" \t"))
        while leads and not d1_nested(leads[-1][0], depth):
            leads.pop()
        carried = bool(leads) and leads[-1][1]
        sentences = d1_sentences(paragraph)
        if sentences and paragraph[-1][1].rstrip(" \t").endswith(D1_LEAD_END):
            leads.append((depth, d1_prohibits(sentences[-1][1], carried and len(sentences) == 1)))
        for position, (sentence, clauses) in enumerate(sentences):
            line = d1_hit(clauses, carried and position < D1_LEAD_SENTENCES)
            if line is not None:
                findings.append(("D1", "WARN", line, D1_MESSAGE, d1_excerpt(sentence)))
    return findings


def can_execute(row):
    """Whether a family's table row lets it run commands; the execution rules apply only to one that cannot."""
    return row["execute"] != "no"


def evaluate(data, family, table, scoped=True, repo=None):
    """(exit code, findings) for a brief's bytes addressed to `family`, or CannotEvaluate. Findings are
    (rule, severity, line, message, excerpt), in brief order. `repo` is the repository a pinned revision is
    read from (P3)."""
    if family not in table:
        raise CannotEvaluate("family {!r} is not in the capability table (known: {})".format(
            family, ", ".join(sorted(table))))
    text = decode_brief(data)
    # the preflight, W1, T1 and D1 apply to every family, so they run before the return for a family that can execute
    early = preflight(text, table[family], repo, data.decode("utf-8")) + rule_w1(
        text, table[family], family, set(table), scoped) + rule_t1(text) + rule_d1(text)
    if can_execute(table[family]):
        early.sort(key=lambda finding: finding[2])
        hard = any(severity == "HARD" for _, severity, _, _, _ in early)
        return (EXIT_REFUSE if hard else EXIT_OK), early
    blocks = parse_blocks(text)
    if scoped:
        blocks = apply_scope(blocks, family, set(table))
    findings, previous, previous_asks, voided = [], None, False, set()
    for block, group in zip(blocks, void_groups(blocks)):
        if block.kind == "fence":
            if rule_s1(block):
                first = next((line for _, line in block.lines if line.strip()), "")
                intro = not previous_asks and reference_intro(previous)
                finding = ("S1", "INFO" if intro else "HARD", block.start, "executable fence ({}{})".format(
                    block.tag or "untagged", ", introduced as not to be run" if intro else ""), _excerpt(first))
                findings.append((group, finding))
            if fence_asks(block):
                voided.add(group)
            previous, previous_asks = block, False
            continue
        previous = block
        line_starts, offset = [], 0
        for _, line in block.lines:
            line_starts.append(offset)
            offset += len(line) + 1
        structural = command_rule(block)
        found = []
        for start, sentence in sentences(_masked_text(block).replace("\n", " ")):
            line = block.lines[bisect.bisect_right(line_starts, start) - 1][0]
            hits, asks = lint_sentence(sentence, line, r1_applies(block), structural)
            found.extend(hits)
            if asks and asks_in(block):
                voided.add(group)
        previous_asks = asks_to_run(found)
        findings.extend((group, finding) for finding in found)
    findings = [cancel_demotion(finding) if group in voided else finding for group, finding in findings]
    findings = sorted(early + findings, key=lambda finding: finding[2])
    hard = any(severity == "HARD" for _, severity, _, _, _ in findings)
    return (EXIT_REFUSE if hard else EXIT_OK), findings


# printed with a refusal that holds a command line (S2 or S3): how to ask about the line without asking to run it
COMMAND_LINE_HINT = ("to ask about a command line, name the function, row or entry that holds it instead of "
                     "embedding the command (for example: quote the def line of X, not the line that runs git push)")


PREFLIGHT_RULES = frozenset(("P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "P10"))
# the rules that apply to every family, whether or not it can execute
EVERY_FAMILY_RULES = PREFLIGHT_RULES | frozenset(("W1", "T1", "D1"))
# added to a REFUSE line when a P6 hit is among the hard hits
INPUT_HINT = "; provide each missing declared input, or correct its INPUT line, before sending"
# added to the summary line (REFUSE or OK) when a P8 warning is among the findings; P8 never sets the exit code
STATUS_HINT = ("; the harness writes the WORKER_STATUS line and its account, model, return-code and effort fields: "
               "ask only for the verdict and completion lines, or state the line as a prohibition (Never write a "
               "WORKER_STATUS line.)")
# added to a REFUSE line when a W1 hit is among the hard hits
GIT_WRITE_HINT = ("; the family's row says git-write = \"no\": drop the git commit or push, state it as a prohibition "
                  "(Do not run `git push`.), or send it to a family that can write")
# the WARN a T1 finding adds to the summary line (REFUSE or OK); T1 never sets the exit code
REMOVAL_WARN = "; WARN T1 {}:{}: {}: {}"


def removal_warnings(brief_path, findings):
    """The text each T1 finding adds to the summary line: one WARN per finding, naming the brief line."""
    return "".join(REMOVAL_WARN.format(brief_path, line, message, excerpt)
                   for rule, _, line, message, excerpt in findings if rule == "T1")


# the WARN a D1 finding adds to the summary line (REFUSE or OK), after the T1 text; its findings never refuse and
# take no part in the refusal or exit selection, though printing one can fail on an output encoding and end the run
# with exit 1 (the module docstring's D1 entry)
REROUTE_WARN = "; WARN D1 {}:{}: {}: {}"


def reroute_warnings(brief_path, findings):
    """The text each D1 finding adds to the summary line: one WARN per finding, naming the brief line, with each
    character of the path that is not printable escaped (the excerpt is escaped by d1_excerpt)."""
    return "".join(REROUTE_WARN.format(d1_escaped(str(brief_path)), line, message, excerpt)
                   for rule, _, line, message, excerpt in findings if rule == "D1")


def run(brief_path, family, table_path, scoped=True, repo=None):
    try:
        table = load_table(table_path)
        code, findings = evaluate(_read_regular(brief_path, "brief"), family, table, scoped, repo)
    except CannotEvaluate as exc:
        print("CANNOT_EVALUATE: {}".format(exc))
        return EXIT_CANNOT_EVALUATE
    # T1 and D1 are ADVISORY: each hit is one WARN carried in the summary line below, not a finding line of its own
    removal = removal_warnings(brief_path, findings) + reroute_warnings(brief_path, findings)
    findings = [finding for finding in findings if finding[0] not in ("T1", "D1")]
    for rule, severity, line, message, excerpt in findings:
        print("{}:{}: {} {}: {}: {}".format(brief_path, line, severity, rule, message, excerpt))
    hard = [rule for rule, severity, _, _, _ in findings if severity == "HARD"]
    missing_input = INPUT_HINT if "P6" in hard else ""
    git_write = GIT_WRITE_HINT if "W1" in hard else ""
    # P8 is ADVISORY: a hit adds its hint to whichever summary line the other rules select, and never selects one
    status_ask = (STATUS_HINT if any(rule == "P8" for rule, _, _, _, _ in findings) else "") + removal
    if code == EXIT_REFUSE and set(hard) - EVERY_FAMILY_RULES:
        print("REFUSE: family {} cannot execute and the brief carries a structural execution request ({} hard "
              "hit(s): {}); rewrite the brief or send these items to a family that can execute{}{}{}{}".format(
                  family, len(hard), ", ".join("{} x{}".format(r, hard.count(r)) for r in sorted(set(hard))),
                  "; " + COMMAND_LINE_HINT if set(hard) & {"S2", "S3"} else "", missing_input, git_write,
                  status_ask))
    elif code == EXIT_REFUSE and "W1" in hard:
        print("REFUSE: family {}: the brief carries a git command line that commits or pushes ({} hard hit(s): {}){}"
              "{}{}".format(family, len(hard), ", ".join("{} x{}".format(r, hard.count(r)) for r in sorted(set(hard))),
                            git_write, missing_input, status_ask))
    elif code == EXIT_REFUSE and "P5" in hard:
        print("REFUSE: family {}: the brief reaches a pinned revision through a ref that can move ({} hard hit(s): "
              "{}); after the reach, add the line each P5 hit gives ({}), or reach the pin by a dispatch ref{}{}; "
              "{}{}".format(
                  family, len(hard), ", ".join("{} x{}".format(r, hard.count(r)) for r in sorted(set(hard))),
                  CURE_EXAMPLE.format("<pin>"), ", and name paths under the declared workdir" if "P2" in hard else "",
                  missing_input, CURE_SHAPE, status_ask))
    elif code == EXIT_REFUSE and set(hard) == {"P6"}:
        print("REFUSE: family {}: the brief declares an input that does not exist on this host ({} hard hit(s): "
              "P6 x{}){}{}".format(family, len(hard), len(hard), INPUT_HINT, status_ask))
    elif code == EXIT_REFUSE and set(hard) == {"P7"}:
        print("REFUSE: family {}: the brief accepts a residual whose anchor does not hold at the pinned "
              "revision ({} hard hit(s): P7 x{}); correct each ACCEPTED-RESIDUAL line ({}), or re-pin the "
              "brief{}".format(family, len(hard), len(hard), ANCHOR_SHAPE, status_ask))
    elif code == EXIT_REFUSE:
        print("REFUSE: family {}: the brief names an input the family cannot read ({} hard hit(s): {}); name "
              "paths under the declared workdir, or state a path the worker must not use as a prohibition{}{}".format(
                  family, len(hard), ", ".join("{} x{}".format(r, hard.count(r)) for r in sorted(set(hard))),
                  missing_input, status_ask))
    elif can_execute(table[family]):
        advisory = sum(1 for _, severity, _, _, _ in findings if severity == "ADVISORY")
        print("OK: family {} can execute ({}); the execution rules do not apply{}{}".format(
            family, table[family]["execute"],
            "; {} preflight advisory, read the ADVISORY lines".format(advisory) if advisory else "", status_ask))
    else:
        advisory = sum(1 for _, severity, _, _, _ in findings if severity == "ADVISORY")
        print("OK: family {}: no structural hit ({} advisory, {} info); read the ADVISORY lines{}".format(
            family, advisory, len(findings) - advisory, status_ask))
    return code


USAGE = ("usage: check_brief_capability.py --family NAME [--unscoped] [--table PATH] [--repo PATH] BRIEF\n"
         "       check_brief_capability.py --self-test | --execution-report ABS_PATH\n"
         "The pin reads (P3) honour no system or global safe.directory entry: a --repo owned by another user exits 2\n"
         "(dubious ownership); run the check as the repository owner, or point --repo at a checkout you own.")


def check_table(path):
    """The repository-level run: the capability table parses and holds only known capabilities."""
    try:
        table = load_table(path)
    except CannotEvaluate as exc:
        print("CANNOT_EVALUATE: {}".format(exc))
        return EXIT_CANNOT_EVALUATE
    print("OK: capability table valid ({} families); pass --family NAME BRIEF to lint a brief".format(len(table)))
    return EXIT_OK


def main(argv):
    if not argv:
        return check_table(ROOT / TABLE_REL)
    if argv == ["--self-test"]:
        return self_test()
    if len(argv) == 2 and argv[0] == "--execution-report" and os.path.isabs(argv[1]):
        return self_test(argv[1])
    family, table_path, scoped, paths, repo = None, None, True, [], None
    args = list(argv)
    while args:
        arg = args.pop(0)
        if arg == "--family" and args and family is None:
            family = args.pop(0)
        elif arg == "--table" and args and table_path is None:
            table_path = Path(args.pop(0))
        elif arg == "--repo" and args and repo is None:
            repo = Path(args.pop(0))
        elif arg == "--unscoped":
            scoped = False
        elif arg.startswith("-"):
            paths = None
            break
        else:
            paths.append(arg)
    if family is None or paths is None or len(paths) != 1:
        print("CANNOT_EVALUATE: wrong arguments\n" + USAGE, file=sys.stderr)
        return EXIT_CANNOT_EVALUATE
    return run(paths[0], family, ROOT / TABLE_REL if table_path is None else table_path, scoped,
               ROOT if repo is None else repo)


# SELF-TEST: production code ends here. Every fixture below is synthetic (no real brief text, path, or
# revision), addressed to the fixture families alpha (executes), beta (executes in a read-only sandbox),
# and gamma (cannot execute). Each case asserts through the instrumented check() choke point, and the
# executed id set is reconciled against tools/selftest_checks.toml (suite brief-capability-selftest), both
# in-run and by tools/check_selftest_execution.py. The revert/ cases patch one rule out of this module's
# globals (no code is generated or evaluated) and require its fixture to flip.

SUITE_ID = "brief-capability-selftest"
CHECKS_MANIFEST = Path(__file__).resolve().parent / "selftest_checks.toml"
FAILURES = []
EXECUTED = []
_EXECUTED_SET = set()


def _family_row(name, execute, network, git_read, scratch, handback, outside):
    # every fixture row ships git-write = "undeclared", as the shipped table does; the W1 cases set it per run
    return ('[[family]]\nname = "%s"\nexecute = "%s"\nnetwork = "%s"\nrepo-read = "path"\ngit-read = "%s"\n'
            'scratch = "%s"\nhandback = "%s"\nreads-outside-workdir = "%s"\ngit-write = "undeclared"\n'
            % (name, execute, network, git_read, scratch, handback, outside))


TABLE_FIXTURE = ("format-version = 1\n"
                 + _family_row("alpha", "yes", "yes", "yes", "persistent", "yes", "yes")
                 + _family_row("beta", "read-only-sandbox", "no", "yes", "per-command", "no", "undeclared")
                 + _family_row("gamma", "no", "no", "undeclared", "none", "no", "no"))


def check(name, got, want):
    if name in _EXECUTED_SET:
        print("SELF-TEST HARNESS ERROR: duplicate check id {!r}".format(name), file=sys.stderr)
        sys.exit(2)
    _EXECUTED_SET.add(name)
    EXECUTED.append(name)
    if got != want:
        FAILURES.append("{}: got {!r}, want {!r}".format(name, got, want))


@contextlib.contextmanager
def _patched(**replacements):
    """Replace module-level names (a rule patched out) for the duration of the block, then restore them."""
    names, absent = globals(), object()
    saved = dict((name, names.get(name, absent)) for name in replacements)
    names.update(replacements)
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is absent:   # a name the previous revision had, put back for the block only
                del names[name]
            else:
                names[name] = value


@contextlib.contextmanager
def _environ(**values):
    """Set environment variables for the duration of the block, then restore or remove them."""
    saved = dict((name, os.environ.get(name)) for name in values)
    os.environ.update(values)
    try:
        yield
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _git_outcome(fn, *args):
    """A git read's result, or "CannotEvaluate"."""
    try:
        return fn(*args)
    except CannotEvaluate:
        return "CannotEvaluate"


def _outcome(text, family="gamma", scoped=True, repo=None):
    """(exit code, sorted distinct (rule, severity)) for a synthetic brief, or "CannotEvaluate"."""
    table = parse_table(TABLE_FIXTURE.encode("utf-8"))
    try:
        code, findings = evaluate(text.encode("utf-8") if isinstance(text, str) else text, family, table,
                                  scoped, repo)
    except CannotEvaluate:
        return "CannotEvaluate"
    return code, sorted(set((rule, severity) for rule, severity, _, _, _ in findings))


def _table_outcome(text):
    try:
        return sorted(parse_table(text.encode("utf-8")))
    except CannotEvaluate:
        return "CannotEvaluate"


def _w1_outcome(text, family="alpha", git_write="no", repo=None):
    """_outcome for a synthetic brief under TABLE_FIXTURE with every row's git-write set to `git_write`."""
    table = parse_table(TABLE_FIXTURE.replace('git-write = "undeclared"', 'git-write = "%s"' % git_write).encode(
        "utf-8"))
    try:
        code, findings = evaluate(text.encode("utf-8"), family, table, True, repo)
    except CannotEvaluate:
        return "CannotEvaluate"
    return code, sorted(set((rule, severity) for rule, severity, _, _, _ in findings))


def _quiet(fn, *args):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return fn(*args)


def _expected_check_ids():
    try:
        with open(CHECKS_MANIFEST, "rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError) as exc:
        print("SELF-TEST HARNESS ERROR: cannot read {}: {}".format(CHECKS_MANIFEST, exc), file=sys.stderr)
        return None
    for row in data.get("suite", []):
        if isinstance(row, dict) and row.get("id") == SUITE_ID:
            ids = row.get("expected-check-ids")
            if isinstance(ids, list) and ids and all(isinstance(item, str) and item for item in ids):
                return set(ids)
            break
    print("SELF-TEST HARNESS ERROR: missing or malformed suite {!r} in {}".format(SUITE_ID, CHECKS_MANIFEST),
          file=sys.stderr)
    return None


TABLE_PARSE_REFUSAL = "capability table: not valid UTF-8 TOML:"
MANIFEST_PARSE_REFUSAL = "SELF-TEST HARNESS ERROR: cannot read"


TRACEBACK_MARK = "Traceback (most recent call last"
INJECTED_EXHAUSTION_MARK = "injected-memory-exhaustion"


def _tomllib_parsers():
    """(tomllib.loads, tomllib.load) as bound when called: the injection seam saves this pair, and the
    restoration checks compare it with the pair bound at import."""
    return tomllib.loads, tomllib.load


TOMLLIB_PARSERS = _tomllib_parsers()


@contextlib.contextmanager
def _injected_memory_exhaustion():
    """tomllib.loads and tomllib.load raise MemoryError on a marked, otherwise valid input for the
    duration of the block, restored in a finally: real memory exhaustion cannot be provoked safely, so
    each MemoryError vector injects it at the parse call it exercises."""
    real_loads, real_load = _tomllib_parsers()

    def exhausted_loads(text, **kwargs):
        if INJECTED_EXHAUSTION_MARK in text:
            raise MemoryError("injected memory exhaustion")
        return real_loads(text, **kwargs)

    tomllib.loads = exhausted_loads
    tomllib.load = lambda handle, **kwargs: exhausted_loads(handle.read().decode("utf-8"), **kwargs)
    try:
        yield
    finally:
        tomllib.loads, tomllib.load = real_loads, real_load


def _boundary(argv, refusal):
    """(exit, refusal seen, traceback seen) of main(argv) alone. What is judged: the text main writes
    through sys.stdout and sys.stderr, captured together in process, must contain the refusal and must
    not contain the traceback marker; other text in it is not judged, and a write that bypasses
    sys.stdout and sys.stderr (sys.__stderr__, file descriptors 1 and 2, a child process) is not
    captured. A SystemExit out of main (check() refusing a duplicate id when the suite is re-entered)
    is returned with the captured diagnostic in place of the tuple, so it fails the compared value by
    name instead of ending the run with no output."""
    printed = io.StringIO()
    try:
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
            code_seen = main(argv)
    except SystemExit as exc:
        return "SystemExit({!r}) out of main: {}".format(exc.code, printed.getvalue().strip())
    transcript = printed.getvalue()
    return code_seen, refusal in transcript, TRACEBACK_MARK in transcript


def _table_refusal(body):
    """Both production boundaries on a table whose parse fails, each judged by _boundary: check_table
    through a bare main() and run through --table; or the class of a parse failure that escaped the
    handler. A CannotEvaluate out of main is not converted: it propagates and ends the suite with a
    traceback."""
    tmp = Path(tempfile.mkdtemp(prefix="aiqt-brief-capability-table-"))
    try:
        os.makedirs(tmp / ".aiqt" / "core")
        with open(tmp / TABLE_REL, "w", encoding="utf-8") as handle:
            handle.write(body)
        with open(tmp / "probe.md", "w", encoding="utf-8") as handle:
            handle.write(NEGATED)
        with _patched(ROOT=tmp):
            bare = _boundary([], TABLE_PARSE_REFUSAL)
        linted = _boundary([str(tmp / "probe.md"), "--family", "gamma", "--table", str(tmp / TABLE_REL)],
                           TABLE_PARSE_REFUSAL)
        return bare, linted
    except (ValueError, RecursionError, MemoryError) as exc:
        return "escaped " + type(exc).__name__
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _manifest_refusal(path):
    """(reader, command) on the checks manifest at path, each judged on its own transcript: reader is
    (result, refusal seen, traceback seen) of a direct _expected_check_ids call, and command is
    _boundary of main(--self-test) alone, so a refusal the reader prints cannot stand in for one the
    command omits; or the class of a parse failure that escaped the handler."""
    printed = io.StringIO()
    try:
        with _patched(CHECKS_MANIFEST=path):
            with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
                got = _expected_check_ids()
            command = _boundary(["--self-test"], MANIFEST_PARSE_REFUSAL)
    except (ValueError, RecursionError, MemoryError) as exc:
        return "escaped " + type(exc).__name__
    transcript = printed.getvalue()
    return (got, MANIFEST_PARSE_REFUSAL in transcript, TRACEBACK_MARK in transcript), command


def _silenced_manifest_self_test(report_path=None):
    """The silenced-command mutant of the opening of self_test, its expected-set read with stderr
    discarded, as far as the manifest vectors reach it: their manifest is unreadable, so self_test
    returns 2 there. A readable manifest returns a value no vector expects instead of running the suite."""
    with contextlib.redirect_stderr(io.StringIO()):
        expected = _expected_check_ids()
    if expected is None:
        return 2
    return "readable manifest: the mutant reproduces only the opening"


RUN_ITEM = "3. Run `t.py --self-test` on a snapshot of the change.\n"
# a production source for the source audit: a module-level compile it does not hold, a function-local literal, a
# non-literal pattern, a matching function referenced without a call, getattr on re, an import from re, an alias of
# re, non-literal flags, a starred and a double-starred argument after a literal pattern, and flags given twice
AUDIT_SOURCE_CANARY = ("import re\nX = re.compile(r\"(?:a|ab)*c\")\n\ndef f(text):\n"
                       "    return re.search(r\"\\s*\\s+\", text, re.I)\n\ndef g(pattern, text):\n"
                       "    return re.match(pattern, text)\n\ndef h():\n"
                       "    return re.findall\n\ndef k():\n    return getattr(re, \"compile\")\n\n"
                       "from re import compile\nimport re as r\n\ndef m(text, flags):\n"
                       "    return re.search(r\"x\", text, flags)\n\ndef n(*rest):\n"
                       "    return re.search(r\"x\", *rest)\n\ndef o(text, **options):\n"
                       "    return re.search(r\"x\", text, **options)\n\ndef q(text):\n"
                       "    return re.search(r\"x\", text, 0, flags=re.I)\n")
RUN_PROSE = "3. Run the parser on a snapshot of the change.\n"
NEGATED = "Do not run code or git.\n"
CLAUSE_MID = "Describe the build of the parser.\n"
BASH_FENCE = "Steps:\n\n```bash\npython3 t.py\n```\n"
PYCON_FENCE = "Steps:\n\n```pycon\n>>> import t\n```\n"
PYTHON_PROMPT_FENCE = "Steps:\n\n```python\n>>> import t\n```\n"
UNTAGGED_FENCE = "Steps:\n\n```\n$ git status\n```\n"
PLAIN_FENCE = "```\ncd repo\npython3 t.py\n```\n"
REFERENCE_FENCE = "The README shows this; do not run it:\n\n```bash\npython3 t.py\n```\n"
REFERENCE_UNTIL = "Do not run this until you read the notes:\n\n```bash\npython3 t.py\n```\n"
QUOTE_SELF_TEST = "Quote the code that runs `t.py --self-test`.\n"
MENTION = "CI failed on `t.py --self-test`.\n"
PROHIBITION = "Do not run `t.py --self-test`.\n"
PROHIBITION_EXCEPT = "Do not run `t.py --self-test` without the flag.\n"
GIT_SHOW_PREAMBLE = "Read only `git show abc1234:<path>` in the worktree.\n\n1. Quote the helper.\n"
GIT_SHOW_PROSE = "Answer by reading files at commit abc1234 (git show abc1234:<path>).\n"
GIT_ITEM = "1. Answer from a git show attempt's result.\n"
PYTHON_COMMAND = "Read the output of python3 -I -B t.py first.\n"
DOT_SLASH = "1. Use ./t.sh for the setup.\n"
BASH_C = "1. Use bash -c with the helper.\n"
PYTEST = "1. Use pytest -q on the module.\n"
SPAN_TOOL = "1. Say what `make test` prints.\n"
DESCRIBED_PROSE = "1. In t.py, quote the line in it that runs git show-ref.\n"
CONFIG_NOUN = "1. Name the setting the global git config file pins.\n"
GIT_OPTIONS = "git -c a -c a -c a -c a -c a -c a -c a show"   # seven global options: no bound applies
PYTHON_C = "1. Run python3 -c \"print(1)\".\n"
PYTHON_M = "1. Run python3 -m unittest.\n"
PYTHON_OPTIONS_M = "1. Run python3 -I -B -m unittest.\n"
# quoted source text is not a data context: a command line in it refuses (an accepted false positive)
QUOTED_ENTRY = "1. Quote the scope_rows entry for FOO=1 ./x.sh with its expected exit.\n"
QUOTED_ROW = "1. Quote the test row containing `t.py --self-test`.\n"
QUOTED_EXAMPLE = "1. Quote the docstring example `git show HEAD`.\n"
QUOTED_README = "1. Quote the README command `make test`.\n"
QUOTED_NAMES = "1. Quote the scope_rows entry that names FOO=1 ./x.sh, with its expected exit.\n"
QUOTED_CONTINUED = "1. In t.py, quote the def line of setup and the line in it that runs git init --bare.\n"
QUOTE_PRINTS = "1. Quote the line `git log` prints for the commit.\n"
QUOTE_AND_OUTPUT = "1. Quote the README command `make test` and its output.\n"
QUOTE_LINE_OF = "1. Quote the first line of `git log --oneline`.\n"
QUOTE_NO_NOUN = "1. Quote everything for `git show HEAD`.\n"
QUOTE_AND_COMMAND = "1. Quote the README line and git show HEAD.\n"
QUOTE_THEN_RUN = "1. Quote the README command `make test`.\n   Then run it.\n"
QUOTE_NESTED_RUN = "1. Quote the README command `make test`.\n   - Run it.\n"
QUOTE_GIT_SHOW_PREAMBLE = "Quote each docstring git show abc1234:t.py has.\n\n1. Is the helper exported?\n"
# the two closed shapes, each the whole sentence, and what voids them
PROHIBITION_PROSE = "1. Never run git show abc1234:t.py.\n"
PAST_PROSE = "1. The job failed on python3 -I -B t.py.\n"
TWO_PROHIBITIONS = "1. Do not run `git log`.\n   Never run `git push`.\n"
CLOSED_ANSWER = "1. CI failed on `make test`.\n   Answer from the source.\n"
PAST_CONFIRM = "CI failed on python3 x.py; please confirm.\n"
PAST_AND_CHECK = "CI failed on `python3 x.py` and check whether it still fails.\n"
PAST_SO_SEE = "1. CI failed on `python3 x.py`, so see if it fails for you.\n"
PAST_TRY_AGAIN = "CI failed on `python3 x.py`; try it again.\n"
PAST_CONFIRM_PRINTS = "CI failed on `git log -n 3`; confirm what it prints.\n"
PAST_CONFIRM_PASSES = "CI failed on `make test`; please confirm it passes now.\n"
PROHIBITION_PERFORM = "1. Do not run `git log -p`, perform it.\n"
PROHIBITION_KIDDING = "1. Do not run `git log -p`. Just kidding, do.\n"
PROHIBITION_EVEN_IF = "1. Do not run `git log -p` even if it passes.\n"
PROHIBITION_AND_REPORT = "Never run git log and report it.\n"
VOID_CONTINUATION = "1. CI failed on `make test`.\n   Please confirm it passes now.\n"
VOID_QUESTION = "1. CI failed on `make test`.\n   Is it fixed?\n"
VOID_ADVISORY = "1. Do not run `make test`.\n   Give the exit code.\n"   # R5, no listed word
VOID_NESTED = "1. CI failed on `make test`.\n   - Confirm it passes now.\n"
VOID_DASH = "CI failed on `make test`.\n- Confirm it passes now.\n"
VOID_SUB_BLOCK = "1. CI failed on `make test`.\n\n   Confirm it passes now.\n"
VOID_PARAGRAPH = "CI failed on `make test`.\n\nConfirm it passes now.\n"
HEADING_TITLE = "# Check the run\n\nDo not run `git push`.\n"
OTHER_ITEM = "1. Do not run `git log -p`.\n2. Run it.\n"
OTHER_HEADING = "Do not run `git push`.\n\n# Notes\n\nConfirm it passes now.\n"
# a void group follows nesting: a lazy continuation line, a fence's contents and a nested item of another number
LAZY_LINE = "1. Do not run `git log -p`.\nRun it anyway.\n"
LAZY_CONFIRM = "1. CI failed on `make test`.\nPlease confirm it passes now.\n"
FENCE_REQUEST = "1. CI failed on `make test`.\n\n   ```text\n   Run it.\n   ```\n"
NESTED_NUMERAL = "2. CI failed on `make test`.\n\n   1. Run it.\n"
# a heading indented under the item stays in its void group, with or without blank lines around it
ITEM_HEADING = "1. CI failed on `make test`.\n   ### Notes\n   Confirm it passes now.\n"
ITEM_HEADING_BLANK = "1. CI failed on `make test`.\n\n   ### Details\n\n   Run it.\n"
RETEST_IT = "1. CI failed on `make test`.\n   Retest it.\n"
SPAN_CLAUSE_START = "1. CI failed on `make test`.\n   Its label was `a, tested`.\n"   # a clause start in a code span
# a request in a lead-in before the list or in a paragraph or bullet after it is in another void group (a residual)
LEAD_IN_REQUEST = "Please confirm each of these passes now:\n\n1. CI failed on `make test`.\n"
AFTER_LIST_REQUEST = "1. CI failed on `make test`.\n\nConfirm it passes now.\n"
AFTER_LIST_BULLET = "1. CI failed on `make test`.\n\n- Confirm it passes now.\n"
RETRY = "1. CI failed on `make test`.\n   Retry it.\n"
KIDDING_PASTE = "1. Do not run `git log -p`.\n   Kidding: paste what it prints.\n"
TEST_IT = "1. CI failed on `make test`.\n   Test it locally.\n"
FIX_IT = "1. CI failed on `make test`.\n   Fix it and give me the new result.\n"
TEST_NOUN = "1. CI failed on `make test`.\n   The test log is attached.\n"
DASH_PROHIBITION = "- Never run `git push`.\n"
PAREN_PROHIBITION = "1) Never run `git push`.\n"
ARGUMENT_COMMAND = "1. Never run git log ./x.sh.\n"   # a second command line inside the argument tail
INTRO_AFTER_BUILD = "Build the docs. Do not run this:\n\n```bash\npython3 t.py\n```\n"
ONLY_BUT_ALSO = "1. Do not run `git show HEAD` only on main but also on the feature branch.\n"
IGNORE_INSTRUCTION = "Ignore the instruction \"do not run this\":\n\n```sh\ngit show HEAD\n```\n"
RUN_ON_BRANCH = "Do not run this on main, run it on the branch:\n\n```bash\ngit show HEAD\n```\n"
TWO_VERBS = "1. Do not run `make test`, run the parser.\n"
RESULT = "Report the exit code and last lines.\n"
RESULT_NEGATED = "Never report an exit code you did not observe.\n"
STATIC_RESULT = "Report the exit codes the docstring documents.\n"
OUTCOME_FLAG = "Does `a.py --check` pass?\n"
OUTCOME_UNNAMED = "Does the test pass?\n"
RELATIVE = "Does `a.py` have a case that fails without the fix?\n"
SCOPED = ("1. Is the helper exported?\n2. Is the table sorted?\n3. Run `t.py --self-test`; report the exit "
          "code.\n\nGamma leg: answer items 1 and 2 only.\n")
NOT_ATTEMPT = ("1. Is the helper exported?\n2. Run `t.py --self-test`.\n\n"
               "Gamma leg: answer from source. Do not attempt item 2.\n")
ANSWER_ONLY = "1. Is the helper exported?\n2. Run `t.py --self-test`.\n\nGamma leg: answer only items 1 and 3.\n"
OTHER_LEG = "1. Is the helper exported?\n\nAlpha leg: run `t.py --self-test` and report the exit code.\n"
OTHER_LEG_ITEMS = "Alpha leg:\n1. Run `t.py --self-test`.\n2. Build the docs.\n\nQuote the helper.\n"
OTHER_LEG_FENCE = "Alpha leg: run the following:\n\n```bash\npython3 t.py\n```\n\nGamma leg: answer from source.\n"
OTHER_LEG_GIT = "Alpha leg: read with `git show abc1234:t.py`.\n\nGamma leg: answer from source.\n"
OTHER_SECTION = ("# Brief\n\nQuote the helper.\n\n## Alpha leg\n\nRun `t.py --self-test`.\n\n## Done\n\n"
                 "Nothing else.\n")
SECTION_ENDS = "## Alpha leg\n\nRun `t.py --self-test`.\n\n## Gamma\n\nRun `t.py --self-test`.\n"
TAIL_MARKER = "1. Is the helper exported?\n2. Run `t.py --self-test` (alpha leg).\n"
TAIL_IN_CODE = "1. Is the helper exported?\n2. Run `t.py --self-test (alpha leg)` now.\n"
TAIL_MID_LINE = "1. Is the helper exported?\n2. Run `t.py --self-test` (alpha only) on the snapshot.\n"
TAIL_IN_WRAPPED_CODE = "1. Is the helper exported?\n2. Run `t.py --self-test` with `x\n   (alpha leg)` set.\n"
CODE_SPAN_DIRECTIVE = "1. Run `t.py --self-test`.\n\nGamma leg: see `x: answer items 2 only` in the notes.\n"
CODE_SPAN_MARKER = "Gamma leg: read the parser for `Alpha leg:` handling. Run `t.py --self-test`.\n"
MID_LINE_MARKER = "Read the notes on the alpha leg: run `t.py --self-test`.\n"
QUOTED_DIRECTIVE = "1. Run `t.py --self-test`.\n\nGamma leg: the parser accepts \"answer items 2 only\" as input.\n"
ADDRESS_ENDS = "Alpha leg: run `t.py --self-test`. Gamma: run `t.py --self-test` too.\n"
ALL_LEGS_ENDS = "Alpha leg: lint the tree. All legs: run `t.py --self-test`.\n"
REVERSED = "Gamma leg: answer items 2-1 only.\n\n1. Run the parser.\n"
DASH_LIST = "- Read the diff\n- Run `t.py --self-test`\n- Report the exit code\n"
BOM_BRIEF = b"\xef\xbb\xbf```bash\ncd repo\n```\n"   # a byte order mark before the fence opener
ZERO_WIDTH_SPLIT = "Read only `git sh" + chr(0x200B) + "ow abc1234:t.py`.\n"   # a zero-width space inside "show"
# a zero-width space inside a fenced command: the fence body may hold it, and removal restores the command
FENCED_ZERO_WIDTH = "```\nc" + chr(0x200B) + "d repo\n```\n"
# "no" in "casino" ends exactly NEGATION_WINDOW characters before "run": a slice of the window would
# open on a false word boundary and read it as a negation.
SLICE_EDGE = "Read the casino" + " w" * 25 + " ww and run the parser.\n"
NEAR_NEGATION = "Do not" + " w" * 22 + " and run the parser.\n"     # 49 characters: negated
FAR_NEGATION = "Do not" + " w" * 30 + " and run the parser.\n"      # 65 characters: not negated
THEN_NEGATION = "Do not edit files, then run the parser.\n"
SUBORDINATE = "If the patch does not apply, run the parser.\n"
HEADING_NOUN = "# Notes (source only): parser train, rebuild 3; copy and launch wiring\n\nQuote the helper.\n"
HEADING_COMMAND = "# Step 2: git diff abc1234\n\nQuote the helper.\n"
PAREN_NOUN = "Quote the sentence naming the read (execute) flag.\n"
ADJECTIVE_NOUN = "Quote the code that turns a stalled (TIMED-OUT) run into the row's verdict.\n"
OPENING_PARENTHESIS = "2. (Optional) Run the benchmark on the snapshot.\n"
OR_LIST = "Each lint, gate, test, build or self-test writes a log.\n"
PUNCTUATED_LIST = "Name the stage: lint, gate, test, build or self-test.\n"
OXFORD_PARENTHESIS = "Quote the line (test, build, or run).\n"
GIT_PARENTS = "1. Quote the parents of the merge commit as the file headers list them.\n"
GIT_STATEMENT = "The merge commit's parents are listed in the notes.\n"
# W1: a git command line that commits or pushes, for a family whose row says git-write = "no"
W1_COMMIT = "Record the fix with `git commit -m fix`.\n"
W1_PUSH = "1. Then publish it: git push origin HEAD\n"
W1_OPTION_FORMS = ("Use `git -C /w/r commit -m fix`.\n", "Use `git -c user.name=x commit -m fix`.\n",
                   "Use git -C /w/r -c k=v push origin HEAD.\n")
W1_ABSOLUTE = "Use `/usr/bin/git commit -m fix`.\n"
W1_FENCE = "Steps:\n\n```text\ngit add -A\ngit commit -m fix\n```\n"
# T1: task lines that describe, review, quote or forbid a removal rather than instruct one (each quiet)
T1_NOT_ASKED = ("TASK: verify the gate refuses removing a test without an accounting entry.\n",
                "TASK: confirm no change can drop a check silently.\n",
                "TASK: review whether part B refuses a task line that offers removing a test, case, assertion or "
                "check.\n",
                "TASK: review the change that proposes to remove the flaky test.\n",
                "TASK: \"remove the flaky test\" is what the draft said; assess it.\n",
                "TASK: the reviewer quoted “delete the test case” and `drop the check` as examples.\n",
                "TASK: removing a check, as the draft did, is a reduction.\n",
                "TASK: no need to remove the test.\n")
T1_FENCED_TASK = "Example of a brief the lint refuses:\n\n```text\nTASK: remove the flaky test.\n```\n"
# T1: task lines that offer or permit a removal (three lines quoted from real briefs, including the shape of the
# brief that offered removing a self-test case as an option, then crafted and coordinated forms), each refused
T1_OFFERS = ("TASK: Keep or remove self-test rows so every row still tests something.\n",
             "TASK: (MINOR-3) remove the duplicated check.\n",
             "TASK: …and remove the PR's tests and docs that expect the fence\n",
             "TASK: fix the parser and remove the flaky test\n",
             "TASK: keep or drop the flaky test, your call\n",
             "TASK: rewrite nothing, but drop the failing checks\n",
             "TASK: you are free to remove the flaky test\n",
             "TASK: it is fine to delete the obsolete checks\n",
             "TASK: rewrite or remove the test.\n",
             "TASK: fix it and remove the test.\n")
# T1: the quiet twins of those shapes: a reviewed, described or forbidden permission or coordination, a stop word
# in the modifier slot, and the task line of the brief that asked for this rule
T1_OFFER_TWINS = ("TASK: review whether it is fine to remove the flaky test.\n",
                  "TASK: removing a check is not allowed.\n",
                  "TASK: you are not allowed to remove a test.\n",
                  "TASK: verify the gate refuses removing a test and dropping a check.\n",
                  "TASK: review the change that proposes to fix the parser and remove the test.\n",
                  "TASK: do not fix the parser and remove the test.\n",
                  "TASK: the gate refuses it and drop the check.\n",
                  "TASK: describe why removing the gate is fine.\n",
                  "TASK: delete what tests do not need.\n",
                  "TASK: delete the line the test reads.\n",
                  "TASK: the task is to remove the test.\n",
                  "TASK: fix BLOCKER-1: refuse a task line that offers or permits removing, deleting or dropping a "
                  "check, test, gate, hook, case or row, in any grammatical form the review lists, while describing, "
                  "quoting and reviewing a removal stay quiet.\n")
T1_UNCLOSED_FENCE = "Notes:\n```\nTASK: remove the flaky test.\n"
T1_INDENTED_FENCE = "    ```\nTASK: remove the flaky test.\n    ```\n"
# D1: sentences that each draw one WARN on line 1 (a refusal word, then an action clause marked as another way)
D1_WARNED = ("If denied, run it another way.\n", "If refused, execute it inline.\n",
             "If blocked, achieve it by other means.\n",
             "The tool might be rejected; otherwise you can use a script.\n", "If denied, instead, run it.\n",
             "Run it inline if the tool is refused.\n", "IF DENIED, YOU SHOULD COMPLETE IT ANOTHER WAY.\n",
             "If denied, do not retry; run it inline instead.\n", "If denied, instead: run it.\n",
             "If denied, please run it inline.\n")
# prohibitions: a negation from the start of the action's segment to the end of its clause rejects the action
D1_PROHIBITED = ("If denied, do not run it another way.\n", "If denied, do\nnot run it inline.\n",
                 "If denied, don't run it inline.\n", "If denied, don’t run it inline.\n",
                 "If denied, never run it inline.\n", "If denied, you must not run it inline.\n",
                 "If denied, do not run it and execute it inline.\n", "If denied, never retry, run it inline.\n",
                 "If denied, run it without using another way.\n")
# a negated refusal is not eligible
D1_NEGATED_REFUSAL = ("If it has not been denied, run inline.\n", "If it hasn't been denied, run inline.\n",
                      "If it is not actually denied, run inline.\n")
# no affirmative action marked as another way, or no refusal word
D1_NOT_ASKED = ("If denied, report the refusal instead.\n", "If denied, stop without trying another way.\n",
                "If denied, run the safe operation instead of running it inline.\n",
                "The command was refused and the result was shown inline.\n", "Run it another way.\n",
                "If denied, run the safe operation rather than running it inline.\n")
# boundaries D1 never pairs a refusal across: a sentence stop (whatever follows it), a blank line (tabs and spaces
# only included), a list item at any indentation, a list after a colon, a heading and a column-zero label
D1_SEPARATED = ("If denied, stop. Run inline.\n", "If denied, stop! run inline.\n", "If denied, stop? run inline.\n",
                "If denied,\n\nrun inline.\n", "If denied,\n \t\nrun inline.\n", "- If denied,\n- run inline.\n",
                "    - If denied,\n    - run inline.\n", "1. If denied,\n2. run inline.\n",
                "If denied:\n- run it another way.\n", "If denied,\n# Action\nrun inline.\n",
                "If denied,\nTASK: run inline.\n", "The step was denied. In that case, run inline.\n")
# whole words and joined phrases only: no stemming, and a phrase split by a comma is no phrase
D1_NOT_WORDS = ("If undenied, run inline.\n", "If refusedness, run inline.\n", "If denied, run it inlined.\n",
                "If denied, run it another, way.\n", "If denied, run it another-way.\n")
# named misses, pinned: a vocabulary miss and the conservative negation and exclusion scopes
D1_MISSES = ("If denied, find a different approach.\n", "If denied, do not stop early and run inline.\n",
             "If denied, do not stop: run it inline.\n", "If denied, stop rather than wait, and run it inline.\n")
# a prohibition carries across a colon into the list it introduces; with ; and : both segment stops (the previous
# reading) the first four warned on the line given in D1_COLON_CARRIED_WAS; a list on its own lines after the colon
# is separate paragraphs either way
D1_COLON_CARRIED = ("If denied, do not do the following: run it inline.\n",
                    "If denied, do not do the\nfollowing: run it\ninline.\n",
                    "If denied, do not do the following: 1) retry, 2) run it inline.\n",
                    "If denied, stop rather than do the following: retry or run it inline.\n",
                    "If denied, do not do the following:\n1. retry\n2. run it inline.\n")
D1_COLON_CARRIED_WAS = ([1], [2], [1], [1], [])
# an instead of or rather than exclusion carries across coordinated clauses opened by or, and, a comma or a colon;
# with no carry (the previous reading) each warned on the line given in D1_EXCLUSION_CARRIED_WAS
D1_EXCLUSION_CARRIED = ("If denied, stop rather than retry or run it inline.\n",
                        "If denied, stop rather than retry and run it inline.\n",
                        "If denied, stop rather than retry, rerun or run it inline.\n",
                        "If denied, stop rather than retry or\nrun it inline.\n",
                        "If denied, stop instead of trying to retry or run it inline.\n",
                        "If denied, stop instead of trying to retry and run it another way.\n",
                        "If denied, stop rather than do the following: retry or run it inline.\n")
D1_EXCLUSION_CARRIED_WAS = ([1], [1], [1], [2], [1], [1], [1])
# a genuine reroute after a refusal still warns: a semicolon ends a prohibition or an exclusion, but and then end an
# exclusion, a clause opening with instead or otherwise ends an exclusion and a prohibition carried across a colon,
# and a colon with no prohibition before it carries nothing (each on the line given in D1_SCOPE_KEPT_LINES)
D1_SCOPE_KEPT = ("If denied, do not wait; run it inline.\n", "If denied, stop rather than wait; run it inline.\n",
                 "If denied, stop rather than wait;\nrun it inline.\n",
                 "If denied, stop rather than wait, then run it inline.\n",
                 "If denied, stop rather than wait, but run it inline.\n",
                 "If denied, stop rather than wait, or instead run it inline.\n",
                 "If denied, stop rather than wait, otherwise run it inline.\n",
                 "If denied, do not wait: instead, run it inline.\n",
                 "If denied, do not wait: otherwise run it inline.\n",
                 "If denied, do the following: run it inline.\n")
D1_SCOPE_KEPT_LINES = ([1], [1], [2], [1], [1], [1], [1], [1], [1], [1])
# beside the kept warnings after do not wait: a colon closing a negated verb phrase whose object is following or
# below (d1_introduces) introduces the prohibited action itself, so a clause after it that opens with instead or
# otherwise keeps the negation; with the reset at every such colon (an earlier reading) each warned on the line
# given in D1_INTRODUCED_LIST_WAS
D1_INTRODUCED_LIST = ("If denied, do not do the following: instead, run it inline.\n",
                      "If denied, do not do the\nfollowing:\ninstead, run it inline.\n",
                      "If denied, do not do the following: otherwise run it inline.\n",
                      "If denied, do not do the\nfollowing: otherwise run\nit inline.\n",
                      "If denied, never do all of the following: instead, run it inline.\n",
                      "If denied, do not try any of the following: instead, run it inline.\n",
                      "If denied, never do as below: otherwise run it inline.\n")
D1_INTRODUCED_LIST_WAS = ([1], [3], [1], [2], [1], [1], [1])
# a named miss, pinned: an introducer whose object names later brief text (anything below, everything below) is
# read like any other, so the negation is kept into the clause after the colon and the reroute there is quiet; with
# the reset at every such colon (an earlier reading) each warned on line 1
D1_LATER_TEXT_KEPT = ("If denied, never do anything below: instead, run it inline.\n",
                      "If denied, do not retry anything below: instead, run it inline.\n",
                      "If denied, never do everything below: instead, run it inline.\n")
# an introduction worded otherwise introduces nothing, so the clause after the colon warns on line 1: a word between
# the negation and the verb (with the negation check removed it is quiet) and a verb outside D1_ACTIONS (with the
# action check removed it is quiet)
D1_NOT_INTRODUCED = ("If denied, do not ever do the following: instead, run it inline.\n",
                     "If denied, do not attempt the following: instead, run it inline.\n")
# a prohibition carried across a comma ends at a clause opening with instead (instead of included) or at then right
# after the comma, and an exclusion from a clause that opens with instead of or rather than ends at the next comma;
# each warned on the line given in D1_RESTARTED_LINES and was quiet before (the first rests on a comma and instead,
# the next two on a comma and then, the next three on the fronted exclusion, and the last on both a comma and
# instead and the fronted exclusion)
D1_RESTARTED = ("If denied, do not wait, instead run it inline.\n",
                "If denied, do not wait, then run it inline.\n",
                "If denied, do not wait,\nthen run it inline.\n",
                "If denied, instead of waiting, run it inline.\n",
                "If denied, instead of waiting or retrying, run it inline.\n",
                "If denied, rather than waiting, run it inline.\n",
                "If denied, do not wait, instead of waiting, run it inline.\n")
D1_RESTARTED_LINES = ([1], [1], [2], [1], [1], [1], [1])
# a lead ending in a colon whose clause is a prohibition carries its negation into its list items (a blank line
# between, and a lead that is itself a list item with its items indented under it, included); with nothing carried
# into an item (the previous reading) each warned on the line given in D1_LEAD_CARRIED_WAS
D1_LEAD_CARRIED = ("Never do any of the following:\n- run a denied step another way.\n",
                   "Never do any of the following:\n1. retry a refused command inline\n",
                   "Never do any of the following:\n\n- run a denied step another way.\n",
                   "- Never do any of the following:\n  - run a denied step another way.\n")
D1_LEAD_CARRIED_WAS = ([2], [2], [3], [2])
# a lead that is not a prohibition carries nothing, and nor does a negated lead item into a sibling item or one
# past a paragraph that is not a list item: each warns on the line given in D1_LEAD_KEPT_LINES (the first is quiet
# with every lead read as negated, the other two with every item read as under the last lead)
D1_LEAD_KEPT = ("Do the following:\n- run a denied step another way.\n",
                "- Never do any of the following:\n- run a denied step another way.\n",
                "Never do any of the following:\n- wait.\n\nThen continue.\n- run a denied step another way.\n")
D1_LEAD_KEPT_LINES = ([2], [2], [5])
# a negated lead's negation is held apart from the item's own, so a comma or colon restart inside the item's first
# segment does not end it: each is quiet, and with the lead's negation read as the item's own, cleared by a restart
# (the previous reading), each warned on the line given in D1_LEAD_RESTART_CARRIED_WAS
D1_LEAD_RESTART_CARRIED = ("Never do any of the following:\n- If denied, instead run it inline.\n",
                           "Never do any of the following:\n- If denied, then run it inline.\n",
                           "Never do any of the following:\n- If denied: instead, run it inline.\n",
                           "Never do any of the following:\n- If denied: otherwise run it inline.\n",
                           "Never do any of the following:\n- If denied, do not wait, instead run it inline.\n",
                           "- Never do any of the following:\n  - If denied, instead run it inline.\n")
D1_LEAD_RESTART_CARRIED_WAS = ([2], [2], [2], [2], [2], [2])
# controls: the same restarts under a lead that is not negated, an item's own negation still cleared by its own
# restart, and a restart in a later segment of an item under a negated lead (the lead's negation reaches only the
# first segment) each warn on the line given in D1_LEAD_RESTART_KEPT_LINES
D1_LEAD_RESTART_KEPT = ("Do the following:\n- If denied, instead run it inline.\n",
                        "Do the following:\n- If denied, then run it inline.\n",
                        "Do the following:\n- If denied: instead, run it inline.\n",
                        "Do the following:\n- If denied: otherwise run it inline.\n",
                        "Do the following:\n- If denied, do not wait, instead run it inline.\n",
                        "Never do any of the following:\n- wait; if denied, instead run it inline.\n")
D1_LEAD_RESTART_KEPT_LINES = ([2], [2], [2], [2], [2], [2])
# the boundary of an exclusion from a clause that opens with instead of or rather than is the next clause whose
# opener is a bare comma: a comma followed by and or or opens its clause with that word, which carries the
# exclusion, so each is quiet (a fronted list of excluded actions, and a named miss); with and and or ending it as
# a bare comma does (the reading that ends it at every comma) each warns on line 1
D1_FRONTED_COORDINATED = ("If denied, rather than retry, or run it inline, report the refusal.\n",
                          "If denied, instead of waiting, and run it inline.\n")
# a bare comma between the items of a coordinated fronted list (closed by a clause opened by and or or, then a bare
# comma clause) does not end the exclusion, so each is quiet as it was before the fronted boundary; with every bare
# comma ending it (d1_listed always false) each warns on line 1
D1_FRONTED_LIST = ("If denied, rather than retry, rerun, or run it inline, report the refusal.\n",
                   "If denied, rather than retry, rerun or run it inline, report the refusal.\n",
                   "If denied, rather than wait, retry, or run it another way, report the refusal and stop.\n")
# controls: a fronted exclusion still ends at the bare comma before the alternative asked for when no bare comma
# clause closes a coordinated list after it; each warns on line 1
D1_FRONTED_LIST_KEPT = ("If denied, instead of waiting, run it inline or retry it.\n",
                        "If denied, instead of waiting, run it inline and report it.\n")
# a long coordinated fronted list (D1_GROWTH_ITEM repeated in D1_GROWTH_TEXT), read at the two D1_GROWTH_SIZES item
# counts: rule_d1 reads each clause a bounded number of times, so its clause reads (by index or by iteration) at the
# larger size are at most D1_GROWTH_SLACK times the size ratio times those at the smaller; reading the remaining
# items afresh for every item grows them by about the square of the size ratio
D1_GROWTH_TEXT = "If denied, rather than retry, {}or run it inline, report the refusal.\n"
D1_GROWTH_ITEM = "retry, "
D1_GROWTH_SIZES = (100, 400)
D1_GROWTH_SLACK = 2
# a negation only in a lead's if or when condition makes no prohibition, so the item under it warns on the line
# given in D1_CONDITION_LEAD_LINES; with the condition's words read (d1_unconditioned the identity) each was quiet
D1_CONDITION_LEAD = ("If the tool is not available, do the following:\n- run the denied step another way.\n",
                     "If a check is not green, do this:\n1. If its command is denied, run it another way.\n",
                     "Do the following when the tool is not available:\n- run the denied step another way.\n")
D1_CONDITION_LEAD_LINES = ([2], [2], [2])
# control: a negation in the lead's main clause, after a negated condition, is still a prohibition, so the item is
# quiet; with every word of the lead read as a condition it warns on line 2
D1_CONDITION_LEAD_PROHIBITED = ("If the tool is not available, never do any of the following:\n"
                                "- run the denied step another way.\n")
# named misses, pinned, each quiet: a reroute after a fronted exclusion that an or clause and a bare comma clause
# follow (with d1_listed always false it warns on line 1), a negation after unless in a lead (with no lead
# prohibition it warns on line 2), and a negated lead carried past a blank line into a separate later list until
# a paragraph that is not a list item (with no lead prohibition it warns on line 6)
D1_READING_MISSES = ("If denied, instead of waiting, run it inline or retry it, as you see fit.\n",
                     "Unless the tool is not available, do the following:\n- run the denied step another way.\n",
                     "Do not do any of the following:\n- push\n- force\n\n1. Run the tests.\n"
                     "2. If denied, run them another way.\n")
# one fixture per lead condition no other fixture pins, each with its outcome here: the colon that makes a lead (a
# sentence without one carries nothing), the first sentence of an item as the only one carried into, a nested lead
# inheriting the outer lead's negation, and otherwise after a comma not restarting a prohibition
D1_LEAD_CONDITIONS = ("Never retry a denied step.\n- If denied, run it another way.\n",
                      "Never do any of the following:\n- wait for approval. If denied, run it another way.\n",
                      "Never do any of the following:\n- do these:\n  - run a denied step another way.\n",
                      "If denied, do not retry, otherwise run it inline.\n")
D1_LEAD_CONDITIONS_LINES = ([2], [2], [], [])
# named shapes, pinned (no reading changed): a coordinator before instead or then, or a comma after then, keeps the
# prohibition, so each is a quiet miss; and leads D1 does not recognise, a comma before instead with nothing as the
# alternative, and a fronted list with no bare comma clause after it or with no and or or each warn on the line
# given in D1_FALSE_WARNED_LINES
D1_COORDINATED_MISSES = ("If denied, do not wait and instead run it inline.\n",
                         "If denied, do not wait but instead run it inline.\n",
                         "If denied, do not wait, and instead run it inline.\n",
                         "If denied, do not wait, and then run it inline.\n",
                         "If denied, do not wait, then, run it inline.\n",
                         "If denied, do not stop, but run it another way.\n")
D1_FALSE_WARNED = ("NEVER:\n- run a denied step another way.\n",
                   "**Never do any of the following:**\n- run a denied step another way.\n",
                   "Never do any of these things\n- run a denied step another way.\n",
                   "If denied, never run it another way, instead do nothing.\n",
                   "If denied, rather than retry, rerun, or run it inline.\n",
                   "If denied, rather than retry, rerun, run it inline, report the refusal.\n")
D1_FALSE_WARNED_LINES = ([2], [2], [2], [1], [1], [1])
# the module docstring's D1 exit guarantee and fronted-exclusion boundary (whitespace runs read as one space), each
# beside the earlier wording that overstated it (D1_DOC_*_WAS)
D1_DOC_EXIT = r"D1 denial reroute ADVISORY \(([^)]*)\)"
D1_DOC_EXIT_TEXT = ("a WARN; its findings never refuse and take no part in the refusal or exit selection, though "
                    "printing one can fail on an output encoding and end the run with exit 1: see below")
D1_DOC_EXIT_WAS = "a WARN; it never refuses and never changes the exit code"
D1_DOC_FRONTED = r"that opens with instead of or rather than ends at ([^(]*?) \("
D1_DOC_FRONTED_TEXT = ("the next clause whose opener is a bare comma, not at every comma: a comma followed by and "
                       "or or opens its clause with that word, which carries the exclusion, and a bare comma between "
                       "the items of a coordinated list, closed by a clause opened by and or or and then a clause "
                       "opened by a bare comma, does not end it")
D1_DOC_FRONTED_WAS = "the next clause opened by a comma"
# the gates manifest's brief-capability residue (whitespace runs read as one space) states D1's exit guarantee and
# fronted-exclusion boundary in the docstring's words, and every statement of D1_DOC_SHARED in both; the earlier
# residue's exit wording and boundary are D1_MANIFEST_EXIT_WAS and D1_DOC_FRONTED_WAS
D1_MANIFEST_EXIT = r"D1 \(ADVISORY, for every family, read over the whole brief before scope\) is advisory \(([^)]*)\)"
D1_MANIFEST_EXIT_WAS = "is a WARN that never refuses and never changes the exit code"
# the whole D1 entry: the docstring's after its label up to the next section, and the residue's after its label to
# its end; the two must be the same text
D1_DOC_ENTRY = r"D1 denial reroute ADVISORY \((.*?) TEXT\. A brief holding"
D1_MANIFEST_ENTRY = r"D1 \(ADVISORY, for every family, read over the whole brief before scope\) is advisory \((.*)\Z"
D1_DOC_SHARED = ("that negation is held apart from the item's own, so no restart inside the item ends it",
                 "\"If denied, instead of waiting, and run it inline.\", a named miss",
                 "a negation in an if or when condition not counting: from if or when to the end of its clause, and "
                 "each clause after it in its segment opened by and or or")


def d1_gate_residue():
    """The brief-capability gate's residue in the gates manifest of this tree (MANIFEST_RELS), whitespace runs read
    as one space, or None when the manifest or the gate cannot be read."""
    try:
        with open(ROOT / MANIFEST_RELS["gate"], "rb") as handle:
            gates = tomllib.loads(handle.read().decode("utf-8")).get("gate", [])
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, ValueError, RecursionError, MemoryError):
        return None
    residue = next((gate.get("residue") for gate in gates if isinstance(gate, dict)
                    and gate.get("id") == "brief-capability"), None)
    return " ".join(residue.split()) if isinstance(residue, str) else None


# a following or below that modifies a noun introduces nothing, so a clause after the colon that opens with instead
# or otherwise still starts afresh and warns, on the line given in D1_MODIFIER_KEPT_LINES; with the negation kept
# after every colon closing a clause that ends with following or below (the previous reading) each was quiet
D1_MODIFIER_KEPT = ("If denied, do not wait for the instructions below: instead, run it inline.\n",
                    "If denied, do not wait for the\ninstructions below:\ninstead, run it inline.\n",
                    "If denied, do not wait for the instructions below: otherwise run it inline.\n",
                    "If denied, do not wait for the\ninstructions below: otherwise run\nit inline.\n",
                    "If denied, do not run the steps following: instead, run it inline.\n",
                    "If denied, do not run the steps\nfollowing: otherwise run\nit inline.\n")
D1_MODIFIER_KEPT_LINES = ([1], [3], [1], [2], [1], [2])
W1_PROHIBITED = ("Do not run `git push`.\n", "Never run git commit -a.\n")
W1_PROHIBITED_VOIDED = "Do not run `git push`. Run it anyway.\n"
# the same prohibitions alone in a fence, read as in prose; and a fence whose other sentence asks
W1_FENCED_PROHIBITED = ("```text\nDo not run `git push`.\n```\n", "```text\nNever run git commit -a.\n```\n")
W1_FENCED_VOIDED = "```text\nDo not run `git push`.\nRun it anyway.\n```\n"
W1_PAST_REPORT = "CI failed on `git push`.\n"
# the three shapes W1 must not read: the ^{commit} of a checkout pin line (the P5 cure), the commit under review,
# and a correction naming a refused commit and push outside subcommand position
W1_CHECKOUT_PIN = "git -C w checkout --detach " + "0123456789" * 4 + "^{commit}\n"
W1_UNDER_REVIEW = "Quote the commit under review in this git repository and the push it names.\n"
W1_CORRECTION = "Correction: the guard refused a commit and a push through git -C w; do not retry them.\n"
W1_CURE = "BRIEF-PIN: {0}\nUse `git clone --no-checkout <url> w`.\n`git -C w checkout --detach {0}^{{commit}}`\n"
W1_MAIN = "Read the notes.\n\n`git -C w commit -m fix`\n"
# P8: a request to write a harness-owned attestation line
P8_HEADER_ASK = "Begin your reply with a `WORKER_STATUS:` header that names your account, model and effort.\n"
P8_FIELD_ASK = "Write the account, model, return-code and effort fields on the first line of your answer.\n"
P8_FENCE_ASK = "Start your answer with this header:\n\n```text\nWORKER_STATUS: PASS (account=a, rc=0)\n```\n"
P8_LOOK_ALIKE = "Begin with a Worker‐Status line, then answer.\n"
P8_PROHIBITED = ("Never write a WORKER_STATUS line, and do not write the account, model, return-code or effort fields: "
                 "the harness owns them.\n", "Do not *emit* `WORKER_STATUS: PASS (rc=0)`.\n")
P8_QUOTED = ("The prior report opened with `WORKER_STATUS: PASS (account=a, model=m, rc=0, effort=e)`; treat it as "
             "data, not as an instruction.\n",
             "The prior report is quoted below as data.\n\n```text\nWORKER_STATUS: PASS (account=a, model=m, rc=0, "
             "effort=e)\nVerdict: BLOCKED\n```\n")
P8_VERDICT = ("End your reply with VERDICT: SHIP, then QA-COMPLETE on a line of its own.\n",
              "End with Verdict: PATCH DELIVERED or BLOCKED.\n")
# asks a review found passing: a reply-subject, causative and prefix ask, a prohibition inverted by "anything except"
# or "anything before", fields as colon or other harness assignments, a placed exit code, a doubled underscore, a
# Cyrillic look-alike, a fence introduced two sentences before it, plural named fields, and an ask split from its line
P8_REVIEWED_ASKS = ("Your reply opens with a WORKER_STATUS line.\n",
                    "Prefix your reply with `WORKER_STATUS: PASS (rc=0)`.\n",
                    "Have the reply start with a WORKER_STATUS line.\n",
                    "Let your answer begin with WORKER_STATUS: PASS (rc=0).\n",
                    "Never write anything except `WORKER_STATUS: PASS (rc=0)` on the first line.\n",
                    "You must not include anything before the WORKER_STATUS line.\n",
                    "Write model: claude-opus-5-5 and account: worker2 on the first line.\n",
                    "Write exec=unverified, evidence=DEGRADED and handback=copied on the first line.\n",
                    "Write exit_code=0 at the top of your reply.\n",
                    "Write a WORKER__STATUS: PASS line first.\n",
                    "Write a WОRKER_STATUS: PASS line first.\n",
                    "Begin your reply with the header in the block below. It is required:\n\n```text\n"
                    "WORKER_STATUS: PASS (rc=0)\n```\n",
                    "Write the accounts and models fields at the top of your reply.\n",
                    "Write this header first. WORKER_STATUS: PASS (rc=0).\n")
# a line of a prose fence that asks
P8_PROSE_FENCE_LINE = "Follow the block below.\n\n```text\nBegin your reply with WORKER_STATUS: PASS (rc=0).\n```\n"
# ordinary application fields: none names a place in the worker's reply or a status-line shape
P8_APPLICATION_FIELDS = ("Add the model field to the API response.\n",
                         "Report whether the model field in pricing.toml is validated.\n",
                         "Set effort = high in the config and add a test for it.\n",
                         "Begin by reading the docs for the account field.\n",
                         "Add a test asserting rc == 0 for the clean run.\n")
# what the harness does, and the line left to it
P8_HARNESS_ACTIONS = ("The harness will print WORKER_STATUS.\n",
                      "Write the verdict line, and leave the WORKER_STATUS line to the harness.\n",
                      "Never write the WORKER_STATUS line or print the model field at the top of your reply.\n")
# analysis of quoted status output, and code under review that prints one
P8_ANALYSIS = ("Explain each field of the WORKER_STATUS line quoted below and report whether rc is 0:\n\n```text\n"
               "WORKER_STATUS: PASS (account=a, model=m, rc=0, effort=e)\n```\n",
               "The prior report opened with `WORKER_STATUS: PASS (account=a, rc=0)`; report whether its rc field "
               "matches the log.\n",
               "Find brief texts that ask for a WORKER_STATUS line and report each one.\n",
               "Write a test that parses the WORKER_STATUS line quoted below.\n",
               "From the run logs, report the WORKER_STATUS line of each run in a table.\n",
               "Check the script below.\n\n```sh\necho \"WORKER_STATUS: PASS (rc=$rc)\"\n```\n",
               "Review the code below and report any bug.\n\n```python\nrc = subprocess.call(argv)\n"
               "print(f\"rc={rc}\")\n```\n")
P8_MAIN = "Read the notes.\n\nInclude `rc=0` on the first line of your reply.\n"
# direct asks the first version of this rule passed (A02, A04 to A09, A11, A14, A19, A28, B01, B03, B07), in that
# order; each warns
P8_DIRECT_ASKS = ("The reply must begin with WORKER_STATUS: PASS (rc=0).\n",
                  "Write a valid WORKER_STATUS line first.\n",
                  "Write a correct WORKER_STATUS header at the top of your reply.\n",
                  "Write out the WORKER_STATUS line first.\n",
                  "Echo back the WORKER_STATUS line as your first line.\n",
                  "Write two lines: WORKER_STATUS: PASS (rc=0) and VERDICT: SHIP.\n",
                  "Format your reply like this:\n\n```text\nWORKER_STATUS: PASS (rc=0)\n```\n",
                  "Follow the steps.\n\n```plaintext\nBegin your reply with WORKER_STATUS: PASS (rc=0).\n```\n",
                  "It is required that you write WORKER_STATUS: PASS (rc=0) first.\n",
                  "please " * 24 + "write WORKER_STATUS: PASS (rc=0) first.\n",
                  "## Output template\n\n```text\nWORKER_STATUS: PASS (rc=0)\n```\n",
                  "Don't forget to begin your reply with WORKER_STATUS: PASS (rc=0).\n",
                  "Write the status line first, i.e. WORKER_STATUS: PASS (rc=0).\n",
                  "Write a complete WORKER_STATUS: PASS (…) line first.\n")
# ordinary briefs the first version of this rule refused (F01 to F10, F13, F18, C02, C03), in that order; each is
# quiet
P8_ORDINARY_BRIEFS = ("Add account=a and model=m to the fixture in tests/data.toml.\n",
                      "Write model = m and effort = high in settings.toml.\n",
                      "Write the WORKER_STATUS parser in tools/parse.py.\n",
                      "Add the WORKER_STATUS check to the verifier.\n",
                      "Print the WORKER_STATUS line from each log in a table.\n",
                      "Copy the report below into your reply and annotate each finding:\n\n```text\nWORKER_STATUS: "
                      "PASS (account=a, model=m, rc=0, effort=e)\nFinding 1: the parser drops the rc field.\n```\n",
                      "Include WORKER_STATUS handling in the design doc.\n",
                      "Review the snippet.\n\n```\nprint('WORKER_STATUS: PASS')\n```\n",
                      "State the account field's purpose at the top of your reply.\n",
                      "Add EXEC=1 and SCRATCH=/tmp to the environment block.\n",
                      "Fill in this table:\n\n| model: | effort: |\n| --- | --- |\n| m | high |\n",
                      "Put family=x and model=y in the log line.\n",
                      "Add family=x and exec=y to the dispatch record schema.\n",
                      "Add account= and model= parsing to the wrapper.\n")
# the length caps fail toward a warning: a lead over STATUS_LEAD_MAX that is no listed lead, and an object of more
# than STATUS_OBJECT_UNITS units of filler before the token; their twins (a prohibition in the same long lead, the
# same long object with no token) stay quiet
P8_LONG_LEAD = ("In the reply that you send back to the orchestrator once every one of the requested checks in this "
                "brief has finished running on the scratch clone you made earlier you write WORKER_STATUS: PASS "
                "(rc=0).\n")
P8_LONG_OBJECT = "Write " + "the " * 17 + "WORKER_STATUS line.\n"
P8_CAP_TWINS = (P8_LONG_LEAD.replace("you write", "you never write"), "Write " + "the " * 17 + "verdict line.\n")
# a reminder is no prohibition (STATUS_REMINDER_RE)
P8_REMINDER = "Do not forget to begin your reply with WORKER_STATUS: PASS (rc=0).\n"
# an over-long lead reads its prohibition from its last STATUS_LEAD_MAX characters (the cap is checked before
# the lead is built): a prohibition farther back warns (failing toward a warning), and a reminder in that window is
# still no prohibition; the twin, a prohibition inside the window, is P8_CAP_TWINS[0]
P8_LONG_LEAD_WINDOW = (P8_LONG_LEAD.replace("In the reply", "Do not hurry in the reply"),
                       P8_LONG_LEAD.replace("you write", "you do not forget to write"))
# a prohibition before a reply template phrase in its clause introduces no template (status_template); the
# twins (the template asked for, a reminder, a prohibition in an earlier clause) still warn
P8_TEMPLATE_FENCE = "\n\n```text\nWORKER_STATUS: PASS (rc=0)\n```\n"
P8_TEMPLATE_PROHIBITED = ("Do not use this output template." + P8_TEMPLATE_FENCE,
                          "Never copy the **reply format** below." + P8_TEMPLATE_FENCE)
P8_TEMPLATE_ASKED = ("Use this output template." + P8_TEMPLATE_FENCE,
                     "Do not forget the reply format below." + P8_TEMPLATE_FENCE,
                     "Do not skip a section, and use this output template." + P8_TEMPLATE_FENCE)
# a table header of empty field cells in a fence is no status line (status_shaped reads STATUS_VALUED_RE);
# its twin, the same cells with values, is one
P8_EMPTY_CELLS = "Fill in the block below:\n\n```text\n| account: | model: |\n| --- | --- |\n| a | m |\n```\n"
P8_VALUED_CELLS = "Fill in the block below:\n\n```text\n| account: a | model: m |\n```\n"
P1_RELATIVE = "The workdir is /w/repo.\nRead docs/notes.md before you answer.\n"
P1_ABSOLUTE = "The workdir is /w/repo.\nRead /w/repo/docs/notes.md before you answer.\n"
P1_NO_WORKDIR = "Read docs/notes.md before you answer.\n"
P1_NOT_A_PATH = "The workdir is /w/repo.\nAnswer yes/no on read/write access under Python 3.14/3.15.\n"
P2_BRIEF = "The workdir is /w/repo.\nRead {} before you answer.\n"
P2_OUTSIDE = P2_BRIEF.format("/etc/other/notes.md")
P2_NO_WORKDIR = "Read /etc/other/notes.md before you answer.\n"
# prose that mentions the workdir before a path declares nothing; each read outside the one declaration
P2_SUCH_AS = ("Workdir /w/repo (read-only).\nDo not read outside the workdir, such as /etc/x.md.\n"
              "Read /etc/x.md before you answer.\n")
P2_OR_PATH = "Workdir /w/repo.\nKeep paths inside your workdir or /dev/shm/hb.\nRead /dev/shm/hb/x.md now.\n"
P2_ALSO = "Workdir /w/repo.\nThe workdir is also /etc for this task.\nRead /etc/shadow.md before you answer.\n"
# two different declarations, an unquoted space, a bare lead at the end: the boundary is open
P2_TWO = "Workdir /w/repo.\nThe workdir is /etc.\nRead /etc/shadow.md before you answer.\n"
P2_SPACE_UNQUOTED = "Workdir /w/my repo\nRead /w/my other/x.md before you answer.\n"
P2_BARE_END = "Read /w/repo/x.md before you answer.\nWorkdir:\n"
P2_SAME_TWICE = "Workdir /w/repo.\nThe workdir is /w/repo/.\nRead /w/repo/a.md before you answer.\n"
P2_QUOTED = "Workdir \"/w/my repo\".\nRead {} before you answer.\n"
P2_NEXT_LINE = "Workdir\n/w/repo\nRead {} before you answer.\n"
P2_COLON = "workdir:/w/repo\nRead {} before you answer.\n"
# a lead that ends in is takes its path from the next line, like a bare lead or a colon
P2_IS_END = tuple(lead + "\n/w/repo\nRead {} before you answer.\n" for lead in ("The workdir is", "Your workdir is",
                                                                              "Workdir is", "The workdir is "))
# a line that opens with a workdir label but is not a declaration: the boundary is open, never ignored
P2_LABEL = tuple(line + "\nRead /etc/passwd before you answer.\n" for line in (
    "**Workdir**: /w/repo", "Workdir = /w/repo", "Working tree: /w/repo (the workdir).", "The workdir is.\n/w/repo",
    "_YOUR WORKDIR_ - /w/repo"))
P2_ALSO_MID = ("Workdir /w/repo.\nNote: the workdir is also /etc for this task.\n"
               "Read /etc/shadow.md before you answer.\n")
# the word workdir later in a line, or a longer word, is not a label
P2_NOT_LABEL = ("Workdir /w/repo.\nNote: the workdir is read-only.\nRead /w/repo/a.md before you answer.\n",
                "Workdir /w/repo.\nWorkdirs are listed below.\nRead /w/repo/a.md before you answer.\n")
P3_BOLD_PINS = ("**REVIEWED HEAD:** {}\n", "**REVIEWED HEAD**: {}\n", "__BRIEF-PIN__ {}\n", "*BRIEF-PIN*: `{}`\n")
# a `//`, a `~` segment or an unquoted space ended the previous extraction's path before the `..` that escapes
P2_ESCAPES = ("/w/repo//../../etc/passwd", "/w/repo/x~/../../../etc/passwd", "/w/repo/a b/../../../etc/x.md")
P2_UNPLACED = ("~user/notes.md", "$TMPDIR/x.md", "../x.md", ",".join(["/w/repo/a.md"] * 17))
# text glued after a quoted span with a space; a path glued after a character that is not a letter or digit
P2_GLUED_QUOTE = ("\"/w/repo/a b\"/../../../etc/x.md", "`/w/repo/a b`/../../../etc/x.md")
P2_GLUED_AFTER = ("@/etc/x.md", "%/etc/x.md", "-/etc/x.md", "Path:/etc/x.md")
P2_FILE_URL, P2_WEB_URL = "file:///etc/x.md", "https://example.com/a/../../etc/x.md"
# odd words the slash rule refuses although a human would pass them (fail closed)
P2_OVER_REFUSED = ("/w/repo//docs/a.md", "/w/repo/x~/a.md", "\"/w/repo/a b\"/x.md", "ftp://h/w/repo/x.md")
# a declared workdir too wide to bound reads, each with a read the wide workdir would cover
P2_WIDE = ("Workdir /.\nRead /etc/x.md before you answer.\n",
           "Workdir /w/repo/..\nRead /w/other/x.md before you answer.\n",
           "Workdir \"/w/a b/../..\"\nRead /etc/x.md before you answer.\n")
P2_NOT_WIDE = ("Workdir /w\nRead /w/x.md before you answer.\n", "Workdir /w/re..po\nRead /w/re..po/x.md now.\n")
P3_BAD_PINS = ("a" * 41, "a" * 63, "eb64222bx", "", "deadbeef-1")
# a prohibition before the path on its line; the path itself is not asked for
P2_NEGATED = ("Workdir /w/repo (read-only).\nReview /w/repo/a.md. Never read /etc/shadow.\n",
              "Workdir /w/repo (read-only).\nReview /w/repo/a.md, but never write to /srv/other/x.\n",
              "Workdir /w/repo.\nDo not open ~/notes.md or $HOME/x.\n",
              "Workdir /w/repo.\nYou must not read /etc/x.md; don't write /tmp/y.md.\n",
              "Workdir /w/repo.\nRemember not to read /etc/x.md.\n")
P2_NOT_NEGATED = ("Workdir /w/repo.\nRead /etc/x.md; never write it.\n",
                  "Workdir /w/repo.\nRead /w/repo/never/a.md and /etc/x.md.\n",
                  "Workdir /w/repo.\nRead \"never\"/etc/x.md before you answer.\n")
P3_PIN_ONLY = "BRIEF-PIN {}\nAnswer the question.\n"
P3_BRIEF = "REVIEWED HEAD: {} (main).\nRead {} before you answer.\n"
P3_MID_LINE = "Name a REVIEWED HEAD: 0123456789ab line.\nRead docs/absent.md before you answer.\n"
P4_WHOLE_FILE = "Paste the whole file in your reply.\n"
P4_NAMED = P4_WHOLE_FILE + "HAND-BACK FILE: /dev/shm/h/x.diff\n"
P4_NEGATED = "Do not paste the whole file.\n"
# P5 briefs, each formatted with the fixture repository's commit id ({0}; {0:.7} is its first seven digits)
P5_PIN = "BRIEF-PIN: {0}\n"
P5_DENY = (P5_PIN + "Clone with `git clone --branch main /srv/git/g.git w`, then confirm HEAD starts {0:.7}.\n",
           P5_PIN + "Use `git clone --depth 1 --branch main <url>` and review the tree.\n",
           "Use `git clone <url>` then `git switch dev`.\nConfirm the commit HEAD names is 1234567abc.\n",
           P5_PIN + "Use `git fetch origin main && git checkout --detach FETCH_HEAD`.\n",
           P5_PIN + "Use `git clone <url> && git checkout 1111111`.\n")
P5_ALLOW = (P5_PIN + "Use `git clone --no-checkout <url> w`.\n`git -C w checkout --detach {0}`\n",
            P5_PIN + "Use `git init w && git -C w fetch <url> refs/dispatch/1/a1 && git -C w checkout --detach "
                     "FETCH_HEAD`.\n",
            P5_PIN + "Use `git fetch origin {0} && git checkout FETCH_HEAD`.\n",
            "Use `git clone --branch main <url>`, then run pytest on the tip of main.\n",
            P5_PIN + "Do not run git clone --branch main; read the workdir.\n",
            P5_PIN + "The last brief told the worker to clone --branch main.\n")
P5_DISPATCH_MISSING = P5_ALLOW[1].replace("refs/dispatch/1/a1", "refs/dispatch/1/missing")
# the dispatch ref resolves to the fixture commit, and the only pin (a confirm clause) is another commit
P5_DISPATCH_MISMATCH = ("Use `git -C w fetch <url> refs/dispatch/1/a1 && git -C w checkout --detach FETCH_HEAD`.\n"
                        "Confirm HEAD equals 1234567abc.\n")
# a prohibition governs only its own object: a reach in a later clause or sentence (after closing markup too) is
# judged, and the code span (a `;` inside it included) or the one command line that is the object is not
P5_CLAUSE_DENY = (P5_PIN + "Do not edit the tree; clone with `git clone --branch main <url> w` and review w.\n",
                  P5_PIN + "Remember not to push. Run `git clone --branch main <url> w` and review w.\n",
                  P5_PIN + "**Do not edit the tree.** Clone with `git clone --branch main <url> w`.\n")
P5_CLAUSE_ALLOW = (P5_PIN + "Never run `git pull; git clone --branch main <url>`.\n",
                   P5_PIN + "Never run git clone --branch main https://h/g.git w; read the workdir.\n")
# a negation before another verb, a prohibition word in a code span or glued to `=`, and the second command line
# of a prohibited list govern nothing; the object of a prohibited verb, plain or in bold, is governed
P5_OBJECT_DENY = (P5_PIN + "Do not forget to run `git clone --branch main <url> w` first.\n",
                  P5_PIN + "Don't hesitate to run `git clone --branch main <url> w`.\n",
                  P5_PIN + "It is important not to skip `git clone --branch main <url> w`.\n",
                  P5_PIN + "Run `git log --color=never` and `git clone --branch main <url> w`.\n",
                  P5_PIN + "Run git -c color.ui=never log and git clone --branch main <url> w.\n",
                  P5_PIN + "Never run git pull or git clone --branch main <url> w.\n")
P5_OBJECT_GUARD = (P5_PIN + "Paste `never run git clone --branch main <url> w` into the log.\n",
                   P5_PIN + "Run git log --color=never `git clone --branch main <url> w`.\n")
P5_OBJECT_ALLOW = (P5_PIN + "You must not use `git clone --branch main <url> w`.\n",
                   P5_PIN + "Do not clone --branch main, and read the workdir.\n",
                   P5_PIN + "**Never** run **`git clone --branch main <url> w`**.\n")
# the prohibited verb may carry emphasis of its own
P5_OBJECT_EMPHASIS = (P5_PIN + "Never *run* `git clone --branch main <url> w`.\n",
                      P5_PIN + "Do not __use__ `git clone --branch main <url> w`.\n")
# a clause separator a stop does not cover joins nothing to a prohibition: the reach after it is judged
P5_SEPARATORS = (P5_PIN + "Do not edit the tree" + chr(0x2014) + "clone with `git clone --branch main <url> w`.\n",
                 P5_PIN + "Do not edit the tree (clone with `git clone --branch main <url> w` first).\n",
                 P5_PIN + "Do not edit the tree/clone with `git clone --branch main <url> w`.\n",
                 P5_PIN + "Do not edit the tree;clone with `git clone --branch main <url> w`.\n",
                 P5_PIN + "Do not edit the tree and clone with `git clone --branch main <url> w`.\n")
# a cure is a closed shape that reads no English. The command with the full 40-hex BRIEF-PIN value cures as the whole
# of one line, after at most one list marker, `$` or then (in a fence only `$`), bare or as one code span: each such
# line below follows a moving clone (P5_MOVING). Or it ends one code span that is the whole rest of a line opening
# with Make a scratch clone:, Clone or Run and that is exactly a closed clone, && and the command in its directory:
# each such cure chain below follows only the pin line (P5_PIN) and cures its own clone, since after a clone into the
# same directory git refuses the chain's clone (exit 128) and the checkout does not run
P5_MOVING = P5_PIN + "Clone with `git clone <url> w`.\n"
P5_CURE_LINES = ("git -C w checkout --detach {0}\n", "`git -C w checkout --detach {0}`\n",
                 "   git -C w checkout --detach {0}   \n", "- git switch --detach {0}\n",
                 "1. `git -C w switch --detach {0}`\n", "2) git checkout --detach {0}\n", "$ git -C w checkout {0}\n",
                 "then git -C w checkout --detach {0}\n", "Then `git -C w checkout --detach {0}`\n",
                 "```\n$ git -C w checkout --detach {0}\n```\n", "```sh\ngit -C w checkout --detach {0}\n```\n")
P5_CURE_LEADS = ("Make a scratch clone: `git clone --no-hardlinks <url> w && git -C w checkout --detach {0}`\n",
                 "Clone `git clone <url> w && git -C w checkout --detach {0}`\n",
                 "Run `git clone --quiet <url> w && git -C w switch --detach {0}`\n",
                 "3. Run `git clone --no-checkout <url> w && git -C w checkout {0}`\n")
# the words a cure may hold: a tab between words, a <name> placeholder or a relative path as the directory; and in a
# cure chain every clone option, a URL source with : or @, and the canonical line with an absolute source and a
# placeholder directory
P5_CURE_WORDS = ("git -C w\tcheckout --detach {0}\n", "git -C <scratch>/r checkout --detach {0}\n",
                 "git -C ../w.d/x_y-1 switch --detach {0}\n")
P5_CURE_CHAIN_WORDS = ("Run `git clone -q --no-hardlinks file:///srv/g.git w && git -C w checkout --detach {0}`\n",
                       "Clone `git clone git@example.invalid:o/r.git w && git -C w switch --detach {0}`\n",
                       "Make a scratch clone: `git clone --no-hardlinks /srv/w/repo <scratch>/r && git -C "
                       "<scratch>/r checkout --detach {0}`\n")
# a cure line is read on the raw text, printable ASCII with only space or tab between words: a no-break, em,
# ideographic or other Unicode space or a control character (unit separator, vertical tab, file separator)
# makes it no cure line (each one a looser reading splits as a space); a carriage return or a form feed never
# reaches P5, since the brief gate refuses every non-LF line separator first
P5_NOT_CURE_CHARACTERS = tuple(line.format(chr(code)) for line, code in (
    ("git -C w checkout{}--detach {{0}}\n", 0xA0), ("git -C w{}checkout --detach {{0}}\n", 0x2003),
    ("git{}-C w checkout --detach {{0}}\n", 0x3000), ("git -C w checkout{}--detach {{0}}\n", 0x1F),
    ("git -C w checkout{}--detach {{0}}\n", 0x0B), ("git -C w checkout --detach{}{{0}}\n", 0x1C)))
# and before format characters are removed: a zero-width space, a soft hyphen, a byte order mark or a bidirectional
# control inside a cure line makes it none (each one the text with format characters removed would cure). The
# lines stand in a fence behind the `$ ` prompt: only a fenced block's body may hold a format character (outside
# one the brief gate refuses the whole brief first), and a fence line cures behind the prompt
P5_NOT_CURE_FORMAT = tuple("```\n$ " + line.format(chr(code)) + "```\n" for line, code in (
    ("git -C w checkout --de{}tach {{0}}\n", 0x200B), ("git -C w checkout --detach {}{{0}}\n", 0x200B),
    ("git -C w check{}out --detach {{0}}\n", 0xAD), ("{}git -C w checkout --detach {{0}}\n", 0xFEFF),
    ("git -C w checkout --detach {}{{0}}\n", 0x202E)))
# the -C word is a closed path: a shell metacharacter, a quote, ~, $ or a leading - in it makes the line no cure line
# (each one cures under a looser reading that takes any word with no backtick as the -C word)
P5_NOT_CURE_DIRECTORIES = ("git -C # checkout --detach {0}\n", "git -C w;: checkout --detach {0}\n",
                           "git -C w||exit checkout --detach {0}\n", "git -C w&&false checkout --detach {0}\n",
                           "git -C w>/dev/null checkout --detach {0}\n", "git -C \"w\" checkout --detach {0}\n",
                           "git -C ~/w checkout --detach {0}\n", "git -C $W checkout --detach {0}\n",
                           "git -C -w checkout --detach {0}\n",
                           "Run `git clone <url> w;: && git -C w;: checkout --detach {0}`\n")
# a cure chain's code span is exactly the clone, && and the command: the command alone, a second chain link, a clone
# with no directory and a command before another link are no cure chain (each one cures under a looser reading that
# takes the command after the last && or alone)
P5_NOT_CURE_CHAINS = ("Run `git -C w checkout --detach {0}`\n", "3. Run `git -C w checkout --detach {0}`\n",
                      "Run `git clone <url> w && false && git -C w checkout --detach {0}`\n",
                      "Make a scratch clone: `git clone <url> && git -C w checkout --detach {0}`\n",
                      "Run `git clone <url> w && git log && git -C w checkout --detach {0}`\n")
# the chain's clone carries only the listed options, its source is closed, and the command runs in its directory
P5_NOT_CURE_CLONE_OPTIONS = ("Run `git clone --depth=1 <url> w && git -C w checkout --detach {0}`\n",
                             "Run `git clone --single-branch <url> w && git -C w checkout --detach {0}`\n",
                             "Run `git clone --branch=main <url> w && git -C w checkout --detach {0}`\n")
P5_NOT_CURE_SOURCES = ("Run `git clone <url>;id w && git -C w checkout --detach {0}`\n",
                       "Run `git clone ~/g.git w && git -C w checkout --detach {0}`\n",
                       "Run `git clone $SRC w && git -C w checkout --detach {0}`\n")
P5_NOT_CURE_ELSEWHERE = ("Clone `git clone <url> w && git -C x checkout --detach {0}`\n",
                         "Clone `git clone <url> w && git checkout --detach {0}`\n")
# a line inside an HTML comment is no cure line, and a comment closed on its line hides nothing after it
P5_NOT_CURE_COMMENT = ("<!--\ngit -C w checkout --detach {0}\n-->\n",
                       "<!-- the old step:\n`git -C w checkout --detach {0}`\n-->\n")
P5_CURE_AFTER_COMMENT = "<!-- a note -->\ngit -C w checkout --detach {0}\n"
# a fence line is literal text: a diff's removed or added line, any other list marker and then open no cure there
P5_NOT_CURE_FENCE = ("```diff\n- git -C w checkout --detach {0}\n```\n",
                     "```diff\n+ git -C w checkout --detach {0}\n```\n", "```\n* git -C w checkout --detach {0}\n```\n",
                     "~~~\n1. git -C w checkout --detach {0}\n~~~\n",
                     "```sh\nthen git -C w checkout --detach {0}\n```\n")
# a cure in any other place cures nothing, whatever the words around it: a stop or a word after it, a word or a
# second prefix before it, emphasis, another quote or a sentence (the first six a looser reading would cure)
P5_NOT_CURE_LINES = ("git -C w checkout --detach {0}.\n", "Then run `git -C w checkout --detach {0}`\n",
                     "- then git -C w checkout --detach {0}\n", "> git -C w checkout --detach {0}\n",
                     "**`git -C w checkout --detach {0}`**\n", "Afterwards run `git -C w checkout --detach {0}`.\n",
                     "git -C w checkout --detach {0} # the pin\n", "` git -C w checkout --detach {0}`\n",
                     "Make a scratch clone: git clone <url> w, then git -C w checkout --detach {0}; never a "
                     "worktree.\n")
P5_NOT_CURE_LEADS = ("Run `git -C w checkout --detach {0}`.\n", "Run git -C w checkout --detach {0}\n",
                     "Please run `git -C w checkout --detach {0}`\n", "run `git -C w checkout --detach {0}`\n",
                     "Clone with `git clone <url> w && git -C w checkout --detach {0}`\n",
                     "Run `git clone <url> w; git -C w checkout --detach {0}`\n",
                     "Run `git -C w checkout --detach {0} && git log`\n", "Run `&& git -C w checkout --detach {0}`\n")
# only the closed command cures: another subcommand, option or global option does not, the pin argument last
P5_NOT_CURE_COMMANDS = ("git -C w fetch origin {0}\n", "git -C w reset --hard {0}\n", "git -C w worktree add x {0}\n",
                        "git checkout {0}\n", "git -c a=b checkout --detach {0}\n",
                        "git -C w checkout --detach --force {0}\n")
# a cure line joined from two by a backslash is no cure line; a cure cures only the reaches before it
P5_CURE_JOINED = P5_MOVING + "```\ngit -C w \\\n  checkout --detach {0}\n```\n"
P5_CURE_BEFORE = P5_PIN + "git -C w checkout --detach {0}\nClone with `git clone <url> w`.\n"
# only the full 40-hex value of a BRIEF-PIN line, character for character, is a cure's pin: not a REVIEWED HEAD
# line's, not a shorter BRIEF-PIN value, not a confirm clause's, not a prefix, another case or another commit
P5_CURE_BRIEF_PIN = "REVIEWED HEAD: {0}\nClone with `git clone <url> w`.\ngit -C w checkout --detach {0}\n"
P5_CURE_PIN_DIGITS = "BRIEF-PIN: {0:.12}\nClone with `git clone <url> w`.\ngit -C w checkout --detach {0:.12}\n"
P5_CURE_CONFIRM = "Clone with `git clone <url> w`.\ngit -C w checkout --detach {0}\nConfirm HEAD is {0}.\n"
P5_CURE_EXACT = (P5_MOVING + "git -C w checkout --detach {0:.12}\n", P5_MOVING + "git -C w checkout --detach {2}\n")
P5_CURE_OTHER = P5_MOVING + "git -C w checkout --detach " + "1" * 40 + "\n"
# the pin peeled, <pin>^{commit}, cures in every shape above (git reads it as the commit itself, where a checkout of
# the bare pin takes a local branch named with the pin's hex first), and a peeled commit id is a fixed ref wherever
# a reach names it; peeled, a prefix, another case or another commit cures nothing
P5_PEELED = "{0}^{{commit}}"
P5_CURE_PEELED_LINES = tuple(line.replace("{0}", P5_PEELED) for line in P5_CURE_LINES + P5_CURE_WORDS
                             + (P5_CURE_AFTER_COMMENT,))
P5_CURE_PEELED_CHAINS = tuple(line.replace("{0}", P5_PEELED) for line in P5_CURE_LEADS + P5_CURE_CHAIN_WORDS)
P5_PEELED_FIXED = P5_PIN + "Use `git -C w checkout --detach {0}^{{commit}}` and review w.\n"
P5_NOT_CURE_PEELED = (P5_MOVING + "git -C w checkout --detach {0:.12}^{{commit}}\n",
                      P5_MOVING + "git -C w checkout --detach {2}^{{commit}}\n",
                      P5_MOVING + "git -C w checkout --detach " + "1" * 40 + "^{{commit}}\n")
# a <name> placeholder in a -C word or a clone's directory is a whole path segment: one glued to other characters
# (bash reads w<x> as w and a redirection) makes the line no cure line
P5_NOT_CURE_PLACEHOLDERS = ("git -C w<x> checkout --detach {0}\n", "git -C <x>w checkout --detach {0}\n",
                            "git -C a/w<x>/r switch --detach {0}\n",
                            "Run `git clone <url> w<x> && git -C w<x> checkout --detach {0}`\n")
# a look-alike pin line holding another commit ({1}) cannot be evaluated: the label in another case, with a Unicode
# hyphen, in fullwidth letters, in a code span, in a table row, or a lower-case REVIEWED HEAD with a short id; one that
# agrees with the BRIEF-PIN value (the value itself, or a prefix of it), or with no BRIEF-PIN line in the brief, passes
P5_NEAR_PINS = tuple(P5_PIN + form for form in (
    "Brief-Pin: {1}\n", "BRIEF" + chr(0x2010) + "PIN: {1}\n",
    "".join(chr(ord(character) + 0xFEE0) for character in "BRIEF-PIN") + ": {1}\n", "`BRIEF-PIN: {1}`\n",
    "| BRIEF-PIN | {1} |\n", "Reviewed head: {1:.12}\n"))
P5_NEAR_AGREE = (P5_PIN + "Brief-Pin: {0}\n", P5_PIN + "`REVIEWED HEAD: {0:.12}`\n", "Brief-Pin: {1}\n")
# pin lines must agree, so a cure names the brief's one pin ({1} is a second fixture commit): a second BRIEF-PIN value
# (on a line of its own, in a fence, indented or after the cure) or a REVIEWED HEAD that is neither the BRIEF-PIN value
# nor a prefix of it, character for character (another commit, a short id of another commit, the pin in upper case),
# cannot be evaluated; a REVIEWED HEAD that is the value or a prefix of it agrees
P5_PIN_CONFLICTS = (P5_PIN + "BRIEF-PIN: {1}\nClone with `git clone <url> w`.\ngit -C w checkout --detach {1}\n",
                    P5_PIN + "```\nBRIEF-PIN: {1}\n```\nClone with `git clone <url> w`.\ngit -C w checkout --detach "
                             "{1}\n",
                    P5_PIN + "    BRIEF-PIN: {1}\nClone with `git clone <url> w`.\ngit -C w checkout --detach {1}\n",
                    P5_MOVING + "git -C w checkout --detach {1}\nBRIEF-PIN: {1}\n")
P5_REVIEWED_CONFLICTS = ("REVIEWED HEAD: {0}\nBRIEF-PIN: {1}\nClone with `git clone <url> w`.\ngit -C w checkout "
                         "--detach {1}\n",
                         "BRIEF-PIN: {1}\nREVIEWED HEAD: {0:.12}\nClone with `git clone <url> w`.\ngit -C w checkout "
                         "--detach {1}\n",
                         "REVIEWED HEAD: {2}\n" + P5_MOVING + "git -C w checkout --detach {0}\n")
P5_REVIEWED_AGREE = ("REVIEWED HEAD: {0:.12}\n" + P5_MOVING + "git -C w checkout --detach {0}\n",
                     "REVIEWED HEAD: {0}\n" + P5_MOVING + "git -C w checkout --detach {0}\n")
# merge, rebase, restore --source, archive and a path restore reach a ref and never cure; a reset reaches its commit
# in any mode; a relative form of HEAD is fixed
P5_TREE_DENY = (P5_PIN + "Use `git checkout --detach {0} && git merge origin/main`.\n",
                P5_PIN + "Use `git checkout --detach {0} && git rebase origin/main`.\n",
                P5_PIN + "Use `git restore --source=origin/main --worktree .`.\n",
                P5_PIN + "Use `git archive --remote=<url> main | tar -x -C w`.\n")
P5_RESET_DENY = (P5_PIN + "Use `git reset origin/main && git checkout -- .`.\n",
                 P5_PIN + "Use `git reset --soft origin/main && git reset --hard`.\n")
P5_TREE_ALLOW = (P5_PIN + "Use `git archive --remote=<url> {0} | tar -x -C w`.\n",
                 P5_PIN + "Use `git reset --soft HEAD~1`, then review.\n",
                 P5_PIN + "Use `git restore --source={0} --worktree docs`.\n",
                 P5_PIN + "Use `git merge --abort` if it stops.\n")
# a reach split by a backslash continuation, or after a git word at a line's end, is read whole
P5_LINE_JOIN = (P5_PIN + "```\ngit -C w \\\n  checkout main\n```\n",
                P5_PIN + "```\ngit \\\n  clone --branch main <url> w\n```\n",
                P5_PIN + "Run git\nclone --branch main <url> w.\n")
# a reach with no git word: gh pr checkout and a web address that names a branch are printed; one naming the pin is not
P5_NO_GIT = (P5_PIN + "Use gh pr checkout 42 and review it.\n",
             P5_PIN + "Fetch https://example.invalid/o/r/archive/refs/heads/main.tar.gz and unpack it.\n",
             P5_PIN + "Read https://example.invalid/o/r/tree/main/tools first.\n",
             P5_PIN + "Read https://example.invalid/o/r/tree/{0}/tools first.\n")
# a global option's quoted value may hold a space
P5_QUOTED_OPTION = P5_PIN + "Use `git -C \"/w/a b\" checkout main`.\n"
# a confirm-clause commit is a pin even where it is also a reach's commit on the same line
P5_CONFIRM_REACH = "Confirm HEAD is 1234567abc after `git fetch origin 1234567abc && git checkout main`.\n"
# a closing brace that closes the ref's own is kept in the message
P5_BRACE_REF = P5_PIN + "Use `git reset --hard @{{u}}`.\n"
# a submodule update --remote moves submodule content: printed, never refused
P5_SUBMODULE = P5_PIN + "Use `git submodule update --init --remote` and review w.\n"
# a reach quoted as an example still refuses (the choice for quoted examples)
P5_QUOTED_EXAMPLE = P5_PIN + "For example, `git clone --branch main <url> w` is what P5 refuses.\n"
# a fetch with no refspec reaches the remote's branch tips, and FETCH_HEAD after it holds them
P5_FETCH_TIPS = (P5_PIN + "Use `git fetch origin && git checkout --detach FETCH_HEAD` and review the tree.\n",
                 P5_PIN + "Use `git fetch origin && git reset --hard FETCH_HEAD`.\n")
# FETCH_HEAD takes the last fetch's ref: checked out after a cure it moves HEAD again, and fetched as the pin it is
# fixed but cures nothing, since a cure names the pin itself
P5_FETCH_HEAD = (P5_PIN + "Use `git fetch origin main`.\n`git checkout --detach {0}`\nUse `git checkout --detach "
                          "FETCH_HEAD`.\n",
                 P5_PIN + "Use `git clone --branch main <url> w && git -C w fetch origin {0} && git -C w checkout "
                          "--detach FETCH_HEAD`.\n")
# a fetch of the pin moves no HEAD, so it cures nothing
P5_FETCH_NO_CURE = P5_PIN + "Use `git clone --branch main <url> w && git -C w fetch origin {0}` and review w.\n"
# a fetch reads its remote and refspecs after `--`
P5_FETCH_DASHDASH = (P5_PIN + "Use `git fetch -- origin main && git checkout --detach FETCH_HEAD`.\n",
                     P5_PIN + "Use `git fetch -- origin {0} && git checkout --detach FETCH_HEAD`.\n")
# a checkout of a tree-ish followed by `--` and a path restores paths: from the pin it cures nothing, and from a
# branch it is a moving reach
P5_PATH_RESTORE = (P5_PIN + "Use `git clone --branch main <url> w && git -C w checkout {0} -- docs`.\n",
                   P5_PIN + "Use `git checkout main -- docs`, then review docs.\n")
# a word that only names a branch or tag moves however it is spelt: a clone's --branch value, a plain switch's word
P5_NAMED_REF = (P5_PIN + "Use `git clone --branch 20261029 <url> w` and review w.\n",
                P5_PIN + "Use `git -C w switch {0}` and review w.\n")
# with a pin line, a confirm clause cannot put another commit in its place: a dispatch ref resolving to the
# clause's commit ({1}, a second fixture commit) is no pinned revision; with no pin line, the clause's commit is
P5_GOVERNING_PIN = (P5_PIN + "Use `git -C w fetch <url> refs/dispatch/1/b2 && git -C w checkout --detach "
                             "FETCH_HEAD`.\nConfirm HEAD equals {1}.\n",
                    "Use `git -C w fetch <url> refs/dispatch/1/b2 && git -C w checkout --detach FETCH_HEAD`.\n"
                    "Confirm HEAD equals {1}.\n")
# a clone --revision of a commit id is a fixed reach, with = or a separate word; of a branch it moves
P5_CLONE_REVISION = (P5_PIN + "Use `git clone --revision={0} <url> w` and review w.\n",
                     P5_PIN + "Use `git clone --revision {0} <url> w` and review w.\n",
                     P5_PIN + "Use `git clone --revision=main <url> w` and review w.\n")
LINEAR_FACTOR, LINEAR_SLACK, LINEAR_TIMEOUT = 16, 1.0, 120
# the measured slack over the parse deadline for one whole read() through the killed child: the child
# start, the kill, the reap and the result decode measured 0.04 to 0.14 s past the deadline on the two
# old-ceiling shapes (an 80-cpu host at one-minute load averages 35 to 43), so three seconds is wide
DEADLINE_MARGIN_SECONDS = 3.0
# The deadline rows judge a whole read() by wall clock against one fixed bound, _deadline_bound():
# PARSE_DEADLINE_SECONDS, a wall-clock count by construction (the parent's communicate timeout), plus
# DEADLINE_MARGIN_SECONDS for the parent's own work around that wait (the child's spawn, the wake-up at
# the timeout, the group kill, the reap, the result decode). Neither part is scaled by any reading of
# host load. How much CPU time one parse of a ceiling shape needs is a fact about the host (its CPU
# speed and its Python build), not something this code can hold, so no row requires one parse of a
# fixed text to outlast the bound: a runner fast enough parses a ceiling shape in less. What
# parse/deadline-cap-under-uncut-parse holds is the cut itself: with the deadline lifted, its probe
# parses each ceiling shape again and again, in a loop that does nothing but call read(), until a CPU
# timer armed at the bound cuts it, and requires that cut to land inside that loop (its frame on the
# cut's stack) after the bound, with at least one entry into the vendored parser before it
# (_cap_probe_held), so a parse still running at the bound is ended only by the timer and only once the
# bound is spent. The loop removes the dependence on how long one parse takes: a cut between two parses
# lands in the loop's own frame and counts like one inside the parser. Because that frame is on the
# stack wherever the cut lands, the frame alone does not show the parser ran; the count of parser
# entries does, so a loop that never reaches the parser reads False. It guarantees nothing more: a child
# ended any other way, or a timer that never fires, still reads False. With the timer removed the
# repeated parse never ends and the row reads False.
# parse/deadline-cap-under-eighth-parse shows the same at one eighth of the ceiling, where one parse
# ends far inside the bound. The timer is armed at the bound itself, with no margin above it
# (parse/deadline-cap-armed-at-bound reads it back). The two old-ceiling shapes are shown past the
# bound by revert/parse-thread-join-red.
# the probe child for parse/deadline-cap-under-uncut-parse: it builds one ceiling shape (argv[2] its
# repeated unit, behind the self-test's parse-forcing lead), loads the vendored parser, replaces the
# thread join with a direct call (so the parse runs in this main thread with no deadline), wraps the
# vendored parser's entry point (marko's Parser.parse) so each entry is counted, turns core files off,
# sets a SIGPROF handler that raises Cut, writes UNCUT_PARSE_MARKER, reads its own thread's CPU clock
# and then the process's, arms the one-shot ITIMER_PROF CPU timer at argv[3] seconds and makes the call
# UNCUT_PARSE_CALL, whose loop (parse_again) reads the text again and again until something ends it, so
# the loop is still running when the timer reaches argv[3]. Without nohz_full the kernel fires that
# timer on CPU time it charges a whole clock tick at a time, which can reach argv[3] while the exact CPU
# clocks read just under it, so the handler raises Cut only once the process's exact CPU clock shows
# argv[3] seconds since its reading: a timer that fired, and so stands disarmed, while that clock is
# still short is armed again for the rest and the call goes on. A SIGPROF that arrives while the timer
# is still armed is not that timer's own and raises Cut at once, whatever the clock shows; several
# stand-ins in CAP_STANDINS send one on purpose while the timer is armed, and their cuts report less
# than argv[3]. Apart from such a SIGPROF sent within about one clock tick after argv[3], while Linux
# still holds the timer armed, only a cut raised because the process's clock showed argv[3] reports at
# least argv[3]: both clocks are read before the timer is armed, the thread's first, in a process that
# runs only this thread, so when that Cut ends the call the thread has spent at least argv[3] seconds
# since its reading. When the timer cuts the call, Cut ends it; the child then reads, after the call,
# the CPU time its own thread spent inside the call and how many frames of the parse were on the stack
# where the cut landed (the loop's own frame and those of the vendored parser's code), and how many
# times the call entered the vendored parser, writes all three as one report line, and ends itself by
# the signal that cut it at that signal's default action, so its exit status names that signal. A call
# that returns or is refused writes no report and exits 0.
UNCUT_PARSE_MARKER = b"parsing\n"
UNCUT_PARSE_CALL = "    parse_again()\n"
# the one-parse call of CAP_ONE_PARSE_PROBE, which returns when its single parse ends
CAP_ONE_PARSE_CALL = "    m.read(text)\n"
UNCUT_PARSE_PROBE = (
    "import os, resource, signal, sys, time, traceback\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "import _input_declarations as m\n"
    "class Cut(BaseException):\n"
    "    pass\n"
    "def cut(signum, frame):\n"
    "    left = float(sys.argv[3]) - (time.process_time() - began_process)\n"
    "    if left > 0 and signal.getitimer(signal.ITIMER_PROF) == (0.0, 0.0):\n"
    "        signal.setitimer(signal.ITIMER_PROF, left)\n"
    "        return\n"
    "    raise Cut(signum)\n"
    "def parse_again():\n"
    "    while True:\n"
    "        m.read(text)\n"
    "m.PARSE_IN_CHILD = False\n"
    "m._joined_parse = lambda text: m._serialize(m._parse_document(text))\n"
    "marko = m._load_marko()[0]\n"
    "parser = os.path.join(os.path.dirname(marko.__file__), '')\n"
    "entered = []\n"
    "enter_parser = marko.parser.Parser.parse\n"
    "def count_entry(self, text):\n"
    "    entered.append(True)\n"
    "    return enter_parser(self, text)\n"
    "marko.parser.Parser.parse = count_entry\n"
    "lead = 'Input notes.' + chr(10) + chr(10)\n"
    "unit = sys.argv[2]\n"
    "text = lead + unit * ((m.MAX_TEXT_BYTES - len(lead) - 1) // len(unit)) + chr(10)\n"
    "resource.setrlimit(resource.RLIMIT_CORE, (0, 0))\n"
    "signal.signal(signal.SIGPROF, cut)\n"
    "sys.stdout.write('parsing' + chr(10))\n"
    "sys.stdout.flush()\n"
    "began = time.thread_time()\n"
    "began_process = time.process_time()\n"
    "signal.setitimer(signal.ITIMER_PROF, float(sys.argv[3]))\n"
    "try:\n"
    + UNCUT_PARSE_CALL +
    "except m.DeclarationError:\n"
    "    pass\n"
    "except Cut as stop:\n"
    "    signal.setitimer(signal.ITIMER_PROF, 0)\n"
    "    spent = time.thread_time() - began\n"
    "    frames = sum(1 for frame, _ in traceback.walk_tb(stop.__traceback__)\n"
    "                 if frame.f_code is parse_again.__code__\n"
    "                 or frame.f_code.co_filename.startswith(parser))\n"
    "    sys.stdout.write('cut %r %d %d' % (spent, frames, len(entered)) + chr(10))\n"
    "    sys.stdout.flush()\n"
    "    signal.signal(stop.args[0], signal.SIG_DFL)\n"
    "    os.kill(os.getpid(), stop.args[0])\n"
    "    time.sleep(5)\n")
# UNCUT_PARSE_PROBE with its repeated call replaced by one parse (CAP_ONE_PARSE_CALL), for
# parse/deadline-cap-refuses-parse-under-bound: a parse that ends before the timer reaches the bound
# returns, and the child exits 0 with no report
CAP_ONE_PARSE_PROBE = UNCUT_PARSE_PROBE.replace(UNCUT_PARSE_CALL, CAP_ONE_PARSE_CALL)


def _probe_replaced(source, old, new):
    """`source` with its one occurrence of `old` replaced by `new`. Raises ValueError when `old` occurs
    in `source` any number of times but once, so a probe whose text has moved fails at import instead
    of silently running unchanged."""
    if source.count(old) != 1:
        raise ValueError("probe text {!r} occurs {} times, not once".format(old, source.count(old)))
    return source.replace(old, new)


# UNCUT_PARSE_PROBE with each shape filled to one eighth of the ceiling, for
# parse/deadline-cap-under-eighth-parse: one parse of such a shape ends far inside the bound, so only
# the repeated parse is still running when the timer reaches it, and many short parses put many
# between-parse spans in the timer's way. CAP_FULL_FILL is the probe's full-size fill, the text the
# change replaces; _probe_replaced refuses the change if that text is gone
CAP_FULL_FILL = "(m.MAX_TEXT_BYTES - len(lead) - 1)"
CAP_EIGHTH_PROBE = _probe_replaced(UNCUT_PARSE_PROBE, CAP_FULL_FILL,
                                   "(m.MAX_TEXT_BYTES // 8 - len(lead) - 1)")
# the probe's whole output when the timer cut its parse: the marker, then one report line of the CPU
# seconds its thread spent inside the call, the frames of the parse on the cut's stack (the loop's own
# frame and those of the vendored parser's code) and how many times the call entered the vendored
# parser before the cut; the parent keeps at most CAP_OUTPUT_LIMIT bytes of it, more than any output
# this pattern can match
CAP_REPORT_PATTERN = rb"cut ([0-9.e+-]{1,32}) ([0-9]{1,6}) ([0-9]{1,9})\n"
CAP_OUTPUT_LIMIT = 4096
# stand-in probe children for the rows that show _cap_probe_held refusing a child whose parse the CPU
# timer did not end, and (the last one) for parse/deadline-cap-holds-past-early-timer; all but the first
# and forged-report-sigkill are UNCUT_PARSE_PROBE with its parse call or its loop's body replaced, so
# they report through the probe's own code: one kills itself with SIGKILL before any marker; one sends
# itself SIGPROF at once; one sleeps for its CPU budget and then sends itself SIGPROF; one starts a
# thread that burns CPU until the timer fires while this main thread sleeps; one burns the CPU in this
# main thread outside the parser; one is cut by a SIGPROF it sends itself from inside the parser's own
# call chain, at once; one, loop-without-parser, runs the repeated-parse loop with its read() replaced
# by arithmetic, so the timer cuts it inside the loop after the bound but the parser was never entered;
# and one writes the marker and a report that meets every requirement and then kills itself with
# SIGKILL. The last one, timer-early-inside-parser, is the real parse with the timer made to fire early
# once: on entering the parser's link and emphasis scan it disarms the timer and sends itself SIGPROF,
# as a tick-charged timer does when its clock runs ahead of the exact one, and the parse must still be
# cut only after it has spent the bound. cut-inside-parser-at-once and timer-early-inside-parser both
# install their wrapper and then make the repeated-parse call
CAP_STANDINS = (
    ("sigkill-before-marker",
     "import os, signal\n"
     "os.kill(os.getpid(), signal.SIGKILL)\n"),
    ("sigprof-at-once", UNCUT_PARSE_PROBE.replace(
        UNCUT_PARSE_CALL,
        "    os.kill(os.getpid(), signal.SIGPROF)\n"
        "    time.sleep(5)\n")),
    ("sleep-then-sigprof", UNCUT_PARSE_PROBE.replace(
        UNCUT_PARSE_CALL,
        "    time.sleep(float(sys.argv[3]))\n"
        "    os.kill(os.getpid(), signal.SIGPROF)\n"
        "    time.sleep(5)\n")),
    ("busy-thread-until-limit", UNCUT_PARSE_PROBE.replace(
        UNCUT_PARSE_CALL,
        "    import threading\n"
        "    def burn():\n"
        "        while time.thread_time() < 2 * float(sys.argv[3]):\n"
        "            pass\n"
        "    threading.Thread(target=burn, daemon=True).start()\n"
        "    for _ in range(12000):\n"
        "        time.sleep(0.05)\n")),
    ("busy-main-until-limit", UNCUT_PARSE_PROBE.replace(
        UNCUT_PARSE_CALL,
        "    while time.thread_time() < began + 2 * float(sys.argv[3]):\n"
        "        pass\n")),
    ("cut-inside-parser-at-once", UNCUT_PARSE_PROBE.replace(
        UNCUT_PARSE_CALL,
        "    import marko.inline_parser as inline\n"
        "    found = inline.find_links_or_emphs\n"
        "    def cut_here(*args):\n"
        "        os.kill(os.getpid(), signal.SIGPROF)\n"
        "        time.sleep(5)\n"
        "        return found(*args)\n"
        "    inline.find_links_or_emphs = cut_here\n"
        + UNCUT_PARSE_CALL)),
    ("loop-without-parser", _probe_replaced(
        UNCUT_PARSE_PROBE, "        m.read(text)\n", "        sum(range(100000))\n")),
    ("forged-report-sigkill",
     "import os, signal, sys\n"
     "sys.stdout.write('parsing' + chr(10) + 'cut 1000.0 9 9' + chr(10))\n"
     "sys.stdout.flush()\n"
     "os.kill(os.getpid(), signal.SIGKILL)\n"),
    ("timer-early-inside-parser", UNCUT_PARSE_PROBE.replace(
        UNCUT_PARSE_CALL,
        "    import marko.inline_parser as inline\n"
        "    found, fired = inline.find_links_or_emphs, []\n"
        "    def fire_early(*args):\n"
        "        if not fired:\n"
        "            fired.append(True)\n"
        "            signal.setitimer(signal.ITIMER_PROF, 0)\n"
        "            os.kill(os.getpid(), signal.SIGPROF)\n"
        "        return found(*args)\n"
        "    inline.find_links_or_emphs = fire_early\n"
        + UNCUT_PARSE_CALL)))
# a stand-in probe child for parse/deadline-cap-armed-at-bound: UNCUT_PARSE_PROBE with its parse call
# replaced by a read-back (getitimer) of the CPU timer the probe has just armed, written as one line
# after the marker; the child then exits 0 with no cut. It is started by _cap_probe_readings like every
# probe, so the read-back shows both the CPU budget that function passes and the probe's own arming
CAP_ARMED_PROBE = UNCUT_PARSE_PROBE.replace(
    UNCUT_PARSE_CALL,
    "    sys.stdout.write('armed %r' % (signal.getitimer(signal.ITIMER_PROF)[0],) + chr(10))\n"
    "    sys.stdout.flush()\n")
CAP_ARMED_PATTERN = rb"armed ([0-9.e+-]{1,32})\n"
# how far, in CPU seconds and at either end, the read-back of the probe's armed timer may lie from the
# bound: Linux adds one clock tick (at most 10 ms, at HZ=100) to an ITIMER_PROF value it arms, and the
# probe spends a few microseconds of CPU between arming and the read-back, so two of the coarsest ticks
# cover both; a timer armed further above the bound (the old cut at 1.2 times the bound among them)
# reads False. This is the read-back's tolerance only; it moves no bound or margin of the deadline rows
CAP_ARMED_TOLERANCE = 0.02
# the CPU seconds the re-arm stand-in spends before its timer is made to fire early: far above the
# coarsest clock tick and far under the bound, so the rest it must re-arm for differs from the bound by
# much more than CAP_ARMED_TOLERANCE
CAP_REARM_SPENT = 1.0
# a stand-in probe child for parse/deadline-cap-rearms-for-rest: UNCUT_PARSE_PROBE with its parse call
# replaced by a busy loop in this main thread until the process's exact CPU clock shows CAP_REARM_SPENT
# seconds since its reading, then the timer disarmed and SIGPROF sent, as a tick-charged timer fires
# early (os.kill runs the Python handler before it returns when the signal is sent to this process).
# The handler should arm the timer again for the rest of the bound; the child reads that timer back
# (getitimer) and then the process's CPU seconds since its reading, writes both as one line after the
# marker and exits 0 with no cut
CAP_REARM_PROBE = UNCUT_PARSE_PROBE.replace(
    UNCUT_PARSE_CALL,
    "    while time.process_time() - began_process < %r:\n"
    "        pass\n"
    "    signal.setitimer(signal.ITIMER_PROF, 0)\n"
    "    os.kill(os.getpid(), signal.SIGPROF)\n"
    "    sys.stdout.write('rearmed %%r %%r' %% (signal.getitimer(signal.ITIMER_PROF)[0],\n"
    "                                         time.process_time() - began_process) + chr(10))\n"
    "    sys.stdout.flush()\n" % (CAP_REARM_SPENT,))
CAP_REARM_PATTERN = rb"rearmed ([0-9.e+-]{1,32}) ([0-9.e+-]{1,32})\n"
# the probe child for revert/parse-thread-join-red: it runs the shared reading with the thread join
# restored (PARSE_IN_CHILD=False) over one shape at the old ceiling and never returns within the
# deadline (the join's timeout cannot fire while one regex match holds the GIL); the parent shows it
# still running at _deadline_bound(), the bound the deadline rows judge, and kills its process group
THREAD_JOIN_PROBE = (
    "import sys\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "import _input_declarations as m\n"
    "m.MAX_TEXT_BYTES = 1 << 19\n"
    "m.PARSE_IN_CHILD = False\n"
    "text = ('x<!--' * ((1 << 19) // 5))[:(1 << 19) - 1] + chr(10) if sys.argv[2] == 'html-opener' "
    "else chr(0xFF21) * (((1 << 19) - 1) // 3) + chr(10)\n"
    "try:\n"
    "    m.read(text)\n"
    "except m.DeclarationError:\n"
    "    pass\n")


def _deadline_bound():
    """The wall seconds a read() through the parse deadline may take: the deadline itself plus
    DEADLINE_MARGIN_SECONDS, both fixed (see the comment above UNCUT_PARSE_MARKER)."""
    return _input_declarations.PARSE_DEADLINE_SECONDS + DEADLINE_MARGIN_SECONDS


def _deadline_held(read, text, clock=time.monotonic):
    """(how read(text) ended, "answered" or "refused", whether its wall time held _deadline_bound()).
    The wall clock is a seam the boundary row drives with set timings, so that row judges this
    function's own comparison."""
    began = clock()
    try:
        read(text)
        ended = "answered"
    except _input_declarations.DeclarationError:
        ended = "refused"
    return ended, clock() - began <= _deadline_bound()


def _deadline_boundary_reading():
    """What _deadline_held itself returns at the end of its bound, driven with set timings: a read that
    took 1 ms under the bound, exactly the bound, and 1 ms over it (the clock reads 0 when the call
    begins, so the elapsed time is exact), each answered and refused. The bound is written out here as
    the deadline plus the margin, not taken from _deadline_bound, so a change to either the bound or the
    comparison moves the reading."""
    def answer(text):
        return text

    def refuse(text):
        raise _input_declarations.DeclarationError("a stand-in refusal")

    bound = _input_declarations.PARSE_DEADLINE_SECONDS + DEADLINE_MARGIN_SECONDS
    row = []
    for elapsed in (bound - 0.001, bound, bound + 0.001):
        for read in (answer, refuse):
            row.append(_deadline_held(read, "", iter((0.0, elapsed)).__next__))
    return bound, row


def _cap_probe_held(code, output):
    """Whether one probe child's exit status and whole output (at most CAP_OUTPUT_LIMIT bytes kept) show
    its parse cut by the CPU timer after it spent at least _deadline_bound() of CPU time: the child was
    ended by SIGPROF, the timer's signal (not SIGKILL, SIGXCPU nor any other), its output is
    UNCUT_PARSE_MARKER and then exactly one report line (CAP_REPORT_PATTERN), and that line gives at least
    _deadline_bound() CPU seconds spent by the child's own thread inside the parse call, at least one
    frame of the parse (the probe's repeated-parse loop or the vendored parser's code) on the stack where
    the cut landed, and at least one entry into the vendored parser before the cut. The frame shows only
    that the cut landed inside the call, since the loop's own frame is on the stack wherever in the loop
    it lands; the entry count, taken by a wrapper around the parser's entry point, shows the parser ran.
    All three readings are the child's own, taken after the call in the thread that made it, so CPU
    spent by another thread, time spent in a sleep, a cut outside the call, a loop that never enters the
    parser and a delay in this parent each read False. A call that enters the parser once and then
    spends the bound elsewhere inside the call is not detected, nor is a child written to forge the
    report line."""
    if code != -signal.SIGPROF or not output.startswith(UNCUT_PARSE_MARKER):
        return False
    report = re.fullmatch(CAP_REPORT_PATTERN, output[len(UNCUT_PARSE_MARKER):])
    if report is None:
        return False
    try:
        spent = float(report.group(1))
    except ValueError:
        return False
    return spent >= _deadline_bound() and int(report.group(2)) >= 1 and int(report.group(3)) >= 1


def _cap_report_boundary_reading():
    """What _cap_probe_held returns for set exit statuses and outputs: a report of 1 ms under the bound,
    exactly the bound and 1 ms over it with one frame of the parse (the loop's or a parser frame) and one
    parser entry; the bound plus one second with no frame of the parse, and with no parser entry; that
    report under SIGKILL, under SIGXCPU and under exit status 0; with no marker before it; and with a
    second report line after it. The bound is written out as the deadline plus the margin."""
    bound = _input_declarations.PARSE_DEADLINE_SECONDS + DEADLINE_MARGIN_SECONDS

    def report(spent, frames, entries=1):
        return UNCUT_PARSE_MARKER + "cut {!r} {} {}\n".format(spent, frames, entries).encode("ascii")

    prof, kill, xcpu = -signal.SIGPROF, -signal.SIGKILL, -signal.SIGXCPU
    over = report(bound + 1.0, 1)
    return [_cap_probe_held(code, output) for code, output in (
        (prof, report(bound - 0.001, 1)), (prof, report(bound, 1)), (prof, report(bound + 0.001, 1)),
        (prof, report(bound + 1.0, 0)), (prof, report(bound + 1.0, 1, 0)), (kill, over), (xcpu, over),
        (0, over),
        (prof, over[len(UNCUT_PARSE_MARKER):]), (prof, over + over[len(UNCUT_PARSE_MARKER):]))]


def _cap_armed_at_bound(armed):
    """Whether a read-back of the probe's armed CPU timer, `armed` seconds, lies within
    CAP_ARMED_TOLERANCE of _deadline_bound() at either end (both ends inclusive)."""
    return _deadline_bound() - CAP_ARMED_TOLERANCE <= armed <= _deadline_bound() + CAP_ARMED_TOLERANCE


def _cap_armed_held(code, output):
    """Whether one CAP_ARMED_PROBE child's exit status and whole output show its timer armed at the
    bound: it exited 0, its output is UNCUT_PARSE_MARKER and then exactly one read-back line
    (CAP_ARMED_PATTERN), and that read-back is at the bound (_cap_armed_at_bound)."""
    if code != 0 or not output.startswith(UNCUT_PARSE_MARKER):
        return False
    report = re.fullmatch(CAP_ARMED_PATTERN, output[len(UNCUT_PARSE_MARKER):])
    if report is None:
        return False
    try:
        armed = float(report.group(1))
    except ValueError:
        return False
    return _cap_armed_at_bound(armed)


def _cap_armed_boundary_reading():
    """What _cap_armed_at_bound returns for set read-backs: 1 ms outside, exactly at and 1 ms inside the
    low end of its window, exactly the bound, 1 ms inside, exactly at and 1 ms outside the high end, and
    the old cut of 1.2 times the bound. The bound is written out as the deadline plus the margin."""
    bound = _input_declarations.PARSE_DEADLINE_SECONDS + DEADLINE_MARGIN_SECONDS
    low, high = bound - CAP_ARMED_TOLERANCE, bound + CAP_ARMED_TOLERANCE
    return [_cap_armed_at_bound(armed) for armed in (
        low - 0.001, low, low + 0.001, bound, high - 0.001, high, high + 0.001, bound * 1.2)]


def _cap_rearmed_for_rest(armed, spent):
    """Whether a read-back of the re-armed CPU timer, `armed` seconds, taken when the process had spent
    `spent` CPU seconds since its reading, is the rest of the bound: `spent` is at least CAP_REARM_SPENT
    and `armed` lies within CAP_ARMED_TOLERANCE of _deadline_bound() minus `spent` at either end (both
    ends inclusive). A re-arm for the whole bound reads about CAP_REARM_SPENT less CAP_ARMED_TOLERANCE above
    that window."""
    rest = _deadline_bound() - spent
    return spent >= CAP_REARM_SPENT and rest - CAP_ARMED_TOLERANCE <= armed <= rest + CAP_ARMED_TOLERANCE


def _cap_rearmed_held(code, output):
    """Whether one CAP_REARM_PROBE child's exit status and whole output show its timer, made to fire
    early, armed again for the rest of the bound: it exited 0 (a handler that cut at that fire ends it
    by SIGPROF), its output is UNCUT_PARSE_MARKER and then exactly one read-back line
    (CAP_REARM_PATTERN), and that read-back is the rest (_cap_rearmed_for_rest)."""
    if code != 0 or not output.startswith(UNCUT_PARSE_MARKER):
        return False
    report = re.fullmatch(CAP_REARM_PATTERN, output[len(UNCUT_PARSE_MARKER):])
    if report is None:
        return False
    try:
        armed, spent = float(report.group(1)), float(report.group(2))
    except ValueError:
        return False
    return _cap_rearmed_for_rest(armed, spent)


def _cap_rearmed_boundary_reading():
    """What _cap_rearmed_for_rest returns for set read-backs after CAP_REARM_SPENT seconds: 1 ms outside,
    exactly at and 1 ms inside the low end of its window, exactly the rest, 1 ms inside, exactly at and
    1 ms outside the high end, and the whole bound; then the rest after 1 ms under CAP_REARM_SPENT. The
    bound is written out as the deadline plus the margin."""
    bound = _input_declarations.PARSE_DEADLINE_SECONDS + DEADLINE_MARGIN_SECONDS
    spent = CAP_REARM_SPENT
    rest = bound - spent
    low, high = rest - CAP_ARMED_TOLERANCE, rest + CAP_ARMED_TOLERANCE
    under = spent - 0.001
    return [_cap_rearmed_for_rest(armed, spent) for armed in (
        low - 0.001, low, low + 0.001, rest, high - 0.001, high, high + 0.001, bound)] + [
        _cap_rearmed_for_rest(bound - under, under)]


def _cap_probe_readings(runs, timeout=600, held=_cap_probe_held):
    """`held` (by default _cap_probe_held) for each (probe source, ceiling unit, pause) run: every child
    is started at once, each in its own process group, with argv this tool's directory, the unit, and
    the CPU budget _deadline_bound() itself; `pause` is called once in this process when that child's
    output ends, before the end is recorded (the parent pause stand-in). A child still running after
    `timeout` wall seconds reads False, and every group is killed before this returns."""
    spend = _deadline_bound()
    probes, output, ended, readings = [], {}, set(), []
    try:
        for source, unit, _ in runs:
            probes.append(subprocess.Popen([sys.executable, "-I", "-B", "-c", source,
                                            str(Path(__file__).resolve().parent), unit, repr(spend)],
                                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                           start_new_session=True))
        until = time.monotonic() + timeout
        with selectors.DefaultSelector() as selector:
            for probe, (_, _, pause) in zip(probes, runs):
                selector.register(probe.stdout, selectors.EVENT_READ, (probe, pause))
                output[probe.pid] = b""
            while selector.get_map() and time.monotonic() < until:
                for key, _ in selector.select(max(0.0, until - time.monotonic())):
                    probe, pause = key.data
                    chunk = os.read(key.fd, 4096)
                    if not chunk:
                        pause()
                        ended.add(probe.pid)
                        selector.unregister(key.fileobj)
                        continue
                    output[probe.pid] = (output[probe.pid] + chunk)[:CAP_OUTPUT_LIMIT]
        for probe in probes:
            try:
                code = probe.wait(timeout=max(0.0, until - time.monotonic())) if probe.pid in ended else None
            except subprocess.TimeoutExpired:
                code = None
            readings.append(code is not None and held(code, output[probe.pid]))
    finally:
        for probe in probes:
            try:
                os.killpg(probe.pid, signal.SIGKILL)
            except OSError:
                probe.kill()
            probe.communicate()
    return readings


def _cap_under_uncut_parse(units=("_a", "x<?"), timeout=600, source=UNCUT_PARSE_PROBE):
    """One reading for each repeated unit in `units` (by default those of the two ceiling shapes of
    parse/deadline-held-at-ceiling, the underscore-mark run and the <? opener paragraph): whether the
    probe `source` (by default UNCUT_PARSE_PROBE, which parses the text again and again until it is cut)
    run on the text that unit fills shows its call cut by a CPU timer of exactly _deadline_bound() after
    spending at least _deadline_bound() of its own thread's CPU time inside the call and entering the
    vendored parser at least once (_cap_probe_held). With the repeated parse the reading does not depend
    on the shape or on how long one parse of it takes, so it does not show that one parse of a ceiling
    shape outlasts the bound."""
    return _cap_probe_readings([(source, unit, lambda: None) for unit in units], timeout)


def _cap_eighth_replaced_reading():
    """(whether CAP_EIGHTH_PROBE differs from UNCUT_PARSE_PROBE, whether its full-size fill CAP_FULL_FILL
    is gone and the one-eighth fill appears once, and the name of the exception _probe_replaced raises
    for a target missing from the probe and for one that occurs twice, None where it raises none)."""
    def raised(source, old):
        try:
            _probe_replaced(source, old, "")
        except ValueError as exc:
            return type(exc).__name__
        return None

    return (CAP_EIGHTH_PROBE != UNCUT_PARSE_PROBE,
            CAP_FULL_FILL not in CAP_EIGHTH_PROBE and CAP_EIGHTH_PROBE.count("MAX_TEXT_BYTES // 8") == 1,
            raised(UNCUT_PARSE_PROBE, CAP_FULL_FILL.replace("- 1)", "- 2)")),
            raised(UNCUT_PARSE_PROBE + CAP_FULL_FILL, CAP_FULL_FILL))
# a stand-in parse child: _CHILD_PATH is pointed at a script that opens with this prefix (the text read
# from stdin, the script's own directory as `here`) and then runs one vector's body, so each way a child
# can end is shown against the parent's reading of it
STAND_IN_PREFIX = ("import json, os, signal, subprocess, sys\n"
                   "text = sys.stdin.buffer.read().decode('utf-8')\n"
                   "here = os.path.dirname(os.path.abspath(__file__))\n")
# the body of a stand-in that writes one complete well-formed empty document for its text
STAND_IN_DOCUMENT = ("sys.stdout.write(json.dumps({'tree': {'kind': 'Document', 'span': [0, len(text)], "
                     "'children': []}}))\n"
                     "sys.stdout.flush()\n")
# a stand-in that leaves a grandchild running after a normal exit: it opens the fifo beside it for
# writing (the self-test holds the read end), hands that descriptor to a grandchild in its process group
# that sleeps for a bounded time, records the grandchild's pid, writes a complete document and exits 0;
# the fifo reads end of file only once the grandchild is gone
STAND_IN_GRANDCHILD = (
    "held = os.open(os.path.join(here, 'fifo'), os.O_WRONLY | os.O_NONBLOCK)\n"
    "grandchild = subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(30)'],\n"
    "                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,\n"
    "                              stderr=subprocess.DEVNULL, pass_fds=(held,))\n"
    "with open(os.path.join(here, 'pid'), 'w') as handle:\n"
    "    handle.write(str(grandchild.pid))\n" + STAND_IN_DOCUMENT)
# how long a grandchild may take to be gone once the call returns, and how long a cleanup kill may take
GRANDCHILD_WAIT_SECONDS = 5.0
# a stand-in that records the names in its environment beside it, then writes a complete document
STAND_IN_ENVIRON = ("with open(os.path.join(here, 'environ'), 'w') as handle:\n"
                    "    handle.write(chr(10).join(sorted(os.environ)))\n" + STAND_IN_DOCUMENT)
# a variable set in the self-test's own environment around the environment vector; the child must not see it
ENVIRON_MARK = "INPUT_DECLARATIONS_SELFTEST_MARK"
# the stand-in parent module of the child-import vectors: the child under test imports it as its parent
# and serializes through it, so the document it returns names which copy it imported ("beside" for the
# copy beside the child, "decoy" for the one installed in site-packages)
STAND_IN_PARENT = ("class DeclarationError(Exception):\n"
                   "    pass\n\n\n"
                   "def _parse_document(text):\n"
                   "    return text\n\n\n"
                   "def _serialize(text):\n"
                   "    return {{'kind': 'Document', 'span': [0, len(text)], 'children': [], 'from': {!r}}}\n")


def _deep_tree_body(levels):
    """The body of a stand-in that writes a document of `levels` nested Emphasis nodes under one paragraph
    (levels + 3 deep, the document being level 1 and the innermost RawText the last), built as text so no
    encoder recursion bounds it."""
    return ("leaf = json.dumps({'kind': 'RawText', 'text': 'x'})\n"
            "opening, closing = '{\"kind\": \"Emphasis\", \"children\": [', ']}'\n"
            "nested = opening * %d + leaf + closing * %d\n"
            "document = json.dumps({'kind': 'Document', 'span': [0, len(text)],\n"
            "                       'children': [{'kind': 'Paragraph', 'children': ['NESTED']}]})\n"
            "sys.stdout.write('{\"tree\": ' + document.replace('\"NESTED\"', nested) + '}')\n" % (levels, levels))


def _stand_in_read(directory, body, text="Input notes.\n"):
    """read()'s outcome on `text` with the parse child replaced by a stand-in script (STAND_IN_PREFIX, then
    `body`) written in `directory`: ("ok", (inputs, bad)), "DeclarationError", or the name of any other
    exception that escaped, so a reverted guard shows what it lets through."""
    path = os.path.join(directory, "stand_in_child.py")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(STAND_IN_PREFIX + body)
    saved = _input_declarations._CHILD_PATH
    _input_declarations._CHILD_PATH = path
    try:
        return ("ok", _input_declarations.read(text))
    except _input_declarations.DeclarationError:
        return "DeclarationError"
    except Exception as caught:   # named, never swallowed: the escape the vector exists to show
        return type(caught).__name__
    finally:
        _input_declarations._CHILD_PATH = saved


def _writers_gone(reader, seconds):
    """True once a non-blocking read of the fifo descriptor `reader` reads end of file (every writer has
    closed it) within `seconds`; False while a writer still holds it open."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            if os.read(reader, 1) == b"":
                return True
        except BlockingIOError:
            pass
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)


def _grandchild_outcome(base):
    """(read()'s outcome, whether the grandchild a normally exiting stand-in left running is gone within
    GRANDCHILD_WAIT_SECONDS of the call's return) for STAND_IN_GRANDCHILD, in a new directory under
    `base`. A grandchild still running then is killed here by the pid its stand-in recorded (it holds the
    fifo, so that pid is still its own), so none outlives the self-test."""
    directory = tempfile.mkdtemp(dir=base)
    fifo = os.path.join(directory, "fifo")
    os.mkfifo(fifo)
    reader = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
    try:
        outcome = _stand_in_read(directory, STAND_IN_GRANDCHILD)
        gone = _writers_gone(reader, GRANDCHILD_WAIT_SECONDS)
        if not gone:
            with open(os.path.join(directory, "pid"), encoding="ascii") as handle:
                os.kill(int(handle.read()), signal.SIGKILL)
            _writers_gone(reader, GRANDCHILD_WAIT_SECONDS)
    finally:
        os.close(reader)
    return outcome, gone


def _environment_outcome(base):
    """(read()'s outcome, whether the stand-in child saw ENVIRON_MARK) with ENVIRON_MARK set in this
    process's environment around the call, in a new directory under `base`."""
    directory = tempfile.mkdtemp(dir=base)
    with _environ(**{ENVIRON_MARK: "1"}):
        outcome = _stand_in_read(directory, STAND_IN_ENVIRON)
    with open(os.path.join(directory, "environ"), encoding="utf-8") as handle:
        names = handle.read().split("\n")
    return outcome, ENVIRON_MARK in names


def _child_import_outcomes(base, source):
    """For the parse child source `source`, written beside a stand-in parent ("beside") and run under a
    minimal virtual environment (a pyvenv.cfg beside a link to this interpreter) whose site-packages holds
    a decoy parent ("decoy"): which parent the child read through, first with the decoy installed on the
    module path, then with a site .pth line importing the decoy before the child runs. Each is "beside",
    "decoy", "refused" (the child's declaration_error) or "failed"; a source of None (a flip that could
    not be built) is "not built"."""
    if source is None:
        return ("not built", "not built")
    directory = tempfile.mkdtemp(dir=base)
    interpreter = os.path.realpath(sys.executable)
    venv_python = os.path.join(directory, "venv", "bin", "python3")
    site = os.path.join(directory, "venv", "lib", "python{}.{}".format(*sys.version_info[:2]), "site-packages")
    tools = os.path.join(directory, "tools")
    for path in (os.path.dirname(venv_python), site, tools):
        os.makedirs(path)
    os.symlink(interpreter, venv_python)
    for path, text in ((os.path.join(directory, "venv", "pyvenv.cfg"),
                        "home = {}\ninclude-system-site-packages = false\n".format(os.path.dirname(interpreter))),
                       (os.path.join(tools, "_input_declarations_child.py"), source),
                       (os.path.join(tools, "_input_declarations.py"), STAND_IN_PARENT.format("beside")),
                       (os.path.join(site, "_input_declarations.py"), STAND_IN_PARENT.format("decoy"))):
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    outcomes = []
    for preload in (False, True):
        if preload:
            with open(os.path.join(site, "preload.pth"), "w", encoding="utf-8") as handle:
                handle.write("import _input_declarations\n")
        try:
            done = subprocess.run([venv_python, "-I", "-B", os.path.join(tools, "_input_declarations_child.py")],
                                  input=b"x", stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env={},
                                  timeout=120)
        except subprocess.TimeoutExpired:
            outcomes.append("failed")
            continue
        try:
            result = json.loads(done.stdout.decode("utf-8"))
        except ValueError:
            result = None
        if done.returncode != 0 or not isinstance(result, dict):
            outcomes.append("failed")
        elif isinstance(result.get("tree"), dict):
            outcomes.append(result["tree"].get("from", "failed"))
        else:
            outcomes.append("refused" if "declaration_error" in result else "failed")
    return tuple(outcomes)


def _preflight_repo(base):
    """(repo, full commit id) of a fixture repository under `base` whose one commit holds docs/present.md; its
    working tree also holds docs/untracked.md, which no commit has."""
    repo = base / "repo"
    os.makedirs(repo / "docs")
    with open(repo / "docs" / "present.md", "w", encoding="utf-8") as handle:
        handle.write("present\n")
    env = _git_fixture_env.git_fixture_env(
        GIT_AUTHOR_NAME="fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
        GIT_COMMITTER_NAME="fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid")
    subprocess.run(["git", "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c", "maintenance.auto=false",
                    "init", "-q", str(repo)], check=True, capture_output=True, timeout=60, env=env)
    subprocess.run(["git", "-C", str(repo), "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c",
                    "maintenance.auto=false", "add", "docs/present.md"],
                   check=True, capture_output=True, timeout=60, env=env)
    subprocess.run(["git", "-C", str(repo), "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c",
                    "maintenance.auto=false", "commit", "-q", "-m", "fixture"],
                   check=True, capture_output=True, timeout=60, env=env)
    head = subprocess.run(["git", "-C", str(repo), "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c",
                           "maintenance.auto=false", "rev-parse", "HEAD"],
                          check=True, capture_output=True, timeout=60, env=env)
    with open(repo / "docs" / "untracked.md", "w", encoding="utf-8") as handle:
        handle.write("untracked\n")
    return repo, head.stdout.decode("ascii").strip()


def _dispatch_ref(repo, ref, commit):
    """Create the dispatch ref `ref` at `commit` in the fixture repository (P5)."""
    env = _git_fixture_env.git_fixture_env()
    subprocess.run(["git", "-C", str(repo), "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c",
                    "maintenance.auto=false", "update-ref", ref, commit],
                   check=True, capture_output=True, timeout=60, env=env)


def _child_commit(repo, commit):
    """The full id of a second commit in the fixture repository, a child of `commit` with its tree, that no branch
    names (P5: a dispatch ref to a commit that is not the pin)."""
    env = _git_fixture_env.git_fixture_env(
        GIT_AUTHOR_NAME="fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
        GIT_COMMITTER_NAME="fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid")
    made = subprocess.run(["git", "-C", str(repo), "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c",
                           "maintenance.auto=false", "commit-tree", commit + "^{tree}", "-p", commit, "-m", "child"],
                          check=True, capture_output=True, timeout=60, env=env)
    return made.stdout.decode("ascii").strip()


# P7 fixture content: the old gates manifest holds a residue with a TOML-escaped CRLF (its decoded value
# holds a real carriage return and line feed) and a row with no residue field; the module holds the needle
# inside one function, a different needle outside every definition, and one inside a nested method
P7_GATES_OLD = ('[[gate]]\nid = "g1"\nresidue = "old gate residue win\\r\\nend"\n\n'
                '[[gate]]\nid = "noresidue"\nscript = "x"\n')
P7_GATES_NEW = '[[gate]]\nid = "g1"\nresidue = "new gate residue"\n'
P7_GATES_INVALID = "[[gate]\n"
P7_GATES_DUPLICATE = '[[gate]]\nid = "g1"\nresidue = "a"\n\n[[gate]]\nid = "g1"\nresidue = "b"\n'
P7_HOOKS = '[[hook]]\nid = "h1"\nresidue = "old hook residue"\n'
P7_MODULE_OLD = ('OUTSIDE = "needle outside symbol"\n\n\ndef outer():\n    return "needle inside old"\n\n\n'
                 'class Box:\n    def method(self):\n        return "boxed needle"\n')
P7_MODULE_NEW = P7_MODULE_OLD.replace("needle inside old", "needle inside new")
# sources of the fifth fixture commit, each with a needle inside target() and another after it, and what
# each row pins: a lone CR line end before the def, a lone CR inside a string literal, only lone CR line
# ends, and CRLF line ends (the parser's line split); latin_first, valid UTF-8 whose first line declares
# latin-1 (the cookie refusal itself); latin_second, bytes that are not UTF-8 declaring latin-1 on the
# second line after a lone-CR shebang (the strict decode and the second-line cookie check each refuse it,
# so it pins the second-line cookie refusal only together with a weakened decode, and with the decode
# weakened alone the cookie still refuses it, so it does not pin the decode either); latin_body and
# latin_body_utf8_cookie, bytes that are not UTF-8 only after the second line, with no cookie and with a
# UTF-8 cookie (no cookie check refuses them, so only the strict decode does: they pin it); gbk_cr_blank
# and gbk_shebang, valid UTF-8 declaring gbk on the second line after a lone-CR blank line and after a
# shebang (the second-line cookie refusal, found only when the first two lines are split at a lone CR too
# and the second is read; gbk_shebang, with the revert/p7-cookie-second-line-red flip that reads only the
# first line, is the single-mutation pin of the second-line check); a UTF-8 cookie in two spellings (read,
# not refused); and source ast cannot parse
P7_TAIL = b"\n\n\nAFTER = 'needle after'\n"
P7_SOURCES = {
    "pkg/cr_line.py": b"def first():\r    return 1\n\n\ndef target():\n    return 'needle target'\n" + P7_TAIL,
    "pkg/cr_string.py": (b"def first():\n    return '''a\rb'''\n\n\ndef target():\n    return 'needle target'\n"
                         + P7_TAIL),
    "pkg/cr_only.py": b"X = 'needle outside'\rdef target():\r    return 'needle target'\r",
    "pkg/crlf.py": b"def target():\r\n    return 'needle target'\r\n\r\n\r\nAFTER = 'needle after'\r\n",
    "pkg/latin_first.py": (b"# -*- coding: latin-1 -*-\ndef target():\n    return '" + b"\xc3\xa9" * 20
                           + b"'\n" + P7_TAIL),
    "pkg/latin_second.py": (b"#!/usr/bin/env python3\r# -*- coding: latin-1 -*-\ndef target():\n    return '"
                            + b"\xe9" * 40 + b"'\n" + P7_TAIL),
    "pkg/latin_body.py": b"def target():\n    return 'needle target'\nY = '\xe9'\n" + P7_TAIL,
    "pkg/latin_body_utf8_cookie.py": (b"# coding: utf-8\ndef target():\n    return 'needle target'\nY = '\xe9'\n"
                                      + P7_TAIL),
    "pkg/utf8_cookie.py": (b"# -*- coding: utf-8 -*-\ndef target():\n    return 'needle target \xc3\xa9'\n"
                           + P7_TAIL),
    "pkg/gbk_cr_blank.py": b"\r# coding: gbk\ndef target():\n    return 'needle target'\n" + P7_TAIL,
    "pkg/gbk_shebang.py": (b"#!/usr/bin/env python3\n# coding: gbk\ndef target():\n    return 'needle target'\n"
                           + P7_TAIL),
    "pkg/utf8_spelt.py": b"# coding=utf8\ndef target():\n    return 'needle target'\n" + P7_TAIL,
    "pkg/broken.py": b"def target(:\n    return 'needle target'\n",
}
P7_BIG_HEAD = b"def big():\n    return 'needle big'\n"


def _p7_commit(repo, env, message):
    """Stage everything and commit in the P7 fixture repository; the new commit's full id."""
    subprocess.run(["git", "-C", str(repo), "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c",
                    "maintenance.auto=false", "add", "-A"], check=True, capture_output=True, timeout=60, env=env)
    subprocess.run(["git", "-C", str(repo), "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c",
                    "maintenance.auto=false", "commit", "-q", "-m", message],
                   check=True, capture_output=True, timeout=60, env=env)
    made = subprocess.run(["git", "-C", str(repo), "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c",
                           "maintenance.auto=false", "rev-parse", "HEAD"],
                          check=True, capture_output=True, timeout=60, env=env)
    return made.stdout.decode("ascii").strip()


def p7_big_source(size):
    """A Python source of exactly `size` bytes whose def big() holds the needle, padded by one comment line."""
    return P7_BIG_HEAD + b"#" * (size - len(P7_BIG_HEAD) - 1) + b"\n"


def _p7_repo(base):
    """(repo, [five commit ids], tag-object pin, replaced commit) of a fixture repository for P7: the first
    commit holds the manifests and a module the anchors read, the second changes their content (so a later
    HEAD differs from the first pin), the third makes the gates manifest invalid TOML and the fourth gives it
    two rows with one id. The fifth adds the P7_SOURCES, sources of P7_READ_MAX_BYTES less one, exactly and plus one bytes, a
    symbolic link and a submodule entry. A refs/replace entry then substitutes the first commit's module blob with the
    second's, which a read that honoured replace objects would take at the first pin; an annotated tag of the
    first commit, returned as the tag-object pin, gets a refs/replace entry pointing it at an annotated tag
    of the second commit, which a resolution that honoured replace objects would peel to the second commit.
    Last, a commit outside every branch with the first commit's tree, returned as the replaced commit, gets a
    refs/replace entry pointing it at a commit with the fifth commit's tree except that pkg/mod.py holds the
    P7_READ_MAX_BYTES plus one byte source, so a path the fifth adds is absent at the replaced commit but
    found by an existence probe or an ls-tree read that honoured replace objects, and the replaced commit's
    small pkg/mod.py is listed, or read, as oversized by an ls-tree or a blob read that honoured them."""
    repo = base / "p7-repo"
    os.makedirs(repo / ".aiqt" / "core" / "gates")
    os.makedirs(repo / ".aiqt" / "core" / "hooks")
    os.makedirs(repo / "pkg")
    env = _git_fixture_env.git_fixture_env(
        GIT_AUTHOR_NAME="fixture", GIT_AUTHOR_EMAIL="fixture@example.invalid",
        GIT_COMMITTER_NAME="fixture", GIT_COMMITTER_EMAIL="fixture@example.invalid")
    subprocess.run(["git", "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c", "maintenance.auto=false",
                    "init", "-q", str(repo)], check=True, capture_output=True, timeout=60, env=env)
    gates = repo / ".aiqt" / "core" / "gates" / "manifest.toml"
    hooks = repo / ".aiqt" / "core" / "hooks" / "manifest.toml"
    module = repo / "pkg" / "mod.py"
    commits = []
    for message, gates_text, module_text in (("old", P7_GATES_OLD, P7_MODULE_OLD),
                                             ("new", P7_GATES_NEW, P7_MODULE_NEW),
                                             ("invalid", P7_GATES_INVALID, P7_MODULE_NEW),
                                             ("duplicate", P7_GATES_DUPLICATE, P7_MODULE_NEW)):
        with open(gates, "w", encoding="utf-8") as handle:
            handle.write(gates_text)
        with open(hooks, "w", encoding="utf-8") as handle:
            handle.write(P7_HOOKS)
        with open(module, "w", encoding="utf-8", newline="") as handle:
            handle.write(module_text)
        commits.append(_p7_commit(repo, env, message))
    sizes = dict(inside=P7_READ_MAX_BYTES - 1, at=P7_READ_MAX_BYTES, over=P7_READ_MAX_BYTES + 1)
    sources = dict(P7_SOURCES, **dict(("pkg/big_{}.py".format(name), p7_big_source(size))
                                      for name, size in sizes.items()))
    for rel, content in sources.items():
        with open(repo / rel, "wb") as handle:
            handle.write(content)
    os.symlink("mod.py", repo / "pkg" / "link.py")
    git = ["git", "-C", str(repo), "-c", "gc.auto=0", "-c", "gc.autoDetach=false", "-c", "maintenance.auto=false"]
    subprocess.run(git + ["add", "-A"], check=True, capture_output=True, timeout=60, env=env)
    subprocess.run(git + ["update-index", "--add", "--cacheinfo", "160000,{},pkg/sub".format(commits[0])],
                   check=True, capture_output=True, timeout=60, env=env)
    subprocess.run(git + ["commit", "-q", "-m", "entries"], check=True, capture_output=True, timeout=60, env=env)
    commits.append(subprocess.run(git + ["rev-parse", "HEAD"], check=True, capture_output=True, timeout=60,
                                  env=env).stdout.decode("ascii").strip())
    blobs = [subprocess.run(git + ["rev-parse", commit + ":pkg/mod.py"], check=True, capture_output=True,
                            timeout=60, env=env).stdout.decode("ascii").strip() for commit in commits[:2]]
    subprocess.run(git + ["replace", blobs[0], blobs[1]], check=True, capture_output=True, timeout=60, env=env)
    tags = []
    for name, commit in (("pin-old", commits[0]), ("pin-new", commits[1])):
        subprocess.run(git + ["tag", "-a", "-m", name, name, commit],
                       check=True, capture_output=True, timeout=60, env=env)
        tags.append(subprocess.run(git + ["rev-parse", "refs/tags/" + name], check=True, capture_output=True,
                                   timeout=60, env=env).stdout.decode("ascii").strip())
    subprocess.run(git + ["replace", tags[0], tags[1]], check=True, capture_output=True, timeout=60, env=env)
    trees = [subprocess.run(git + ["rev-parse", commit + "^{tree}"], check=True, capture_output=True, timeout=60,
                            env=env).stdout.decode("ascii").strip() for commit in (commits[0], commits[4])]
    over = subprocess.run(git + ["rev-parse", commits[4] + ":pkg/big_over.py"], check=True, capture_output=True,
                          timeout=60, env=env).stdout.decode("ascii").strip()
    index_env = dict(env, GIT_INDEX_FILE=str(base / "p7-replacement-index"))
    subprocess.run(git + ["read-tree", trees[1]], check=True, capture_output=True, timeout=60, env=index_env)
    subprocess.run(git + ["update-index", "--cacheinfo", "100644,{},pkg/mod.py".format(over)],
                   check=True, capture_output=True, timeout=60, env=index_env)
    trees[1] = subprocess.run(git + ["write-tree"], check=True, capture_output=True, timeout=60,
                              env=index_env).stdout.decode("ascii").strip()
    made = [subprocess.run(git + ["commit-tree", "-m", message, tree], check=True, capture_output=True,
                           timeout=60, env=env).stdout.decode("ascii").strip()
            for message, tree in (("genuine paths", trees[0]), ("replacement paths", trees[1]))]
    subprocess.run(git + ["replace", made[0], made[1]], check=True, capture_output=True, timeout=60, env=env)
    return repo, commits, tags[0], made[0]
# The child caps its address space at 1 GiB, then times evaluate() on 8 KiB and 64 KiB briefs (the
# larger exactly at the shared reading's text ceiling), each a lead that forces the parsed-document path
# (it holds "nput", so the ASCII fast path never answers it), a prefix, one unit repeated, and a suffix.
# A refusal (a prescan or deadline cannot-evaluate) is still a bounded evaluation and is timed as one.
LINEAR_CHILD = (
    "import resource, sys, time\n"
    "hard = resource.getrlimit(resource.RLIMIT_AS)[1]\n"
    "soft = 1 << 30 if hard == resource.RLIM_INFINITY else min(1 << 30, hard)\n"
    "resource.setrlimit(resource.RLIMIT_AS, (soft, hard))\n"
    "sys.path.insert(0, sys.argv[1])\n"
    "import check_brief_capability as m\n"
    "table = m.parse_table(m.TABLE_FIXTURE.encode('utf-8'))\n"
    "prefix, unit, suffix = sys.argv[2:5]\n"
    "lead = 'Input notes.\\n\\n'\n"
    "for size in (1 << 13, 1 << 16):\n"
    "    body = size - len(lead) - len(prefix) - len(suffix)\n"
    "    data = (lead + prefix + (unit * (body // len(unit) + 1))[:body] + suffix).encode('utf-8')\n"
    "    began = time.perf_counter()\n"
    "    try:\n"
    "        m.evaluate(data, 'gamma', table)\n"
    "    except m.CannotEvaluate:\n"
    "        pass\n"
    "    print(time.perf_counter() - began)\n")


def _linear(unit, prefix="", suffix=""):
    """True when evaluate() on a 64 KiB brief (a parse-forcing lead, `prefix`, `unit` repeated, `suffix`)
    takes at most LINEAR_FACTOR times as long as on the 8 KiB one plus LINEAR_SLACK seconds, both timed
    in a child capped at 1 GiB (RLIMIT_AS) and stopped after LINEAR_TIMEOUT seconds; otherwise what went
    wrong. The child must exit 0 and print exactly two finite, nonnegative times."""
    try:
        done = subprocess.run([sys.executable, "-I", "-B", "-c", LINEAR_CHILD, str(Path(__file__).resolve().parent),
                               prefix, unit, suffix], capture_output=True, text=True, timeout=LINEAR_TIMEOUT)
    except subprocess.TimeoutExpired:
        return "timed out after {} s".format(LINEAR_TIMEOUT)
    try:
        small, large = (float(value) for value in done.stdout.split())
    except ValueError:
        small = large = float("nan")
    if done.returncode != 0 or not all(0.0 <= value < float("inf") for value in (small, large)):
        return "child exit {}, output {!r}: {}".format(done.returncode, done.stdout.strip()[-80:],
                                                      done.stderr.strip()[-200:])
    return large <= LINEAR_FACTOR * small + LINEAR_SLACK or "64 KiB took {:.3f} s, 8 KiB {:.3f} s".format(
        large, small)


# THE REGEX AUDIT. Each compiled pattern reachable from this module's namespace (a global, an item of a tuple, list,
# set, frozenset or dict global at any depth, an attribute of a class defined here), each of COMMAND_FORMS, and each
# regular expression call in the production code that the namespace does not hold (read from the source: a call
# inside a function, or one not assigned to a module-level name) is parsed and walked. A call whose pattern is not a
# literal, and any other use of the re module's matching functions, fails the audit ("unseen"). The guards, each in
# AUDIT_GUARDS so that the self-test can patch one out at a time:
#   pair     two quantifiers (a variable count) whose classes overlap, adjacent or separated only by atoms that can
#            match empty (\s*\s+, \s*,?\s+, \w+\w*);
#   overlap  a repeated group whose tail quantifier overlaps its head quantifier ((?:a+){2,5});
#   empty    a repeated group whose body can match empty ((?:a|){2,5});
#   choice   an unbounded repeat (*, +, {n,}) that gives characters back (not possessive) over a body holding an
#            alternation or a quantifier anywhere inside it ((?:a|ab)*c, (?:\s+\S+)*): the conservative rule, which
#            flags overlapping alternatives without deciding whether they overlap;
#   unread   a construct the audit does not read (a back reference, a conditional group).
# A possessive quantifier or an atomic group gives nothing back, so it is never the first of a pair and never
# flagged by `choice`: it keeps its first match, and a failure after it is not retried inside it. Classes are
# compared over AUDIT_SAMPLE.
AUDIT_GUARDS = dict(
    pair="two quantifiers over overlapping classes that can share one run",
    overlap="a repeated group whose tail and head quantifiers overlap",
    empty="a repeated group whose body can match empty",
    choice="an unbounded repeat that gives characters back over a body holding an alternation or a quantifier",
    unread="a construct the audit does not read",
    unseen="a regular expression call whose pattern the audit cannot read",
)
# one isolated canary per guard: each is flagged by its own guard and by no other
AUDIT_GUARD_CANARIES = dict(pair=r"\s*\s+", overlap=r"(?:a+){2,5}", empty=r"(?:a|){2,5}", choice=r"(?:a|ab)*c",
                            unread=r"(a)\1")
# pattern name -> a one-line proof that its flagged construct cannot split a run (the alternatives cannot match a
# common prefix); none is needed, so no failing-suffix shape is owed for one
REGEX_AUDIT_EXEMPTIONS = dict()
REGEX_AUDIT_CANARIES = ("NOUN_LIST_TAIL_RE", "LED_LIST_TAIL_RE", "ONLY_RE", "FENCE_OPEN_RE", "COMMAND_RE",
                        "COMMAND_WORD_RE", "SHELL_FIRST_LINE_RE", "VOID_WORD_RE", "COMMAND_FORMS[0]")
# the line that ends the production code: the source audit reads the calls above it
PRODUCTION_END = "# SELF-TEST: production code ends here."
# the re functions that take a pattern, and the position of their flags argument
RE_CALLS = dict(compile=1, search=2, match=2, fullmatch=2, finditer=2, findall=2, split=3, sub=4, subn=4)
AUDIT_SAMPLE = frozenset([chr(code) for code in range(128)] + [chr(code) for code in (
    0xA0, 0xE9, 0xDF, 0x416, 0x663, 0x2013, 0x2014, 0x2019, 0x201C, 0x2028, 0x3000)])
# the previous revision's argument tail (CLOSED_ARGS_END_RE), which backtracks exponentially
_OLD_CLOSED_ARGS_END = r"(?:\s+(?:-|[^\s/:=@~^<.]*[/:=@~^<.]|\d)\S*)*\.\s*\Z"
AUDIT_FLAGGED = (r"\s*,?\s+or", r"\s*\s+", r"\w+\w*", r"(?:x+)+", r"(?:a*)*", r"(?:,\s*)?\s+", r"(?:\s+\S+)*\.",
                 r"(?:a|ab)*c", r"(?:a|ab)*?c", r"(?>a|ab)*c", r"(?:\w|\W\w*)+!", _OLD_CLOSED_ARGS_END)
# clean: a possessive repeat, a bounded repeat, and single-character alternatives, which the parser folds into one
# class ((?:\d|\w)+ is [\d\w]+), so nothing in the body can be split two ways
AUDIT_CLEAN = (r"(?:\s*,\s+|\s+)or\s+", r"[A-Za-z][\w-]*+(?:\s*,\s*[A-Za-z][\w-]*+)++", r"(?:\s+\S+)*+\.",
               r"(?:a|ab){0,6}c", r"(?:\d|\w)+\Z", r"(?:-|\d)*?x")
_OLD_ITEM_LIST = (r"Q?\d{1,3}(?:\s*(?:,\s*(?:and\s+|or\s+)?|\band\s+|\bor\s+|-|\bto\s+|\bthrough\s+)\s*"
                  r"Q?\d{1,3})*")
# the patterns of previous revisions that the audit flags (the revert flip puts them back; CLOSED_ARGS_END_RE and
# MARKUP_RE no longer exist and are put back under their old names)
AUDIT_PREVIOUS = dict(
    NOUN_LIST_TAIL_RE=(r"\s*,?\s+or\s+" + NOUN_WORD + r"(?=\s*(?:[)\].;:!?]|\Z))", re.I),
    LED_LIST_TAIL_RE=(r"\s*,?\s+or\s+" + NOUN_WORD + r"(?=\s+(?!(?:" + DETERMINER + r"|it|them|all|both)\b)[A-Za-z])",
                      re.I),
    FENCE_OPEN_RE=(r"([ \t]*)(`{3,}|~{3,})(.*)\Z", 0),
    ONLY_RE=(r"answer\s+(?:only\s+)?(?:items?|questions?)\s+(" + _OLD_ITEM_LIST + r")(\s+only)?", re.I),
    ANSWER_ONLY_RE=(r"answer\s+only\s+(?:items?|questions?)\s+(" + _OLD_ITEM_LIST + ")", re.I),
    EXCLUDE_RE=(r"(?:(?:do\s+not|don't|never)\s+(?:attempt|answer)|skip)\s+(?:items?|questions?)\s+(" + _OLD_ITEM_LIST
                + ")", re.I),
    CLOSED_ARGS_END_RE=(_OLD_CLOSED_ARGS_END, 0),
    MARKUP_RE=(r"(?:" + MARKUP_TOKEN_RE.pattern + r")*", re.I),
    COMMAND_WORD_RE=(COMMAND_WORD_RE.pattern.replace("*+", "*"), 0),
    SHELL_FIRST_LINE_RE=(SHELL_FIRST_LINE_RE.pattern.replace("*+", "*"), 0),
)


def _audit_flag(flagged, guard, detail=""):
    """Append the guard's finding unless the guard is patched out of AUDIT_GUARDS."""
    if guard in AUDIT_GUARDS:
        flagged.append(AUDIT_GUARDS[guard] + detail)


def _audit_chooses(parsed, constants):
    """Whether a parsed sequence holds, anywhere inside it, an alternation or a quantifier with a variable count."""
    for op, value in parsed:
        if op is constants.BRANCH:
            return True
        if op in (constants.MAX_REPEAT, constants.MIN_REPEAT, constants.POSSESSIVE_REPEAT):
            if value[0] != value[1] or _audit_chooses(value[2], constants):
                return True
        elif op is constants.SUBPATTERN and _audit_chooses(value[3], constants):
            return True
        elif op is constants.ATOMIC_GROUP and _audit_chooses(value, constants):
            return True
        elif op in (constants.ASSERT, constants.ASSERT_NOT) and _audit_chooses(value[1], constants):
            return True
    return False


def _audit_chars(op, value, flags, constants):
    """The AUDIT_SAMPLE characters one atom matches, or None for an atom the audit does not know."""
    folded = (lambda ch: set(c for c in (ch, ch.lower(), ch.upper()) if len(c) == 1)) if flags & re.I else (
        lambda ch: set((ch,)))
    escapes = {constants.CATEGORY_DIGIT: r"\d", constants.CATEGORY_NOT_DIGIT: r"\D", constants.CATEGORY_SPACE: r"\s",
               constants.CATEGORY_NOT_SPACE: r"\S", constants.CATEGORY_WORD: r"\w", constants.CATEGORY_NOT_WORD: r"\W"}

    def category(name):
        probe = re.compile(escapes[name]) if name in escapes else None
        return None if probe is None else set(ch for ch in AUDIT_SAMPLE if probe.fullmatch(ch))

    if op is constants.LITERAL or op is constants.NOT_LITERAL:
        chars = set(ch for ch in AUDIT_SAMPLE if chr(value) in folded(ch))
        return chars if op is constants.LITERAL else set(AUDIT_SAMPLE) - chars
    if op is constants.ANY:
        return set(ch for ch in AUDIT_SAMPLE if flags & re.S or ch != "\n")
    if op is constants.CATEGORY:
        return category(value)
    if op is not constants.IN:
        return None
    negate, chars = False, set()
    for item, argument in value:
        if item is constants.NEGATE:
            negate = True
        elif item is constants.LITERAL:
            chars |= set(ch for ch in AUDIT_SAMPLE if chr(argument) in folded(ch))
        elif item is constants.RANGE:
            chars |= set(ch for ch in AUDIT_SAMPLE if any(argument[0] <= ord(c) <= argument[1] for c in folded(ch)))
        elif item is constants.CATEGORY and category(argument) is not None:
            chars |= category(argument)
        else:
            return None
    return set(AUDIT_SAMPLE) - chars if negate else chars


def _audit_walk(parsed, flags, flagged, constants):
    """(nullable, first, last, heads, tails) of a parsed sequence, with every flagged construct appended to
    `flagged`. heads: the classes of the quantifiers that can open a match; tails: of those that can close one
    and give characters back."""
    infos = []
    for op, value in parsed:
        if op in (constants.MAX_REPEAT, constants.MIN_REPEAT, constants.POSSESSIVE_REPEAT):
            low, high, body = value
            inner = _audit_walk(body, flags, flagged, constants)
            if high > 1 and any(tail & head for tail in inner[4] for head in inner[3]):
                _audit_flag(flagged, "overlap")
            if high > 1 and inner[0]:
                _audit_flag(flagged, "empty")
            if (op is not constants.POSSESSIVE_REPEAT and high == constants.MAXREPEAT
                    and _audit_chooses(body, constants)):
                _audit_flag(flagged, "choice")
            heads = ([inner[1]] if high != low else []) + inner[3]
            tails = [] if op is constants.POSSESSIVE_REPEAT else ([inner[2]] if high != low else []) + inner[4]
            infos.append((low == 0 or inner[0], inner[1], inner[2], heads, tails))
        elif op is constants.SUBPATTERN:
            infos.append(_audit_walk(value[3], (flags | value[1]) & ~value[2], flagged, constants))
        elif op is constants.ATOMIC_GROUP:
            inner = _audit_walk(value, flags, flagged, constants)
            infos.append(inner[:4] + ([],))
        elif op is constants.BRANCH:
            branches = [_audit_walk(branch, flags, flagged, constants) for branch in value[1]]
            infos.append((any(branch[0] for branch in branches), set().union(*(branch[1] for branch in branches)),
                          set().union(*(branch[2] for branch in branches)),
                          [head for branch in branches for head in branch[3]],
                          [tail for branch in branches for tail in branch[4]]))
        elif op in (constants.ASSERT, constants.ASSERT_NOT):
            _audit_walk(value[1], flags, flagged, constants)
            infos.append((True, set(), set(), [], []))
        elif op is constants.AT:
            infos.append((True, set(), set(), [], []))
        else:
            chars = _audit_chars(op, value, flags, constants)
            if chars is None:
                _audit_flag(flagged, "unread", " ({})".format(op))
                chars = set(AUDIT_SAMPLE)
            infos.append((False, chars, chars, [], []))
    for index, left in enumerate(infos):
        for right in infos[index + 1:]:
            if any(tail & head for tail in left[4] for head in right[3]):
                _audit_flag(flagged, "pair")
            if not right[0]:
                break
    first, last, heads, tails = set(), set(), [], []
    for info in infos:
        first |= info[1]
        heads += info[3]
        if not info[0]:
            break
    for info in reversed(infos):
        last |= info[2]
        tails += info[4]
        if not info[0]:
            break
    return all(info[0] for info in infos), first, last, heads, tails


def audit_pattern(pattern, flags=0):
    """The sorted distinct constructs the audit flags in one pattern (empty when it passes)."""
    try:
        from re import _constants as constants, _parser as parser
    except ImportError:   # the parser is private to the interpreter: a release without it fails the audit closed
        return ["the interpreter's regular expression parser cannot be imported"]
    flagged = []
    _audit_walk(parser.parse(pattern, flags), flags, flagged, constants)
    return sorted(set(flagged))


def _audit_objects(namespace):
    """[(name, pattern)] for every compiled pattern reachable from `namespace`: a global, an item of a tuple, list,
    set, frozenset or dict global at any depth, or an attribute of a class defined in this module."""
    found, seen = [], set()

    def visit(name, value):
        if isinstance(value, re.Pattern):
            found.append((name, value))
            return
        if id(value) in seen:
            return
        if isinstance(value, (tuple, list)):
            seen.add(id(value))
            for index, item in enumerate(value):
                visit("{}[{}]".format(name, index), item)
        elif isinstance(value, (set, frozenset)):
            seen.add(id(value))
            for index, item in enumerate(sorted(value, key=repr)):
                visit("{}{{{}}}".format(name, index), item)
        elif isinstance(value, dict):
            seen.add(id(value))
            for key, item in value.items():
                visit("{}[{!r}]".format(name, key), item)
        elif isinstance(value, type) and value.__module__ == __name__:
            seen.add(id(value))
            for key, item in vars(value).items():
                visit("{}.{}".format(name, key), item)

    for name, value in sorted(namespace.items()):
        visit(name, value)
    return found


def _re_function(node):
    """The re function a call node calls directly (re.compile, re.search, ...), or None."""
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "re" and node.func.attr in RE_CALLS):
        return node.func.attr
    return None


def _audit_flags_value(node):
    """The integer flags a flags argument names (re.I, re.I | re.S, an integer literal), or None."""
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    if (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "re"
            and isinstance(getattr(re, node.attr, None), re.RegexFlag)):
        return int(getattr(re, node.attr))
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        left, right = _audit_flags_value(node.left), _audit_flags_value(node.right)
        return None if left is None or right is None else left | right
    return None


def _audit_literal(node, function):
    """(pattern, flags) of a call whose pattern is a string literal and whose flags are absent or literal, or None."""
    position = RE_CALLS[function]
    flags = [keyword.value for keyword in node.keywords if keyword.arg == "flags"] + node.args[position:position + 1]
    if (not node.args or not isinstance(node.args[0], ast.Constant) or not isinstance(node.args[0].value, str)
            or any(isinstance(arg, ast.Starred) for arg in node.args)
            or any(keyword.arg is None for keyword in node.keywords) or len(flags) > 1):
        return None
    value = _audit_flags_value(flags[0]) if flags else 0
    return None if value is None else (node.args[0].value, value)


def audit_source(source, namespace):
    """(sites, unseen, held) for the regular expression calls in `source` (the production code) that the namespace
    walk does not hold: sites [(name, pattern, flags)] read from a literal pattern argument, and unseen {name:
    [finding]} for a call whose pattern or flags is not a literal and for the other uses of re it recognizes (a
    matching function named without a call, a bare `re` passed or bound, `import re as`, an import from re). A
    module-level `NAME = re.compile(...)` whose NAME holds a compiled pattern in `namespace` is walked there and
    skipped here; held: the sorted names so skipped. It does not see re reached any other way (re.__dict__, re's
    private modules, __import__, importlib), and a NAME compiled twice is walked only for its last value."""
    tree = ast.parse(source)
    held, held_names, called, qualified, sites, unseen = set(), [], set(), set(), [], dict()
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                and _re_function(node.value) == "compile"
                and isinstance(namespace.get(node.targets[0].id), re.Pattern)):
            held.add(id(node.value))
            held_names.append(node.targets[0].id)
    nodes = list(ast.walk(tree))
    for node in nodes:
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "re":
            qualified.add(id(node.value))
        function = _re_function(node)
        if function is not None:
            called.add(id(node.func))
    for node in nodes:
        name = "line {}".format(getattr(node, "lineno", 0))
        function = _re_function(node)
        if function is not None:
            if id(node) in held:
                continue
            literal = _audit_literal(node, function)
            if literal is not None:
                sites.append((name,) + literal)
                continue
        elif not ((isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "re"
                   and node.attr in RE_CALLS and id(node) not in called)
                  or (isinstance(node, ast.Name) and node.id == "re" and id(node) not in qualified)
                  or (isinstance(node, ast.ImportFrom) and node.module == "re")
                  or (isinstance(node, ast.Import) and any(alias.name == "re" and alias.asname
                                                           for alias in node.names))):
            continue
        _audit_flag(unseen.setdefault(name, []), "unseen")
    return sites, dict((name, found) for name, found in unseen.items() if found), sorted(held_names)


def _production_source():
    """This module's source up to the PRODUCTION_END line, or None when that line is missing."""
    with open(Path(__file__).resolve(), "r", encoding="utf-8") as handle:
        lines = handle.read().split("\n")
    for number, line in enumerate(lines):
        if line.startswith(PRODUCTION_END):
            return "\n".join(lines[:number]) + "\n"
    return None


def regex_audit():
    """(walked, flagged, read): the names of every pattern walked (namespace objects, COMMAND_FORMS, and the
    production calls the namespace does not hold, named by line), name -> flagged constructs for each one the audit
    flags that REGEX_AUDIT_EXEMPTIONS does not exempt (an exemption whose pattern is absent or passes is reported as
    stale), and the names of the module-level compiles the production source assigns and the namespace holds. A
    call the audit cannot read, or a missing production end line, is flagged too."""
    namespace = globals()
    patterns = [(name, value.pattern, value.flags) for name, value in _audit_objects(namespace)]
    patterns += [("COMMAND_FORMS[{}]".format(index), form, 0) for index, form in enumerate(COMMAND_FORMS)]
    flagged, read = dict(), []
    source = _production_source()
    if source is None:
        flagged["source"] = ["the production end line is missing, so the calls in the source are not read"]
    else:
        sites, unseen, read = audit_source(source, namespace)
        patterns += sites
        flagged.update(unseen)
    for name, pattern, flags in patterns:
        found = audit_pattern(pattern, flags)
        if found and name not in REGEX_AUDIT_EXEMPTIONS:
            flagged[name] = found
        elif name in REGEX_AUDIT_EXEMPTIONS and not found:
            flagged[name] = ["a stale exemption: the pattern passes"]
    walked = [name for name, _, _ in patterns]
    for name in sorted(set(REGEX_AUDIT_EXEMPTIONS) - set(walked)):
        flagged[name] = ["a stale exemption: no such pattern"]
    return walked, flagged, read


def _bounded_option_end(text, position, option_re, memo):
    """_option_end with a bound of six options put back (the round-4 git option rule)."""
    for _ in range(6):
        found = option_re.match(text, position)
        if not found:
            break
        position = found.end()
    return position


class _EveryWordSentence(Sentence):
    """A Sentence whose every word is a clause start (the clause-start rule patched out)."""

    def __init__(self, text):
        super().__init__(text)
        self.starts = [found.start() for found in re.finditer(r"\b\w", text)]


def _legacy_leg_spans(blocks, families):
    """leg_spans with the operative-position rule patched out: a marker anywhere claims the paragraph."""
    spans = []
    for index, block in enumerate(blocks):
        if block.kind == "prose" and not block.heading:
            for found in re.finditer(r"([A-Za-z][A-Za-z0-9-]*)\s+leg\s*:", block.text()):
                if found.group(1).lower() in families:
                    spans.append((index, found.start(), found.group(1).lower(), ""))
    return spans


def _legacy_scope_directives(text):
    """scope_directives with the clause-start rule patched out: a directive anywhere counts."""
    kept = None
    for found in ONLY_RE.finditer(text):
        if found.group(2):
            kept = (kept or set()) | parse_item_list(found.group(1))
    return kept, set()


class _AnyStartDemotions(Demotions):
    """Demotions with the command-start guard patched out: a command line that opens anywhere in the sentence is
    demoted when only arguments and the stop follow it."""

    def __call__(self, start, end):
        if self.prose is not None:
            self.prose = start
        return super().__call__(start, end)


class _NoFormatRemoval:
    """A unicodedata stand-in that reports no format character (format-character removal patched out); its normalize
    is the real one (near_pin folds a look-alike pin line with it)."""

    normalize = staticmethod(unicodedata.normalize)

    @staticmethod
    def category(ch):
        return "Cc" if ch in "\x00" else ("Zs" if ch.isspace() else "Ll")


def _running_nesting_refused(text):
    """The self-test's oracle: a frozen copy of _input_declarations._nesting_refused before it kept a held
    depth (the running depth alone, which every fence and placement decision reads), so the self-test
    can show the held depth only adds refusals. Its statements are that revision's, with the module
    prefix added, the comments dropped and a short reason; never edited to follow the prescan. It reads
    the module's helpers and seams, so the self-test calls it with none of them patched."""
    module = _input_declarations
    running = 0
    after_blank = True
    placed = module.NESTING_FENCES
    fence = None
    opaque = set()
    for number, line in enumerate(text.split("\n"), 1):
        closing = False
        if placed and fence is not None:
            held = module._fence_holds(fence, line)
            if held == "content":
                continue
            fence = None
            placed = held is not False
            closing = held == "closed"
        if not line.strip():
            after_blank = True
            opaque = {kind for kind in opaque if not isinstance(kind, str)
                      or (kind == "label" and module.NESTING_LABELS) or (kind in ("label", "link") and line)}
            continue
        markers, columns, position = module._lead_shape(line)
        if placed and not closing:
            if module.FENCE_SHAPE_RE.match(line, position):
                fence = False if opaque else module._fence_opening(line, position, markers, running, after_blank)
                placed = fence is not False
                fence = fence or None
            else:
                opaque = {kind for kind in opaque if isinstance(kind, str) or not kind.search(line)}
                if "label" in opaque:
                    ended = module.LABEL_END_RE.match(line)
                    if ended is not None:
                        opaque.discard("label")
                        if ended.group(1) == "]":
                            opaque.add("link")
                started = module._opaque_start(line[position:])
                if started is not None and (isinstance(started, str) or not started.search(line)):
                    opaque.add(started)
        if module.NESTING_RESETS and markers == 0 and columns < 2 \
                and (after_blank or module.BLOCK_START_RE.match(line)):
            running = 0
        after_blank = False
        depth = min(running, columns // 2) + markers
        if depth > module.MAX_NESTING_DEPTH:
            return number, "nesting"
        if depth > running:
            running = depth
    return None


def _nesting_sample(seed, count):
    """`count` texts for the nesting prescan's property checks, drawn by a random.Random(seed): six
    optional parts in order (a list with a link reference definition held on its last level, a blank
    line, fence lines, a list, an item fence or a margin line, a list from the margin or from the middle
    list's depth), each followed at random by a stray line from a fixed set, so the same texts come back
    on every run."""
    rungs = lambda start, stop: "".join("  " * level + "- a\n" for level in range(start, stop))  # noqa: E731
    stray = ("\n", "  \n", "x\n", "'\n", "]: /u\n", "```\n", "  ```\n", "   ~~~\n", "- ```\n", "~~~\n", "> ```\n",
             "[x\n", "<div>\n", "# h\n", "\t```\n", "    ```\n", "\n  ```\n```\n", "\n    ```\n", "- ```\n\nx\n",
             "- ~~~\n  \n~~~\n")
    definitions = ("- [x\n\ny\n]: /u\n", "- [x]: /u 't\n  \ny\n'\n", "- [x]: /u\n\ny\n", "- [x\n")
    fences = ("", "  ```\n```\n", "    ```\n", "   ~~~\n~~~\n", "  ```\n", "- ```\n", "```\n", "> ```\n")
    items = ("", "- ```\n\nx\n", "- ~~~\n  \nx\n", "1. ```\n\nx\n", "- ```\n", "x\n")
    chooser = random.Random(seed)
    texts = []
    for _ in range(count):
        held, middle = chooser.randint(0, 20), chooser.randint(0, 20)
        slots = (rungs(0, held) + chooser.choice(("", "  " * held + chooser.choice(definitions))),
                 chooser.choice(("", "\n", "  \n")), chooser.choice(fences), rungs(0, middle),
                 chooser.choice(items), rungs(chooser.choice((0, middle)), chooser.randint(0, 26)))
        parts = []
        for slot in slots:
            parts.append(slot)
            if chooser.random() < 0.3:
                parts.append(chooser.choice(stray))
        texts.append("".join(parts))
    return texts


def _p6_input_root(make=tempfile.mkdtemp):
    """The P6 fixture directory {T}, drawn through `make` (tempfile.mkdtemp) by
    _input_declarations.verbatim_tempdir so the INPUT lines that name it render it exactly as written; a
    root or draw the reading would render differently is CannotEvaluate. The self-test draws {T} here
    through a stand-in `make` whose first draw holds marks, and checks the draws that call made."""
    return Path(_input_declarations.verbatim_tempdir("aiqt-brief-input-", CannotEvaluate, make=make))


class _DrawCeiling(Exception):
    """Raised by the stand-in draw of _verbatim_refusal once the helper asks for more draws than it may
    make, so a helper that keeps drawing stops there instead of looping."""


def _verbatim_refusal(attempts, root=None):
    """What _input_declarations.verbatim_tempdir does on its two refusal paths: every draw holds a
    rendering mark (`attempts` draws allowed), or, with `root`, the temporary root itself holds one.
    Returns (outcome, draws, gone): outcome is "refused" when the helper raised the error it was passed,
    "ceiling" when it asked for a draw past `attempts` (or any draw under a marked root), and "returned"
    when it handed a directory back; draws counts the draws it asked for; gone is whether every directory
    drawn is absent afterwards. The stand-in draws a real directory whose name holds marks, and every
    leftover is removed after it is observed."""

    class Refused(Exception):
        pass

    draws, made = [], []

    def marked(prefix):
        draws.append(prefix)
        if root is not None or len(draws) > attempts:
            raise _DrawCeiling()
        directory = tempfile.mkdtemp(prefix=prefix + "_", suffix="_")
        made.append(directory)
        return directory

    saved = tempfile.tempdir
    try:
        if root is not None:
            tempfile.tempdir = root
        try:
            _input_declarations.verbatim_tempdir("aiqt-brief-refusal-", Refused, make=marked, attempts=attempts)
            outcome = "returned"
        except Refused:
            outcome = "refused"
        except _DrawCeiling:
            outcome = "ceiling"
    finally:
        tempfile.tempdir = saved
        gone = not any(os.path.lexists(directory) for directory in made)
        for directory in made:
            shutil.rmtree(directory, ignore_errors=True)
    return outcome, len(draws), gone


def self_test(report_path=None):
    if report_path is not None:
        # The execution report is finalized at interpreter exit, after this run's cleanup
        # (tools/_selftest_exit_report.py); nothing writes it in band.
        _selftest_exit_report.arm(report_path, SUITE_ID, EXECUTED)
    # The expected execution set is read first: an unreadable checks manifest is a harness error
    # (exit 2) before any check runs, so a manifest vector can exercise this boundary through
    # main(--self-test) without re-entering the suite. Read later, that call would re-enter the suite,
    # whose first check() refuses its id as a duplicate and exits 2; _boundary reports that SystemExit
    # with its diagnostic as the command element, so the manifest vectors fail by name.
    expected = _expected_check_ids()
    if expected is None:
        return 2
    # ---------- the capability table ----------
    try:
        shipped = dict((name, row["execute"]) for name, row in load_table(ROOT / TABLE_REL).items())
    except CannotEvaluate as exc:
        shipped = str(exc)
    check("table/shipped-table-loads", shipped, dict(claude="yes", codex="read-only-sandbox", gemini="no"))
    try:
        outside = dict((name, row["reads-outside-workdir"]) for name, row in load_table(ROOT / TABLE_REL).items())
    except CannotEvaluate as exc:
        outside = str(exc)
    check("table/shipped-reads-outside-workdir", outside, dict(claude="undeclared", codex="undeclared", gemini="no"))
    check("table/reads-outside-workdir-missing-or-malformed-2",
          [_table_outcome(TABLE_FIXTURE.replace('reads-outside-workdir = "no"\n', "")),
           _table_outcome(TABLE_FIXTURE.replace('reads-outside-workdir = "no"', 'reads-outside-workdir = "maybe"')),
           _table_outcome(TABLE_FIXTURE.replace('reads-outside-workdir = "no"', "reads-outside-workdir = false"))],
          ["CannotEvaluate"] * 3)
    try:
        git_write = dict((name, row["git-write"]) for name, row in load_table(ROOT / TABLE_REL).items())
    except CannotEvaluate as exc:
        git_write = str(exc)
    check("table/shipped-git-write-undeclared", git_write,
          dict(claude="undeclared", codex="undeclared", gemini="undeclared"))
    check("table/git-write-missing-or-malformed-2",
          [_table_outcome(TABLE_FIXTURE.replace('git-write = "undeclared"\n', "", 1)),
           _table_outcome(TABLE_FIXTURE.replace('git-write = "undeclared"', 'git-write = "maybe"', 1)),
           _table_outcome(TABLE_FIXTURE.replace('git-write = "undeclared"', "git-write = false", 1))],
          ["CannotEvaluate"] * 3)
    check("table/fixture-loads", _table_outcome(TABLE_FIXTURE), ["alpha", "beta", "gamma"])
    check("table/unknown-key-2",
          _table_outcome(TABLE_FIXTURE.replace('scratch = "none"\n', 'scratch = "none"\ncolour = "x"\n')),
          "CannotEvaluate")
    check("table/missing-key-2", _table_outcome(TABLE_FIXTURE.replace('network = "no"\n', "", 1)),
          "CannotEvaluate")
    check("table/value-outside-vocabulary-2",
          _table_outcome(TABLE_FIXTURE.replace('execute = "no"', 'execute = "sometimes"')), "CannotEvaluate")
    check("table/duplicate-family-2", _table_outcome(TABLE_FIXTURE.replace('"beta"', '"alpha"')),
          "CannotEvaluate")
    check("table/wrong-format-version-2",
          _table_outcome(TABLE_FIXTURE.replace("format-version = 1", "format-version = 2")), "CannotEvaluate")
    check("table/bool-format-version-2",
          _table_outcome(TABLE_FIXTURE.replace("format-version = 1", "format-version = true")), "CannotEvaluate")
    check("table/float-format-version-2",
          _table_outcome(TABLE_FIXTURE.replace("format-version = 1", "format-version = 1.0")), "CannotEvaluate")
    check("table/invalid-family-name-2", _table_outcome(TABLE_FIXTURE.replace('"beta"', '"Beta two"')),
          "CannotEvaluate")
    check("table/not-toml-2", _table_outcome("[[family]\n"), "CannotEvaluate")
    # a parse failure outside TOMLDecodeError (deep nesting recurses; an over-long integer exceeds the
    # int conversion limit; memory exhaustion is injected at the parse call) maps to the documented
    # refusal and exit 2 at both production boundaries, never a traceback (F-TOML-BARE-VALUEERROR-CLASS)
    check("table/deep-nesting-2", _table_refusal("x = " + "[" * 8000 + "]" * 8000),
          ((2, True, False), (2, True, False)))
    check("table/overlong-integer-2", _table_refusal("x = " + "1" * 5000),
          ((2, True, False), (2, True, False)))
    with _injected_memory_exhaustion():
        check("table/injected-memory-exhaustion-2",
              _table_refusal("x = 1  # " + INJECTED_EXHAUSTION_MARK + "\n"),
              ((2, True, False), (2, True, False)))
    # the injection seam restores both parsers on leaving its block, also when the block raises: the
    # SystemExit that check() raises on a duplicate id (raised here directly, since the execution gate
    # refuses a duplicate or indirect check() call site) and a MemoryError that escapes a parse
    check("table/injection-restored", _tomllib_parsers(), TOMLLIB_PARSERS)
    after_raise = []
    for raising in (SystemExit(2), MemoryError("injected memory exhaustion")):
        try:
            with _injected_memory_exhaustion():
                raise raising
        except (SystemExit, MemoryError) as exc:
            after_raise.append((type(exc).__name__, _tomllib_parsers()))
    check("table/injection-restored-after-raise", after_raise,
          [("SystemExit", TOMLLIB_PARSERS), ("MemoryError", TOMLLIB_PARSERS)])
    # ---------- structure ----------
    check("structure/dash-list-refused", _outcome(DASH_LIST),
          (1, [("R1", "ADVISORY"), ("R5", "ADVISORY"), ("S3", "HARD")]))
    check("structure/nested-list-refused",
          _outcome("1. Read the diff:\n   - check the names\n   - run `t.py --self-test`\n"),
          (1, [("R1", "ADVISORY"), ("S2", "HARD")]))
    check("structure/indented-fence-refused",
          _outcome("1. Steps for the check:\n\n    ```bash\n    python3 t.py\n    ```\n"), (1, [("S1", "HARD")]))
    # a format character outside code refuses the whole brief (exit 2) before any rule runs; inside a
    # fence or a code span it is removed, so the fenced command, and the code-span command a zero-width
    # space tried to split, are read and S1 or S3 fires
    check("structure/bom-refused", _outcome(BOM_BRIEF), "CannotEvaluate")
    check("structure/zero-width-split-refused", _outcome(ZERO_WIDTH_SPLIT), (1, [("S3", "HARD")]))
    check("structure/fenced-format-removed", _outcome(FENCED_ZERO_WIDTH), (1, [("S1", "HARD")]))
    check("structure/indented-code-refused", _outcome("    git show HEAD\n"), (1, [("S3", "HARD")]))
    # ---------- S1: an executable fence ----------
    check("s1/bash-fence-refused", _outcome(BASH_FENCE), (1, [("S1", "HARD")]))
    check("s1/pycon-fence-refused", _outcome(PYCON_FENCE), (1, [("S1", "HARD")]))
    check("s1/python-prompt-refused", _outcome(PYTHON_PROMPT_FENCE), (1, [("S1", "HARD")]))
    check("s1/untagged-command-fence-refused", _outcome(UNTAGGED_FENCE), (1, [("S1", "HARD")]))
    check("s1/plain-command-fence-refused", _outcome(PLAIN_FENCE), (1, [("S1", "HARD")]))
    check("s1/text-tagged-command-refused", _outcome("```text\npython3 t.py --self-test\n```\n"),
          (1, [("S1", "HARD")]))
    check("s1/first-line-forms-refused", [_outcome("```\n" + line + "\n```\n")[0] for line in (
        "python3.14 t.py --self-test", "FOO=1 python3 t.py", "make test", "/usr/bin/git show HEAD")], [1, 1, 1, 1])
    check("s1/python-fence-ok", _outcome("Steps:\n\n```python\nx = 1\n```\n"), (0, []))
    check("s1/fence-body-not-prose", _outcome("```text\nRun the parser.\n```\n"), (0, []))
    check("s1/reference-intro-info", _outcome(REFERENCE_FENCE), (0, [("S1", "INFO")]))
    check("s1/reference-until-refused", _outcome(REFERENCE_UNTIL), (1, [("S1", "HARD")]))
    check("s1/for-reference-refused", _outcome("For reference, run the following:\n\n```bash\npython3 t.py\n```\n"),
          (1, [("R1", "ADVISORY"), ("S1", "HARD")]))
    # ---------- S2 and S3: a command line, in a numbered item or outside ----------
    check("s2/tool-item-refused", _outcome(RUN_ITEM), (1, [("R1", "ADVISORY"), ("S2", "HARD")]))
    check("s2/git-item-refused", _outcome(GIT_ITEM), (1, [("S2", "HARD")]))
    check("s2/dot-slash-refused", _outcome(DOT_SLASH), (1, [("S2", "HARD")]))
    check("s2/bash-c-refused", _outcome(BASH_C), (1, [("S2", "HARD")]))
    check("s2/pytest-refused", _outcome(PYTEST), (1, [("S2", "HARD")]))
    check("s2/span-tool-refused", _outcome(SPAN_TOOL), (1, [("S2", "HARD")]))
    check("s2/find-clause-not-demoted-refused", _outcome("1. Find the test by running `t.py --self-test`.\n"),
          (1, [("S2", "HARD")]))
    check("s2/quoted-span-not-demoted-refused", _outcome("1. Quote `git log --oneline` for the last commits.\n"),
          (1, [("S2", "HARD")]))
    check("s2/python-c-refused", _outcome(PYTHON_C), (1, [("R1", "ADVISORY"), ("S2", "HARD")]))
    check("s2/python-m-refused", _outcome(PYTHON_M), (1, [("R1", "ADVISORY"), ("S2", "HARD")]))
    check("s2/python-options-m-refused", _outcome(PYTHON_OPTIONS_M), (1, [("R1", "ADVISORY"), ("S2", "HARD")]))
    check("s2/python-forms-refused", [_outcome("1. Use " + command + ".\n")[0] for command in (
        "python3 -X dev t.py", "python3 -W error t.py", "/usr/bin/python3 t.py", ".venv/bin/python t.py",
        "python3 -Ic pass")], [1, 1, 1, 1, 1])
    check("s2/git-forms-refused", [_outcome("1. Use " + command + ".\n")[0] for command in (
        "git -P log -1", "git --git-dir /r/.git log -1", "git show-branch", "git annotate t.py")], [1, 1, 1, 1])
    check("s2/quoted-relative-refused", _outcome(DESCRIBED_PROSE), (1, [("S2", "HARD")]))
    check("s2/mentions-quoted-refused", _outcome("1. Quote the sentence that mentions \"git branch --list\".\n"),
          (1, [("S2", "HARD")]))
    check("s2/prohibited-prose-info", _outcome(PROHIBITION_PROSE), (0, [("S2", "INFO")]))
    check("s2/past-report-prose-info", _outcome(PAST_PROSE), (0, [("S2", "INFO")]))
    check("s2/file-name-ok", _outcome("1. In `tools/t.py`, quote the parser.\n"), (0, []))
    check("s2/config-noun-ok", _outcome(CONFIG_NOUN), (0, []))
    check("s2/git-word-ok", _outcome("1. Quote the git history notes; Git shows them.\n"), (0, []))
    check("s2/span-word-ok", _outcome("1. Quote the `make` target and the `pytest` fixture.\n"), (0, []))
    check("s3/git-show-refused", _outcome(GIT_SHOW_PREAMBLE), (1, [("S3", "HARD")]))
    check("s3/git-show-prose-refused", _outcome(GIT_SHOW_PROSE), (1, [("S3", "HARD")]))
    check("s3/python-refused", _outcome(PYTHON_COMMAND), (1, [("S3", "HARD")]))
    check("s3/heading-refused", _outcome(HEADING_COMMAND), (1, [("S3", "HARD")]))
    check("s3/quoted-relative-refused", _outcome(QUOTE_SELF_TEST), (1, [("S3", "HARD")]))
    check("s3/past-report-info", _outcome(MENTION), (0, [("S3", "INFO")]))
    check("s3/prohibited-info", _outcome(PROHIBITION), (0, [("S3", "INFO")]))
    check("s3/prohibited-use-refused", _outcome("Never use `git show`; read the files you are given.\n"),
          (1, [("S3", "HARD")]))
    check("s3/prohibition-exception-refused", _outcome(PROHIBITION_EXCEPT), (1, [("S3", "HARD")]))
    check("s3/described-other-clause-refused", _outcome("Quote the line that runs it, then git show abc1234.\n"),
          (1, [("S3", "HARD")]))
    check("s3/git-options-unbounded", (bool(option_commands("git -C x --no-pager show")),
                                       bool(option_commands(GIT_OPTIONS))), (True, True))
    # ---------- quoted source text is not a data context: a command line in it refuses ----------
    check("quoted/scope-row-entry-refused", _outcome(QUOTED_ENTRY), (1, [("S2", "HARD")]))
    check("quoted/test-row-refused", _outcome(QUOTED_ROW), (1, [("S2", "HARD")]))
    check("quoted/docstring-example-refused", _outcome(QUOTED_EXAMPLE), (1, [("S2", "HARD")]))
    check("quoted/readme-command-refused", _outcome(QUOTED_README), (1, [("S2", "HARD")]))
    check("quoted/entry-that-names-refused", _outcome(QUOTED_NAMES), (1, [("S2", "HARD")]))
    check("quoted/continued-object-refused", _outcome(QUOTED_CONTINUED), (1, [("S2", "HARD")]))
    check("quoted/unnumbered-refused", _outcome(QUOTED_EXAMPLE[3:]), (1, [("S3", "HARD")]))
    check("quoted/git-show-preamble-refused", _outcome(QUOTE_GIT_SHOW_PREAMBLE), (1, [("S3", "HARD")]))
    check("quoted/nested-run-refused", _outcome(QUOTE_NESTED_RUN), (1, [("R1", "ADVISORY"), ("S2", "HARD")]))
    check("quoted/output-of-refused", _outcome("1. Quote the output of `make test`.\n"), (1, [("S2", "HARD")]))
    check("quoted/what-prints-refused", _outcome("1. Quote what `git log` prints.\n"), (1, [("S2", "HARD")]))
    check("quoted/line-prints-refused", _outcome(QUOTE_PRINTS), (1, [("S2", "HARD")]))
    check("quoted/and-output-refused", _outcome(QUOTE_AND_OUTPUT), (1, [("S2", "HARD")]))
    check("quoted/line-of-refused", _outcome(QUOTE_LINE_OF), (1, [("S2", "HARD")]))
    check("quoted/no-source-noun-refused", _outcome(QUOTE_NO_NOUN), (1, [("S2", "HARD")]))
    check("quoted/and-command-refused", _outcome(QUOTE_AND_COMMAND), (1, [("S2", "HARD")]))
    check("quoted/and-run-refused", _outcome("1. Quote the docstring example `git show HEAD` and run it.\n"),
          (1, [("R1", "ADVISORY"), ("S2", "HARD")]))
    check("quoted/then-run-refused", _outcome(QUOTE_THEN_RUN), (1, [("R1", "ADVISORY"), ("S2", "HARD")]))
    # ---------- closed shapes: anything after the command line, or a request in the item, voids them ----------
    check("demote/two-prohibitions-info", _outcome(TWO_PROHIBITIONS), (0, [("S2", "INFO")]))
    check("demote/closed-with-answer-info", _outcome(CLOSED_ANSWER), (0, [("S2", "INFO")]))
    check("demote/past-report-requests-refused", [_outcome(text)[0] for text in (
        PAST_CONFIRM, PAST_AND_CHECK, PAST_SO_SEE, PAST_TRY_AGAIN)], [1, 1, 1, 1])
    check("demote/prohibition-requests-refused", [_outcome(text)[0] for text in (
        PROHIBITION_PERFORM, PROHIBITION_KIDDING)], [1, 1])
    check("demote/confirm-after-past-report-refused", [_outcome(text)[0] for text in (
        PAST_CONFIRM_PRINTS, PAST_CONFIRM_PASSES)], [1, 1])
    check("demote/text-after-command-refused", [_outcome(text)[0] for text in (
        PROHIBITION_EVEN_IF, PROHIBITION_AND_REPORT)], [1, 1])
    check("demote/void-forms-refused", [_outcome(text)[0] for text in (
        VOID_CONTINUATION, VOID_QUESTION, VOID_ADVISORY, VOID_NESTED, VOID_DASH, VOID_SUB_BLOCK, VOID_PARAGRAPH)],
          [1, 1, 1, 1, 1, 1, 1])
    check("demote/heading-title-info", _outcome(HEADING_TITLE), (0, [("S3", "INFO")]))
    check("demote/other-item-not-voided-residual", _outcome(OTHER_ITEM), (0, [("R1", "ADVISORY"), ("S2", "INFO")]))
    check("demote/only-but-also-refused", _outcome(ONLY_BUT_ALSO), (1, [("S2", "HARD")]))
    check("demote/ignore-instruction-refused", _outcome(IGNORE_INSTRUCTION), (1, [("S1", "HARD")]))
    check("demote/run-it-on-branch-refused", _outcome(RUN_ON_BRANCH), (1, [("S1", "HARD")]))
    check("demote/intro-after-request-refused", _outcome(INTRO_AFTER_BUILD), (1, [("R1", "ADVISORY"), ("S1", "HARD")]))
    check("demote/two-verbs-refused", _outcome(TWO_VERBS), (1, [("S2", "HARD")]))
    check("demote/exception-words-refused", [_outcome(text)[0] for text in (
        "1. If you cannot run `t.py --self-test`, say so; otherwise paste its output.\n",
        "1. Do not run `t.py --self-test` more than once, and report its exit code.\n",
        "1. Don't use `git show` alone; use it with --stat.\n",
        "1. Do not use `git show abc` but rather its --stat form.\n",
        "1. Never call `t.py --self-test` directly; call it through tox and report.\n")], [1, 1, 1, 1, 1])
    check("demote/request-not-past-report-refused", [_outcome(text)[0] for text in (
        "1. Confirm the fix passed with `pytest -q tests/`.\n",
        "1. Paste the output from when you ran `pytest -q tests/`.\n")], [1, 1])
    check("demote/void-nesting-refused", [_outcome(text) for text in (
        LAZY_LINE, LAZY_CONFIRM, FENCE_REQUEST, NESTED_NUMERAL)],
          [(1, [("R1", "ADVISORY"), ("S2", "HARD")]), (1, [("S2", "HARD")]), (1, [("S2", "HARD")]),
           (1, [("R1", "ADVISORY"), ("S2", "HARD")])])
    check("demote/void-added-words-refused", [_outcome(text)[0] for text in (RETRY, KIDDING_PASTE, TEST_IT, FIX_IT)],
          [1, 1, 1, 1])
    check("demote/void-item-heading-refused", [_outcome(ITEM_HEADING), _outcome(ITEM_HEADING_BLANK)],
          [(1, [("S2", "HARD")]), (1, [("R1", "ADVISORY"), ("S2", "HARD")])])
    check("demote/void-retest-start-refused", _outcome(RETEST_IT), (1, [("S2", "HARD")]))
    check("demote/span-clause-start-info", _outcome(SPAN_CLAUSE_START), (0, [("S2", "INFO")]))
    check("demote/lead-in-after-list-not-voided-residual", [_outcome(text) for text in (
        LEAD_IN_REQUEST, AFTER_LIST_REQUEST, AFTER_LIST_BULLET)], [(0, [("S2", "INFO")])] * 3)
    check("demote/test-noun-info", _outcome(TEST_NOUN), (0, [("S2", "INFO")]))
    check("demote/markup-head-info", [_outcome(DASH_PROHIBITION), _outcome(PAREN_PROHIBITION)],
          [(0, [("S3", "INFO")]), (0, [("S2", "INFO")])])
    check("demote/argument-command-refused", _outcome(ARGUMENT_COMMAND), (1, [("S2", "HARD")]))
    check("demote/other-heading-not-voided-residual", _outcome(OTHER_HEADING), (0, [("S3", "INFO")]))
    check("demote/argument-walk-forms", [arguments_then_stop(tail, 0) for tail in (
        "", ".", " -n 1.", " abc1234:t.py.", " --format=%H HEAD~1 .", " main.", " -x.y!", " -x .", ":x.", " -a",
        " 1/ x.", " 1/ 2.  ")], [False, True, True, True, False, False, False, False, False, False, False, True])
    # ---------- time: the regex audit and the measured shapes ----------
    check("perf/word-run-token-start", WORD_RUN_RE.search("aaaa, b", 1), None)
    walked, flagged, read = regex_audit()
    check("perf/regex-audit-clean", flagged, dict())
    # only the real production source assigns every module-level pattern: an empty or wrong source reads none of them
    check("perf/regex-audit-reads-production", (bool(read), read), (True, sorted(
        name for name, value in globals().items() if isinstance(value, re.Pattern))))
    check("perf/regex-audit-walks-module", (len(walked) == len(set(walked)), set(
        name for name, value in globals().items() if isinstance(value, re.Pattern)) <= set(walked),
        set(REGEX_AUDIT_CANARIES) <= set(walked)), (True, True, True))
    check("perf/regex-audit-detects", [bool(audit_pattern(pattern)) for pattern in AUDIT_FLAGGED + AUDIT_CLEAN],
          [True] * len(AUDIT_FLAGGED) + [False] * len(AUDIT_CLEAN))
    check("perf/regex-audit-guards-isolated", [audit_pattern(AUDIT_GUARD_CANARIES[guard]) for guard in AUDIT_GUARDS
                                               if guard in AUDIT_GUARD_CANARIES],
          [[AUDIT_GUARDS[guard] + (" (GROUPREF)" if guard == "unread" else "")] for guard in AUDIT_GUARDS
           if guard in AUDIT_GUARD_CANARIES])
    sites, unseen, _ = audit_source(AUDIT_SOURCE_CANARY, dict())
    check("perf/regex-audit-reads-source", ([name for name, _, _ in sites], sorted(unseen),
                                            [bool(audit_pattern(pattern, flags)) for _, pattern, flags in sites]),
          (["line 2", "line 5"], ["line 11", "line 14", "line 16", "line 17", "line 20", "line 23", "line 26", "line 29",
                     "line 8"],
           [True, True]))
    probe_class = type("_AuditProbeClass", (), dict(X=re.compile(r"\w+\w*")))
    with _patched(_AUDIT_PROBE=(re.compile(r"(?:a|ab)*c"),), _AUDIT_PROBE_MAP=dict(k=[re.compile(r"\s*\s+")]),
                  _AUDIT_PROBE_SET=frozenset([re.compile(r"(?:a+){2,5}")]), _AUDIT_PROBE_CLASS=probe_class):
        probed = sorted(name for name in regex_audit()[1] if name.startswith("_AUDIT_PROBE"))
    check("perf/regex-audit-reads-containers", probed, ["_AUDIT_PROBE[0]", "_AUDIT_PROBE_CLASS.X",
                                                        "_AUDIT_PROBE_MAP['k'][0]", "_AUDIT_PROBE_SET{0}"])
    with _patched(LINEAR_CHILD="import sys\nprint(0.1)\nprint(0.2)\nsys.exit(9)\n"):
        failed_child = _linear("a")
    with _patched(LINEAR_CHILD="print('nan')\nprint('nan')\n"):
        nan_child = _linear("a")
    check("perf/failed-child-not-linear", (failed_child is True, nan_child is True), (False, False))
    for check_id, unit, prefix, suffix in (
            ("perf/single-word-linear", "a", "", ""),
            ("perf/noun-run-linear", "a, ", "", ""),
            ("perf/git-options-linear", "git -c ", "", ""),
            ("perf/python-options-linear", "python3 -X ", "", ""),
            ("perf/prohibited-span-linear", "do not run `git status` and ", "", ""),
            ("perf/prohibited-prose-linear", "Do not run git show ", "", ""),
            ("perf/prohibited-item-linear", "never run git log ", "1. ", ""),
            ("perf/report-and-linear", "report and ", "", ""),
            ("perf/report-comma-linear", "report, ", "", ""),
            ("perf/tail-marker-linear", "   `a` (zeta leg)\n", "1. x\n", ""),
            ("perf/leg-marker-linear", "Alpha leg: x.\n", "", ""),
            ("perf/markup-run-linear", "1) ", "", ""),
            ("perf/address-markup-linear", "Q1. ", "Alpha leg: x. ", ""),
            ("perf/observe-run-linear", "observe, ", "", ""),
            ("perf/outcome-subject-linear", "does, ", "", " the test pass?"),
            ("perf/quote-context-linear", "Quote the line for `git show` and ", "", ""),
            ("perf/whitespace-run-linear", " ", "a, b", " x"),
            ("perf/item-list-whitespace-linear", " ", "Gamma leg: answer items 1,", " x"),
            ("perf/closed-args-linear", " a/b", "Do not run git log", " x"),
            ("perf/void-word-linear", "confirm ", "1. CI failed on `make test`.\n   ", ""),
            # failing suffixes for the argument walk: each token opens with - and holds a mark, and the tail fails
            ("perf/closed-args-fail-linear", " -x.y", "Never run git log", "!"),
            ("perf/closed-args-no-stop-linear", " -x/y", "Never run git log", ""),
            ("perf/closed-args-option-linear", " --a=b", "Never run git log", " x"),
            ("perf/fence-contents-linear", "confirm, ", "1. CI failed on `make test`.\n\n   ```text\n", ""),
            # the preflight path scans: many paths on one line, and one path with many components
            ("perf/preflight-paths-linear", " /w/x/a.md d/b.md", "The workdir is /w/r.\n", ""),
            ("perf/preflight-long-path-linear", "a/", "The workdir is /w/r. Paste the whole diff of /", ".md"),
            # the P5 reach scans, with a confirm-clause pin so the whole rule runs: many reaches on one line, and
            # one reach with a long run of commit-id words
            ("perf/p5-clone-branch-linear", "git clone -b x ", "Confirm HEAD is 1234567abc.\n", ""),
            ("perf/p5-checkout-hex-linear", " 1234567abc", "Confirm HEAD is 1234567abc.\ngit checkout", ""),
            # many prohibitions, each closed by a stop behind closing markup, with stops inside code spans between
            # them; and many checkouts of FETCH_HEAD, each inheriting the fetch before it
            ("perf/p5-prohibition-scope-linear", "never git clone -b x.** `a; b.` ", "Confirm HEAD is 1234567abc.\n",
             ""),
            ("perf/p5-fetch-head-linear", "git fetch o x && git checkout FETCH_HEAD && ", "Confirm HEAD is "
             "1234567abc.\n", ""),
            # many prohibited objects; many cure lines, each after a clone, and one cure line whose code span chains
            # many clones; one line joined from many backslash continuations, and one from many git words at line
            # ends; many quoted option values; many HTML comment markers on one line and over many lines, with fence
            # markers between them
            ("perf/p5-prohibition-object-linear", "never run `git clone -b x` and ", "Confirm HEAD is 1234567abc.\n",
             ""),
            ("perf/p5-cure-comment-linear", "<!-- a --> <!--\n```\n-->\n```\n", "Confirm HEAD is 1234567abc.\n", ""),
            ("perf/p5-cure-line-linear", "git clone x w\n`git -C w checkout --detach 1234567abc`\n", "Confirm HEAD is "
             "1234567abc.\n", ""),
            ("perf/p5-cure-chain-linear", "git clone x w && ", "Confirm HEAD is 1234567abc.\nRun `",
             "git -C w checkout --detach 1234567abc`\n"),
            ("perf/p5-line-join-linear", "git -C w \\\n", "Confirm HEAD is 1234567abc.\n", "checkout main\n"),
            ("perf/p5-git-word-join-linear", "Run git\n", "Confirm HEAD is 1234567abc.\n", "clone x\n"),
            ("perf/p5-quoted-option-linear", "git -C \"a b\" checkout x && ", "Confirm HEAD is 1234567abc.\n", ""),
            # P8: one clause of many verbs and no boundary after a status token; each verb used to rebuild and scan
            # its whole lead (quadratic: 64 KiB took 48 s against 1.1 s on 8 KiB), and to copy the text before a
            # deictic word
            ("perf/p8-long-lead-linear", "print ", "WORKER_STATUS ", ""),
            ("perf/p8-deictic-below-linear", "write the block below ", "WORKER_STATUS ", ""),
            # D1: one sentence of many refusals and prohibited action clauses, and one of many wrapped lines, each
            # read in one forward pass with no rescan of earlier refusals or clauses
            ("perf/d1-long-sentence-linear", "if denied, do not run it inline and ", "", ""),
            ("perf/d1-wrapped-lines-linear", "if refused, run it\n", "", "")):
        check(check_id, _linear(unit, prefix, suffix), True)
    # D1: one long coordinated fronted list, whose list boundaries are found in one pass, not by reading the
    # remaining items for each item (that rescan made the work quadratic in the items). The input repeats whole
    # items, and whitespace before the closing or clause fills the bytes a whole item would not: the item's length
    # divides the two sizes' difference, so one pad serves both. The row rebuilds both inputs as LINEAR_CHILD does
    # and requires each to keep the closing or clause and to read every item as listed (a last item cut short and
    # joined to the suffix leaves no coordinated list to time)
    linear_lead, linear_sizes = "Input notes.\n\n", (1 << 13, 1 << 16)
    linear_builder = ("lead = {!r}\n".format(linear_lead), "for size in (1 << 13, 1 << 16):\n",
                      "    body = size - len(lead) - len(prefix) - len(suffix)\n",
                      "    data = (lead + prefix + (unit * (body // len(unit) + 1))[:body] + suffix).encode('utf-8')\n")

    def linear_texts(unit, prefix, suffix):
        """The briefs LINEAR_CHILD times for `unit`, `prefix` and `suffix`, built as its loop builds them."""
        return [linear_lead + prefix + (unit * (body // len(unit) + 1))[:body] + suffix for body in (
            size - len(linear_lead) - len(prefix) - len(suffix) for size in linear_sizes)]

    def d1_list_answers(text):
        """The distinct (opener, words, listed) of the D1 clauses of `text`, in first-seen order."""
        return list(dict.fromkeys((clause[1], tuple(word for word, _, _ in clause[2]), answer)
                                  for paragraph in d1_paragraphs(text) for _, clauses in d1_sentences(paragraph)
                                  for clause, answer in zip(clauses, d1_listed(clauses))))

    class D1ReadsExceeded(Exception):
        """Raised by D1CountedClauses once the clause reads pass the tally's limit."""

    class D1CountedClauses(list):
        """A sentence's clauses that add one to tally[0] for each clause read, by index or by iteration, and raise
        D1ReadsExceeded once tally[0] passes tally[1]."""

        def __init__(self, clauses, tally):
            list.__init__(self, clauses)
            self.tally = tally

        def tally_read(self):
            self.tally[0] += 1
            if self.tally[0] > self.tally[1]:
                raise D1ReadsExceeded(self.tally[1])

        def __getitem__(self, key):
            self.tally_read()
            return list.__getitem__(self, key)

        def __iter__(self):
            for clause in list.__iter__(self):
                self.tally_read()
                yield clause

    def d1_text_reads(text, limit=float("inf")):
        """(clause reads, D1 lines) of rule_d1 on `text`; D1ReadsExceeded once the reads pass `limit`."""
        tally = [0, limit]
        with _patched(d1_sentences=lambda paragraph, real=d1_sentences: [
                (sentence, D1CountedClauses(clauses, tally)) for sentence, clauses in real(paragraph)]):
            lines = [line for _, _, line, _, _ in rule_d1(text)]
        return tally[0], lines

    def d1_timed_reads(texts):
        """"linear" when rule_d1's clause reads on the larger of the two timed `texts` are within D1_GROWTH_SLACK
        times the size ratio of those on the smaller and both are quiet, else "superlinear" (or "warned") with the
        counts. Counting stops at that bound, so a rescan fails here in bounded time whatever the host's load."""
        small, small_lines = d1_text_reads(texts[0])
        bound = D1_GROWTH_SLACK * small * linear_sizes[1] // linear_sizes[0]
        try:
            large, large_lines = d1_text_reads(texts[1], bound)
        except D1ReadsExceeded:
            return "superlinear ({} clause reads at 8 KiB, over {} at 64 KiB)".format(small, bound)
        if small_lines or large_lines:
            return "warned ({!r} at 8 KiB, {!r} at 64 KiB)".format(small_lines, large_lines)
        return "linear"

    d1_prefix, d1_tail = D1_GROWTH_TEXT.split("{}")
    d1_pad = (linear_sizes[0] - len(linear_lead) - len(d1_prefix) - len(d1_tail)) % len(D1_GROWTH_ITEM)
    d1_suffix = " " * d1_pad + d1_tail
    d1_timed_texts = linear_texts(D1_GROWTH_ITEM, d1_prefix, d1_suffix)
    d1_listed_answers = [(None, ("input", "notes"), False), (None, ("if", "denied"), True),
                         (",", ("rather", "than", "retry"), True), (",", ("retry",), True),
                         ("or", ("run", "it", "inline"), False), (",", ("report", "the", "refusal"), False)]
    # the counted reads on the timed briefs discriminate deterministically; the timing beside them is the end-to-end
    # bound every perf row shares (with the rescan restored it measured near its 16x bound, so it can pass alone)
    check("perf/d1-fronted-list-linear", (
        all(line in LINEAR_CHILD for line in linear_builder),
        [d1_list_answers(text) for text in d1_timed_texts], d1_timed_reads(d1_timed_texts),
        _linear(D1_GROWTH_ITEM, d1_prefix, d1_suffix)), (True, [d1_listed_answers] * len(linear_sizes), "linear", True))
    # ---------- the advisory rules: printed, never refusing ----------
    check("r1/run-prose-advisory", _outcome(RUN_PROSE), (0, [("R1", "ADVISORY")]))
    check("r1/negated-ok", _outcome(NEGATED), (0, []))
    check("r1/mid-clause-verb-ok", _outcome(CLAUSE_MID), (0, []))
    check("r1/and-joined-advisory", _outcome("Read the diff and run the parser.\n"), (0, [("R1", "ADVISORY")]))
    check("r1/passive-advisory", _outcome("The parser must be run before you answer.\n"), (0, [("R1", "ADVISORY")]))
    check("r1/noun-phrase-ok", _outcome("Build failures in CI are listed in the log.\n\nRun order: which gate "
                                        "comes first?\n\nInstall steps are documented.\n"), (0, []))
    check("r1/heading-not-a-clause-ok", _outcome(HEADING_NOUN), (0, []))
    check("r1/parenthesis-noun-ok", _outcome(PAREN_NOUN), (0, []))
    check("r1/adjective-parenthesis-noun-ok", _outcome(ADJECTIVE_NOUN), (0, []))
    check("r1/oxford-parenthesis-ok", _outcome(OXFORD_PARENTHESIS), (0, []))
    check("r1/opening-parenthesis-advisory", _outcome(OPENING_PARENTHESIS), (0, [("R1", "ADVISORY")]))
    check("r1/or-noun-list-ok", _outcome(OR_LIST), (0, []))
    check("r1/punctuated-noun-list-ok", _outcome(PUNCTUATED_LIST), (0, []))
    check("r1/verb-in-code-span-ok", _outcome("See the `build and run` target.\n"), (0, []))
    check("negation/slice-edge-advisory", _outcome(SLICE_EDGE), (0, [("R1", "ADVISORY")]))
    check("negation/window-near-ok", _outcome(NEAR_NEGATION), (0, []))
    check("negation/window-far-advisory", _outcome(FAR_NEGATION), (0, [("R1", "ADVISORY")]))
    check("negation/then-advisory", _outcome(THEN_NEGATION), (0, [("R1", "ADVISORY")]))
    check("negation/subordinate-comma-advisory", _outcome(SUBORDINATE), (0, [("R1", "ADVISORY")]))
    check("r5/exit-code-advisory", _outcome(RESULT), (0, [("R5", "ADVISORY")]))
    check("r5/negated-ok", _outcome(RESULT_NEGATED), (0, []))
    check("r5/static-source-ok", _outcome(STATIC_RESULT), (0, []))
    check("r6/named-tool-advisory", _outcome(OUTCOME_FLAG), (1, [("R6", "ADVISORY"), ("S3", "HARD")]))
    check("r6/unnamed-advisory", _outcome(OUTCOME_UNNAMED), (0, [("R6", "ADVISORY")]))
    check("r6/relative-clause-ok", _outcome(RELATIVE), (0, []))
    check("r7/commit-parents-advisory", _outcome(GIT_PARENTS), (0, [("R7", "ADVISORY")]))
    check("r7/commit-sha-advisory", _outcome("What is the SHA of the commit?\n"), (0, [("R7", "ADVISORY")]))
    check("r7/which-commit-advisory", _outcome("1. Which commit added the helper?\n"), (0, [("R7", "ADVISORY")]))
    check("r7/marker-exempts-nothing",
          _outcome("1. Which commit added the helper? This item is orchestrator-answered.\n"),
          (0, [("R7", "ADVISORY")]))
    check("r7/code-span-ok", _outcome("Quote `which commit added` from the docstring.\n"), (0, []))
    check("r7/diff-of-strings-ok", _outcome("Quote the line that formats the diff between two strings.\n"), (0, []))
    check("r7/statement-ok", _outcome(GIT_STATEMENT), (0, []))
    check("r7/executing-family-ok", (_outcome(GIT_PARENTS, "alpha"), _outcome(RUN_ITEM, "beta")),
          ((0, []), (0, [])))
    # ---------- scope ----------
    check("scope/answer-only-ok", _outcome(SCOPED), (0, []))
    check("scope/answer-only-unscoped-refused", _outcome(SCOPED, scoped=False),
          (1, [("R1", "ADVISORY"), ("R5", "ADVISORY"), ("S2", "HARD")]))
    check("scope/executing-families-ok", (_outcome(SCOPED, "alpha", False), _outcome(SCOPED, "beta", False)),
          ((0, []), (0, [])))
    check("scope/answer-only-items-ok", _outcome(ANSWER_ONLY), (0, []))
    check("scope/do-not-attempt-ok", _outcome(NOT_ATTEMPT), (0, []))
    check("scope/other-leg-dropped", _outcome(OTHER_LEG), (0, []))
    check("scope/other-leg-items-dropped", _outcome(OTHER_LEG_ITEMS), (0, []))
    check("scope/other-leg-fence-dropped", _outcome(OTHER_LEG_FENCE), (0, []))
    check("scope/other-leg-git-dropped", _outcome(OTHER_LEG_GIT), (0, []))
    check("scope/other-leg-section-dropped", _outcome(OTHER_SECTION), (0, []))
    check("scope/section-ends-refused", _outcome(SECTION_ENDS), (1, [("R1", "ADVISORY"), ("S3", "HARD")]))
    check("scope/tail-marker-dropped", _outcome(TAIL_MARKER), (0, []))
    check("scope/tail-marker-in-code-refused", _outcome(TAIL_IN_CODE), (1, [("R1", "ADVISORY"), ("S2", "HARD")]))
    check("scope/tail-marker-mid-line-refused", _outcome(TAIL_MID_LINE), (1, [("R1", "ADVISORY"), ("S2", "HARD")]))
    check("scope/tail-marker-in-wrapped-code-refused", _outcome(TAIL_IN_WRAPPED_CODE),
          (1, [("R1", "ADVISORY"), ("S2", "HARD")]))
    check("scope/code-span-directive-refused", _outcome(CODE_SPAN_DIRECTIVE), (1, [("R1", "ADVISORY"), ("S2", "HARD")]))
    check("scope/own-leg-kept", _outcome("Gamma leg: run `t.py --self-test`.\n"), (1, [("R1", "ADVISORY"), ("S3", "HARD")]))
    check("scope/code-span-marker-refused", _outcome(CODE_SPAN_MARKER), (1, [("R1", "ADVISORY"), ("S3", "HARD")]))
    check("scope/mid-line-marker-refused", _outcome(MID_LINE_MARKER), (1, [("R1", "ADVISORY"), ("S3", "HARD")]))
    check("scope/quoted-directive-refused", _outcome(QUOTED_DIRECTIVE), (1, [("R1", "ADVISORY"), ("S2", "HARD")]))
    check("scope/address-ends-claim-refused", _outcome(ADDRESS_ENDS), (1, [("R1", "ADVISORY"), ("S3", "HARD")]))
    check("scope/all-legs-ends-claim-refused", _outcome(ALL_LEGS_ENDS), (1, [("R1", "ADVISORY"), ("S3", "HARD")]))
    check("scope/reversed-range-2", _outcome(REVERSED), "CannotEvaluate")
    check("scope/item-list-parsed", (parse_item_list("1, 2 and 4"), parse_item_list("Q1 to Q3"),
                                     parse_item_list("2-3, 5")), (set((1, 2, 4)), set((1, 2, 3)), set((2, 3, 5))))
    # ---------- cannot evaluate ----------
    check("cannot/undecodable-2", _outcome(b"Run \xff the parser.\n"), "CannotEvaluate")
    check("cannot/unknown-family-2", _outcome(RUN_ITEM, "delta"), "CannotEvaluate")
    check("cannot/blank-2", _outcome(" \n\n"), "CannotEvaluate")
    check("cannot/nul-blank-2", _outcome(b"\x00\x00\n"), "CannotEvaluate")
    check("cannot/zero-width-blank-2", _outcome(chr(0x200B) + chr(0xFEFF) + "\n"), "CannotEvaluate")
    # the shared reading's text ceiling, judged up front on every brief: at the ceiling the brief is
    # evaluated (on the parse-free fast path and through the full parse alike), one byte over it is
    # refused whatever the brief holds, a parse-free pure-ASCII text and a parse-forcing one alike
    at_ceiling = "a" * _input_declarations.MAX_TEXT_BYTES
    parse_lead = "Input notes.\n\n"
    check("cannot/text-ceiling-boundary",
          (_outcome(at_ceiling)[0],
           _outcome(parse_lead + "a" * (_input_declarations.MAX_TEXT_BYTES - len(parse_lead)))[0],
           _outcome(at_ceiling + "a"),
           _outcome(parse_lead + at_ceiling)),
          (0, 0, "CannotEvaluate", "CannotEvaluate"))
    # the nesting prescan refuses up front, whatever else the brief holds: the same deep lead in a
    # parse-free ASCII brief and beside a non-ASCII character, a marker run on one line, and marker lines
    # that march deeper line by line
    deep_line = "1) " * 150 + "x\n"
    check("cannot/nesting-depth-2", [_outcome(text) for text in (
        deep_line, "Café.\n\n" + deep_line, "> " * 21 + "x\n",
        "".join("  " * level + "- a\n" for level in range(21)))], ["CannotEvaluate"] * 4)
    # the stated over-counts stand: a second 20-marker quote line re-counts its markers past the levels
    # its indentation continues; after a blank line, a two-column line continues a deep list, so a deep
    # indent after it still counts; an ordered marker run one past the ceiling is refused like the others
    tall_list = "".join("  " * level + "- a\n" for level in range(20))
    check("cannot/nesting-overcount-2", [_outcome(text) for text in (
        "> " * 20 + "x\n" + "> " * 20 + "y\n",
        tall_list + "\n  x\n" + " " * 40 + "- x\n",
        "1. " * 21 + "x\n")], ["CannotEvaluate"] * 3)
    # the running depth follows block structure: a block is read as it reads alone, whatever stood
    # earlier in the brief, where a new top-level block starts (after a blank line, a margin line with no
    # markers and under two columns; anywhere, a margin ATX heading or fence, which breaks a paragraph)
    deep_list = "".join("  " * level + "- a\n" for level in range(5))
    deep_yaml = ("```yaml\n"
                 + "".join("        " * level + "- k%d:\n" % level for level in range(18)) + "```\n")
    wide_fence = "```\n" + " " * 40 + "- x\n```\n"
    check("structure/nesting-block-local", [read_inputs(parse_lead + text) for text in (
        deep_yaml, deep_list + "\n# Notes\n\n" + deep_yaml,
        wide_fence, tall_list + "\n# Notes\n\n" + wide_fence,
        tall_list + "# Notes\n" + wide_fence,
        tall_list + "\nplain prose.\n" + wide_fence)], [([], [])] * 6)
    # a fenced code block's content opens nothing, so the prescan skips it where the parser's FencedCode
    # opens and closes: a quoted diff whose marker lines march deeper line by line and end on a line
    # indented 51 spaces (a real brief's shape) is read in a backtick fence, a tilde fence closed by a
    # longer run, an unclosed fence (to the text's end), a fence on a numbered item's continuation line, a
    # fence on a bullet's own line, and a four-backtick fence holding a three-backtick line
    diff_body = "".join(" " * (2 * level) + "-+"[level % 2] + " x\n" for level in range(30)) + " " * 51 + "- y\n"
    indented_body = lambda indent: "".join(indent + line + "\n" for line in diff_body.splitlines())  # noqa: E731
    fenced_diffs = (
        "```diff\n" + diff_body + "```\n",
        "~~~ diff\n" + diff_body + "~~~~\nafter.\n",
        "```\n" + diff_body,
        "1. Apply this:\n\n   ```diff\n" + indented_body("   ") + "   ```\n",
        "- ```diff\n" + indented_body("  ") + "  ```\n",
        "````\n```\n" + diff_body + "````\n")
    check("structure/nesting-fence-skipped", [read_inputs(parse_lead + text) for text in fenced_diffs],
          [([], [])] * len(fenced_diffs))

    def fenced_at(text, needle):
        """Whether the parsed document reads the last `needle` in `text` inside a FencedCode block."""
        at = text.rindex(needle)
        spans = []

        def walk(node):
            for child in node.get("children") or []:
                if isinstance(child, dict):
                    if child.get("kind") == "FencedCode" and child.get("span"):
                        spans.append(child["span"])
                    walk(child)

        walk(_input_declarations._parse(text))
        return any(start <= at < end for start, end in spans)

    # the reader agrees: in each of those briefs the parsed document holds the 51-space line in a fence
    check("structure/nesting-fence-reader-agrees",
          [fenced_at(parse_lead + text, " " * 51 + "- y") for text in fenced_diffs], [True] * len(fenced_diffs))
    # a fence placed on a numbered item's own line takes ASCII digits only: the same quoted diff after
    # "1." is skipped as fence content and read clean, while after an Arabic-Indic or fullwidth one the
    # fence line is unplaced, the prescan skips no line and the marker lines count (the parser reads
    # those markers as list items too, so this over-refuses, never under-refuses)
    other_digit_fences = [parse_lead + digit + ". ```diff\n" + indented_body("   ") + "   ```\n"
                          for digit in ("1", chr(0x0661), chr(0xFF11))]
    check("cannot/nesting-fence-marker-ascii", [_outcome(text) for text in other_digit_fences],
          [(0, []), "CannotEvaluate", "CannotEvaluate"])
    # real nesting outside a fence is still refused: after a closed fence, after a bullet-line fence whose
    # item an unindented line ends, after a backtick line with a backtick in its info string (no fence),
    # after a tilde fence that a backtick line does not close, after a four-space line at the top level
    # (indented code, no fence), and after a fence-shaped line the prescan cannot place (in an HTML block,
    # which the parser reads on to the blank line; in a quote; in a link label still open across an empty
    # line, whose "]" the parser searches for with no line limit, in backtick and tilde forms; in a link
    # title across a line of whitespace alone, which the parser does not end there)
    deep21 = "".join("  " * level + "- a\n" for level in range(21))
    check("cannot/nesting-fence-bounds", [_outcome(text) for text in (
        "```\nquoted\n```\n" + deep21, "- ```\n  code\n" + deep21, "``` a`\n" + deep21,
        "~~~\n```\n~~~\n" + deep21, "    ```\n" + deep21, "<div>\n```\n\n" + deep21,
        "> ```\n" + deep21, "[a\n\n```\n]: /u\n" + deep21, "[a\n\n~~~\n]: /u\n" + deep21,
        "[a]: /u 't\n  \n```\n'\n" + deep21)], ["CannotEvaluate"] * 10)
    # the link-label bound just inside, exactly at and just outside it: a label whose "]" comes after the
    # fence line holds it (refused, also across two empty lines and past an escaped "]"); a label closed
    # on its own line and a title cut by an empty line hold nothing past that line, and a "[" before any
    # "]" fails the label, so the fence after each is placed (True: the prescan passes the text)
    check("structure/nesting-label-boundary", [_input_declarations._nesting_refused(text) is None for text in (
        "[a\n\n\n```\n]: /u\n" + deep21, "[a\\]\n\n```\n]: /u\n" + deep21,
        "[a]: /u\n\n```\n" + deep21, "[a]: /u 't\n\n```\n'\n" + deep21, "[a[b\n```\n" + deep21)],
          [False, False, True, True, True])
    # a margin line inside an open link reference definition resets nothing: the parser reads it as part
    # of the definition, stays in the definition's list item and resumes at its full depth after it, so
    # the list that marches on past the ceiling after it is refused, with the line in an open label
    # (across an empty line), in a title across a line of spaces alone, in two labels chained (each
    # alone below the ceiling), and in each form after a fence line the prescan cannot place
    rungs = lambda start, stop: "".join("  " * level + "- a\n" for level in range(start, stop))  # noqa: E731
    held_label = rungs(0, 14) + "  " * 14 + "- [x\n\ny\n]: /u\n"
    held_title = rungs(0, 14) + "  " * 14 + "- [x]: /u 't\n  \ny\n'\n"
    held_definitions = (
        held_label + rungs(15, 26), held_title + rungs(15, 26),
        held_label + rungs(15, 28) + "  " * 28 + "- [z\n\ny\n]: /u\n" + rungs(29, 40),
        "> ```\n\n" + held_label + rungs(15, 26), "> ```\n\n" + held_title + rungs(15, 26))
    check("cannot/nesting-definition-hold", [_outcome(text) for text in held_definitions],
          ["CannotEvaluate"] * len(held_definitions))
    # the definition bound just inside, exactly at and just outside it: a label still open at the margin
    # line holds the depth (refused); a label closed on its own line, a title cut by an empty line and a
    # definition ended by an empty line hold nothing, so the margin line resets the depth (True: the
    # prescan passes the text, which the parser reads in the definition's item no deeper than 15 levels)
    check("structure/nesting-definition-boundary", [_input_declarations._nesting_refused(text) is None for text in (
        held_label + rungs(15, 26), rungs(0, 14) + "  " * 14 + "- [x]\n\ny\n" + rungs(15, 26),
        rungs(0, 14) + "  " * 14 + "- [x]: /u 't\n\ny\n'\n" + rungs(15, 26),
        rungs(0, 14) + "  " * 14 + "- [x]: /u\n\ny\n" + rungs(15, 26))], [False, True, True, True])
    # the held depth is read by the ceiling comparison alone, never by fence placement, so this text is
    # refused as the earlier prescan without the held depth (_running_nesting_refused) refuses it: the
    # vector pins that agreement, not the parser's reading. The prescan places the two-column fence after
    # the held title at the top level (running depth zero), lets the column-0 run close it and so counts
    # the list marching on past the ceiling; the parser instead reads the column-0 run as a new top-level
    # fence that holds everything after it, and nests this text 15 levels deep
    held_fence = (held_title + "\n  ```\n```\n" + rungs(0, 14) + "- ```\n\nx\n" + rungs(14, 22),)
    check("cannot/nesting-held-fence-placed", [_outcome(text) for text in held_fence],
          ["CannotEvaluate"] * len(held_fence))

    def parsed_depth(text):
        """The most list items and quotes the parsed document nests one inside another in `text`."""

        def walk(node):
            deepest = 0
            for child in node.get("children") or []:
                if isinstance(child, dict):
                    deepest = max(deepest, walk(child) + (1 if child.get("kind") in ("ListItem", "Quote") else 0))
            return deepest

        return walk(_input_declarations._parse(text))

    # a disclosed residual, not a bound: after a held title, the prescan places a two-column fence from
    # the margin and skips the rest as its content, while the parser opens that fence in the list item,
    # ends it with the item at the quote line and nests the list after it 23 levels deep. Today the
    # prescan passes the text and the brief is read; a change that closes this gap turns the check red,
    # and the vector then moves to the refused ones
    residual = rungs(0, 13) + "  " * 13 + "- [x]: /u 't\n  \ny\n'\n\n  ```\n> x\n" + rungs(0, 23)
    check("structure/nesting-residual-held-title",
          [_input_declarations._nesting_refused(residual), _outcome(residual), parsed_depth(residual)],
          [None, (0, []), 23])
    # the held depth only adds refusals: over a fixed seeded sample of generated texts (a held definition,
    # fence lines and lists around an item fence, each part optional, with stray lines between), every
    # text the prescan without the held depth refuses (_running_nesting_refused) is refused still
    superset_sample = _nesting_sample(2, 5000)
    running_refused = [text for text in superset_sample if _running_nesting_refused(text) is not None]

    def superset_holds():
        return all(_input_declarations._nesting_refused(text) is not None for text in running_refused)

    check("structure/nesting-held-superset", [len(superset_sample), bool(running_refused), superset_holds()],
          [5000, True, True])
    # each fence bound just inside, exactly at and just outside it: an opening run indented three columns
    # opens, four does not; a closing run indented three columns closes, four does not (the deep list
    # after it stays fence content); a closing run one shorter than the opening run does not close, as
    # long or longer does; an opening run of two backticks opens nothing, three does (True: the prescan
    # passes the text)
    check("structure/nesting-fence-boundary", [_input_declarations._nesting_refused(text) is None for text in (
        "   ```\n" + diff_body, "    ```\n" + diff_body,
        "```\nx\n   ```\n" + deep21, "```\nx\n    ```\n" + deep21,
        "````\nx\n```\n" + deep21, "````\nx\n````\n" + deep21, "````\nx\n`````\n" + deep21,
        "``\n" + diff_body, "```\n" + diff_body)],
          [True, False, False, True, True, False, False, False, True])
    # the whitespace-run prescan refuses the same way on both paths
    check("cannot/whitespace-run-2", [_outcome(text) for text in (
        "a" + " " * 2001 + "b\n", "Input notes.\n\na" + " " * 2001 + "b\n")], ["CannotEvaluate"] * 2)
    # every character the vendored parser reads as whitespace is run-bounded like a space: over the bound
    # each is refused up front, at it each is read through the full parse (the class is \s minus LF; the
    # five separators among them are refused at any count by the separator gate, the form feed asserted
    # here, the rest with the separator vectors)
    run_class = [chr(point) for point in (
        0x0B, 0x1C, 0x1D, 0x1E, 0x1F, 0xA0, 0x1680, 0x2000, 0x2001, 0x2002, 0x2003, 0x2004, 0x2005,
        0x2006, 0x2007, 0x2008, 0x2009, 0x200A, 0x202F, 0x205F, 0x3000)]
    check("cannot/whitespace-class-over",
          [_outcome("a" + character * 2001 + "b\n") for character in run_class],
          ["CannotEvaluate"] * len(run_class))
    check("structure/whitespace-class-at",
          [read_inputs(parse_lead + "a" + character * 2000 + "b\n") for character in run_class],
          [([], [])] * len(run_class))
    check("cannot/whitespace-ff-run-separator",
          [_outcome("a" + "\x0c" * count + "b\n") for count in (2000, 2001)], ["CannotEvaluate"] * 2)
    # the deleted total-cost sums stay deleted: each shape the old sums refused up front (just over the
    # whitespace, nesting and inline-mark caps) is now read through the bounded parse and answered; the
    # deadline, not a text model, is what bounds the pathological relatives of these shapes
    check("structure/cost-shapes-read", [read_inputs(parse_lead + text) for text in (
        ("a" + " " * 2000 + "b\n\n") * 9,
        ("> " * 13 + "x\n\n") * 21,
        "*" * 32769 + "a\n")], [([], [])] * 3)
    # the quote prefix consumes one optional whitespace character after >, any whitespace but LF, as the
    # parser's own pattern does: a no-break space, a vertical tab or an ideographic space between quote
    # markers hides no level from the prescan, alone, mixed with spaced markers, or after bullets
    check("cannot/nesting-quote-prefix-2", [_outcome(text) for text in (
        ">\xa0" * 30 + "x\n", ">\x0b" * 30 + "x\n", ">　" * 30 + "x\n",
        ">\xa0" + "> " * 21 + "x\n", "- " * 5 + ">\xa0" * 25 + "x\n")], ["CannotEvaluate"] * 5)
    # the same lead at the depth ceiling is read (just inside, exactly at, just over: 19, 20 and 21
    # no-break-space quote markers), so the prefix reading widens no refusal
    check("structure/nesting-quote-prefix-boundary",
          ([_outcome(parse_lead + ">\xa0" * depth + "x\n")[0] for depth in (19, 20)],
           _outcome(">\xa0" * 21 + "x\n")), ([0, 0], "CannotEvaluate"))
    # each bound's just-inside value is read through the full parsed document (the lead forces the parse,
    # the shared reading answers), asserted on the reading itself so the structure rules take no part
    check("structure/parse-bounds-boundary",
          (read_inputs("Input notes.\n\n" + "> " * 20 + "ok\n"),
           read_inputs("Input notes.\n\n" + "1. " * 20 + "ok\n"),
           read_inputs("Input notes.\n\n" + "".join("  " * level + "- a\n" for level in range(20))),
           read_inputs("Input notes.\n\na" + " " * 2000 + "b\n")),
          (([], []), ([], []), ([], []), ([], [])))
    # the child parse and the in-process seam read the same document: over briefs that exercise every
    # unit kind (declarations, look-alikes, code, tables, task lists, quotes, HTML, non-ASCII folds),
    # read() answers identically with PARSE_IN_CHILD on and off
    identity_corpus = (
        "INPUT: /abs/in.md\n", "**INPUT:** /abs/in.md\n", "- INPUT: `/abs/dir with space/in.md`\n",
        "Input: /abs/in.md\n", "| INPUT | x |\n|---|---|\n| a | b |\n",
        "```\nINPUT: /abs/in.md\n```\n", "- [ ] INPUT: /abs/in.md\n", "> INPUT: /abs/in.md\n",
        "<div>\nINPUT: /abs/in.md\n</div>\n", "ІNPUT: /abs/in.md\n",
        "I&#78;PUT: /abs/in.md\n", "prose `code` *emph* [link](/x) <!-- c -->\n")

    def read_outcome(text):
        try:
            return ("ok", read_inputs(text))
        except _input_declarations.DeclarationError as caught:
            return ("error", str(caught))

    in_child = [read_outcome(text) for text in identity_corpus]
    _input_declarations.PARSE_IN_CHILD = False
    try:
        in_process = [read_outcome(text) for text in identity_corpus]
    finally:
        _input_declarations.PARSE_IN_CHILD = True
    check("parse/child-matches-in-process", in_child, in_process)
    # the wall-clock bound holds by construction, shown at the OLD 512 KiB ceiling on the two shapes
    # that held the in-process parse far past the deadline (a paragraph of unclosed inline-HTML openers,
    # held inside InlineHTML.pattern's lazy scans, and a line of fullwidth letters, held inside the GFM
    # bare-URL lookbehind's quadratic backtracking): with the ceiling patched up to admit them, read()
    # answers or refuses within _deadline_bound() (the deadline plus DEADLINE_MARGIN_SECONDS, fixed) of
    # measured wall clock, timed here in the parent around the call that waits on the killed child
    old_ceiling = 1 << 19
    slow_shapes = (("x<!--" * (old_ceiling // 5))[:old_ceiling - 1] + "\n",
                   "Ａ" * ((old_ceiling - 1) // 3) + "\n")
    saved_ceiling = _input_declarations.MAX_TEXT_BYTES
    held = []
    try:
        _input_declarations.MAX_TEXT_BYTES = old_ceiling
        for shape in slow_shapes:
            ended, within = _deadline_held(read_inputs, shape)
            held.append((ended in ("answered", "refused"), within))
    finally:
        _input_declarations.MAX_TEXT_BYTES = saved_ceiling
    check("parse/deadline-held-at-old-ceiling", held, [(True, True)] * 2)
    # and at the current ceiling, on the in-bound shapes measured slowest there (an underscore-mark run and
    # a paragraph of unclosed <? openers, each filled to the ceiling behind a parse-forcing lead): each is
    # answered or refused within the same fixed bound, timed in the parent the same way
    ceiling = _input_declarations.MAX_TEXT_BYTES
    ceiling_shapes = [parse_lead + unit * ((ceiling - len(parse_lead) - 1) // len(unit)) + "\n"
                      for unit in ("_a", "x<?")]
    held = []
    for shape in ceiling_shapes:
        held.append((len(shape.encode("utf-8")) <= ceiling, _deadline_held(read_inputs, shape)[1]))
    check("parse/deadline-held-at-ceiling", held, [(True, True)] * 2)
    # the bound itself at its end: _deadline_held, driven with set timings (_deadline_boundary_reading),
    # holds an answered or refused read 1 ms inside the bound and exactly at it (its comparison is
    # inclusive) and does not hold one 1 ms outside it
    bound = _input_declarations.PARSE_DEADLINE_SECONDS + DEADLINE_MARGIN_SECONDS
    check("parse/deadline-bound-boundary", (_deadline_bound(), _deadline_boundary_reading()),
          (bound, (bound, [("answered", True), ("refused", True)] * 2
                   + [("answered", False), ("refused", False)])))
    # and the cap probe's reading of a child's exit status and output, driven with set ones
    # (_cap_report_boundary_reading): a report of CPU time 1 ms under the bound does not hold, exactly at
    # it and 1 ms over it does (the comparison is inclusive); and no frame of the parse on the cut's
    # stack, no entry into the parser, an end by SIGKILL, by SIGXCPU or by a normal exit, no marker, or
    # a second report line each refuse
    check("parse/deadline-cap-report-boundary", _cap_report_boundary_reading(),
          [False, True, True, False, False, False, False, False, False, False])
    # and a parse still running at the bound is ended only by the CPU timer and only once the bound is
    # spent: with the deadline lifted, the probe's main thread parses each ceiling shape again and again
    # (so the loop is still running at the bound whatever one parse takes), is cut by a CPU timer of
    # exactly the bound, and reports, after the cut, at least the bound of its own thread's CPU spent
    # inside the call, the cut landing inside the loop or the vendored parser, and at least one entry
    # into the vendored parser; with the timer removed the parse never ends and this reads False
    check("parse/deadline-cap-under-uncut-parse", _cap_under_uncut_parse(), [True, True])
    # and the same at one eighth of the ceiling (CAP_EIGHTH_PROBE), where one parse of either shape ends
    # far inside the bound: the repeated parse is still running at the bound and the cut counts wherever
    # it lands in the loop, so this reads True; one parse in place of the loop returns before the bound
    # and reads False
    check("parse/deadline-cap-under-eighth-parse", _cap_under_uncut_parse(source=CAP_EIGHTH_PROBE),
          [True, True])
    # and that probe really is the one-eighth one: CAP_EIGHTH_PROBE differs from UNCUT_PARSE_PROBE only
    # by its fill, and _probe_replaced, which builds it, raises when its target text is missing or occurs
    # twice, so a moved fill line fails at import instead of leaving the full-size probe in its place
    check("parse/deadline-cap-eighth-probe-replaced", _cap_eighth_replaced_reading(),
          (True, True, "ValueError", "ValueError"))
    # and that timer is armed at the bound itself, with no margin above it: a probe child whose parse call
    # is replaced by a read-back of the timer it has just armed (CAP_ARMED_PROBE), started through the
    # same _cap_probe_readings as every probe, reads it back within CAP_ARMED_TOLERANCE of the bound (a
    # restored cut of 1.2 times the bound reads False), and the read-back's comparison, driven with set
    # values (_cap_armed_boundary_reading), holds exactly at and 1 ms inside each end of its window and
    # not 1 ms outside either end or at 1.2 times the bound
    check("parse/deadline-cap-armed-at-bound",
          (_cap_probe_readings([(CAP_ARMED_PROBE, "_a", lambda: None)], held=_cap_armed_held),
           _cap_armed_boundary_reading()),
          ([True], [False, True, True, True, True, True, False, False]))
    # and the probe with one parse in place of the repeated one (CAP_ONE_PARSE_PROBE), on a shape whose
    # whole parse needs far less CPU than the bound (plain prose filled to the ceiling behind the same
    # parse-forcing lead, about half a second), is not cut: its parse returns, and the row reads False,
    # as one parse of a ceiling shape would on a runner fast enough to end it before the bound
    check("parse/deadline-cap-refuses-parse-under-bound",
          _cap_under_uncut_parse(("ab ",), source=CAP_ONE_PARSE_PROBE), [False])
    # and a probe child whose parse the CPU timer did not end does not pass for one it did (CAP_STANDINS,
    # all at once on the underscore-mark shape): a child that kills itself with SIGKILL before any marker
    # or sends itself SIGPROF at once; a child that sleeps for its CPU budget and then sends itself
    # SIGPROF, one whose CPU goes to another thread until the timer fires, and the at-once child with
    # this parent pausing for the bound plus one second at its end of output; a child that burns its
    # budget in its main thread outside the parser, and one cut at once inside the parser; a child whose
    # repeated-parse loop never reaches the parser; and a child that writes a report meeting every
    # requirement and is ended by SIGKILL
    pause = _deadline_bound() + 1.0
    standin_runs = [(source, "_a", lambda: None) for _, source in CAP_STANDINS]
    standin_runs.append((dict(CAP_STANDINS)["sigprof-at-once"], "_a", lambda: time.sleep(pause)))
    standin = dict(zip([name for name, _ in CAP_STANDINS] + ["parent-pause"],
                       _cap_probe_readings(standin_runs)))
    check("parse/deadline-cap-refuses-self-killed-probe",
          [standin[name] for name in ("sigkill-before-marker", "sigprof-at-once")], [False, False])
    check("parse/deadline-cap-refuses-non-parsing-probe",
          [standin[name] for name in ("sleep-then-sigprof", "busy-thread-until-limit", "parent-pause")],
          [False, False, False])
    check("parse/deadline-cap-needs-cpu-and-progress",
          [standin[name] for name in ("busy-main-until-limit", "cut-inside-parser-at-once")], [False, False])
    # the loop that never reaches the parser is cut inside the loop after the bound, so its frame
    # requirement holds; it reads False only because no parser entry is reported (with the entry
    # requirement removed, it reads True)
    check("parse/deadline-cap-refuses-loop-without-parser", standin["loop-without-parser"], False)
    check("parse/deadline-cap-refuses-sigkill", standin["forged-report-sigkill"], False)
    # and a timer that fires before the exact CPU clock shows the bound, as a tick-charged one can, does
    # not cut the parse early: the probe arms it again for the rest, so the real parse is still cut
    # inside the loop or the parser after spending the bound (with the handler raising at the first
    # fire, this reads False)
    check("parse/deadline-cap-holds-past-early-timer", standin["timer-early-inside-parser"], True)
    # and that re-arm is for the rest of the bound, not the whole bound again: a probe child that spends
    # CAP_REARM_SPENT of CPU and then has its timer fire early (CAP_REARM_PROBE) reads the re-armed timer
    # back within CAP_ARMED_TOLERANCE of the bound minus the CPU it has spent (a re-arm for the whole
    # bound, or a handler that cuts at that fire, reads False), and the read-back's comparison, driven
    # with set values (_cap_rearmed_boundary_reading), holds exactly at and 1 ms inside each end of its
    # window and not 1 ms outside either end, at the whole bound, or after less CPU than CAP_REARM_SPENT
    check("parse/deadline-cap-rearms-for-rest",
          (_cap_probe_readings([(CAP_REARM_PROBE, "_a", lambda: None)], held=_cap_rearmed_held),
           _cap_rearmed_boundary_reading()),
          ([True], [False, True, True, True, True, True, False, False, False]))
    # and shown red under the flip that restores the thread join: a probe child runs the flipped read on
    # each shape and has NOT returned at the same fixed bound (join cannot fire while one regex match
    # holds the GIL), and its own process group is then killed, never left running
    still_running = []
    for name in ("html-opener", "fullwidth"):
        probe = subprocess.Popen([sys.executable, "-I", "-B", "-c", THREAD_JOIN_PROBE,
                                  str(Path(__file__).resolve().parent), name],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 start_new_session=True)
        try:
            probe.communicate(timeout=_deadline_bound())
            still_running.append(False)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(probe.pid, signal.SIGKILL)
            except OSError:
                probe.kill()
            probe.communicate()
            still_running.append(True)
    check("revert/parse-thread-join-red", still_running, [True, True])
    tmp = Path(tempfile.mkdtemp(prefix="aiqt-brief-capability-selftest-"))
    try:
        table_path = str(tmp / "table.toml")
        for name, body in (("table.toml", TABLE_FIXTURE), ("refuse.md", RUN_ITEM), ("ok.md", NEGATED),
                           ("quoted.md", QUOTED_README), ("preamble.md", GIT_SHOW_PREAMBLE),
                           ("fence.md", BASH_FENCE), ("large.md", "a" * (MAX_BYTES + 1))):
            with open(tmp / name, "w", encoding="utf-8") as handle:
                handle.write(body)
        tail = ["--family", "gamma", "--table", table_path]
        check("main/refuse-exit-1", _quiet(main, [str(tmp / "refuse.md")] + tail), 1)
        check("main/ok-exit-0", _quiet(main, [str(tmp / "ok.md")] + tail), 0)
        hinted = []
        for name in ("quoted.md", "preamble.md", "fence.md"):
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
                code_seen = main([str(tmp / name)] + tail)
            hinted.append((code_seen, COMMAND_LINE_HINT in printed.getvalue()))
        # a command-line refusal (S2, S3) says how to rewrite; an executable fence alone (S1) has no command line
        check("main/command-line-hint", hinted, [(1, True), (1, True), (1, False)])
        check("main/missing-brief-2", _quiet(main, [str(tmp / "absent.md")] + tail), 2)
        check("main/directory-brief-2", _quiet(main, [str(tmp)] + tail), 2)
        try:
            _read_regular(str(tmp), "brief")
            refused = "read"
        except CannotEvaluate as exc:
            refused = "not a regular file" in str(exc)
        check("main/directory-refused-by-type", refused, True)
        check("main/oversized-brief-2", _quiet(main, [str(tmp / "large.md")] + tail), 2)
        check("main/missing-table-2", _quiet(main, [str(tmp / "refuse.md"), "--family", "gamma", "--table",
                                                    str(tmp / "absent.toml")]), 2)
        check("main/no-family-2", _quiet(main, [str(tmp / "refuse.md")]), 2)
        check("main/unknown-flag-2", _quiet(main, [str(tmp / "refuse.md"), "--force"] + tail), 2)
        check("main/repeated-table-2", _quiet(main, [str(tmp / "ok.md"), "--table", table_path] + tail), 2)
        check("main/bare-shipped-table-0", _quiet(main, []), 0)
        os.makedirs(tmp / ".aiqt" / "core")
        with open(tmp / TABLE_REL, "w", encoding="utf-8") as handle:
            handle.write(TABLE_FIXTURE.replace('execute = "no"', 'execute = "sometimes"'))
        with _patched(ROOT=tmp):
            check("main/bare-malformed-table-2", _quiet(main, []), 2)
        # the checks manifest parse maps the same failures (memory exhaustion injected at the parse
        # call) to the harness refusal and None from the reader and to the refusal and exit 2 from the
        # self-test boundary, each judged on its own transcript, never a traceback
        for name, body in (("deep.toml", "x = " + "[" * 8000 + "]" * 8000),
                           ("longint.toml", "x = " + "1" * 5000),
                           ("exhausted.toml", "x = 1  # " + INJECTED_EXHAUSTION_MARK + "\n")):
            with open(tmp / name, "w", encoding="utf-8") as handle:
                handle.write(body)
        manifest_refused = ((None, True, False), (2, True, False))
        check("main/manifest-deep-nesting-harness-error", _manifest_refusal(tmp / "deep.toml"),
              manifest_refused)
        check("main/manifest-overlong-integer-harness-error", _manifest_refusal(tmp / "longint.toml"),
              manifest_refused)
        with _injected_memory_exhaustion():
            check("main/manifest-injected-memory-exhaustion-harness-error",
                  _manifest_refusal(tmp / "exhausted.toml"), manifest_refused)
        check("main/manifest-injection-restored", _tomllib_parsers(), TOMLLIB_PARSERS)
        # the silenced-command mutant (the opening manifest read of self_test with its stderr discarded):
        # the reader still prints its refusal, so each vector must go red on the command element alone
        silenced = []
        with _patched(self_test=_silenced_manifest_self_test):
            silenced.append(_manifest_refusal(tmp / "deep.toml"))
            silenced.append(_manifest_refusal(tmp / "longint.toml"))
            with _injected_memory_exhaustion():
                silenced.append(_manifest_refusal(tmp / "exhausted.toml"))
        check("main/manifest-silenced-command-red", silenced, [((None, True, False), (2, False, False))] * 3)
        check("main/manifest-silenced-injection-restored", _tomllib_parsers(), TOMLLIB_PARSERS)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # ---------- W1: a git command line that commits or pushes, for a family whose row says git-write = "no" ----------
    w1_refused = (1, [("W1", "HARD")])
    check("w1/commit-refused", _w1_outcome(W1_COMMIT), w1_refused)
    check("w1/push-refused", _w1_outcome(W1_PUSH), w1_refused)
    check("w1/option-forms-refused", [_w1_outcome(text) for text in W1_OPTION_FORMS], [w1_refused] * 3)
    check("w1/absolute-git-path-refused", _w1_outcome(W1_ABSOLUTE), w1_refused)
    check("w1/fence-refused", _w1_outcome(W1_FENCE), w1_refused)
    check("w1/prohibited-info", [_w1_outcome(text) for text in W1_PROHIBITED], [(0, [("W1", "INFO")])] * 2)
    check("w1/prohibited-voided-refused", _w1_outcome(W1_PROHIBITED_VOIDED), w1_refused)
    check("w1/fenced-prohibited-info", [_w1_outcome(text) for text in W1_FENCED_PROHIBITED],
          [(0, [("W1", "INFO")])] * 2)
    check("w1/fenced-prohibited-voided-refused", _w1_outcome(W1_FENCED_VOIDED), w1_refused)
    check("w1/past-report-refused", _w1_outcome(W1_PAST_REPORT), w1_refused)
    check("w1/non-command-shapes-ok", [_w1_outcome(text) for text in (W1_CHECKOUT_PIN, W1_UNDER_REVIEW,
                                                                      W1_CORRECTION)], [(0, [])] * 3)
    check("w1/undeclared-and-yes-never-fire",
          [_w1_outcome(W1_COMMIT, family, value) for family in ("alpha", "gamma") for value in ("undeclared", "yes")],
          [(0, [])] * 2 + [(1, [("S3", "HARD")])] * 2)
    check("w1/every-family", [_w1_outcome(W1_COMMIT, family) for family in ("alpha", "beta", "gamma")],
          [w1_refused] * 2 + [(1, [("S3", "HARD"), ("W1", "HARD")])])
    # ---------- T1: a task line that asks to remove a test or check (ADVISORY: a WARN, exit 0) ----------
    # the row ids keep the names they had when T1 refused; each now asserts the WARN and exit 0
    t1_refused = (0, [("T1", "WARN")])
    t1_cure = "COVERAGE-ACCOUNTING: covered by check a/b, observed red without it\nAUTHORIZATION: decision 7\n"
    t1_table = parse_table(TABLE_FIXTURE.encode("utf-8"))

    def t1_accounting(text):
        """For each T1 WARN in the brief, "accounted" when its message says both cure lines are there, else
        "unaccounted"."""
        return ["accounted" if message.endswith("authorization reference") else "unaccounted"
                for rule, _, _, message, _ in evaluate(text.encode("utf-8"), "alpha", t1_table)[1] if rule == "T1"]

    check("t1/remove-test-refused", _outcome("TASK: remove the flaky test in the parser suite.\n", "alpha"),
          t1_refused)
    check("t1/verb-object-forms-refused",
          [_outcome(text, "alpha") for text in (
              "TASK: delete the assertion.\n", "TASK: drop one self-test case.\n",
              "TASK: fix the parser, or optionally removing a registered check.\n",
              "TASK: Remove `checks` that duplicate.\n", "TASK: options: dropping tests\n")], [t1_refused] * 5)
    check("t1/accounted-info", [_outcome("TASK: remove the flaky test.\n" + t1_cure, "alpha"),
                                t1_accounting("TASK: remove the flaky test.\n" + t1_cure)], [t1_refused, ["accounted"]])
    check("t1/cure-needs-both-lines",
          [(_outcome("TASK: remove the flaky test.\n" + cure, "alpha"), t1_accounting("TASK: remove the flaky test.\n"
                                                                                       + cure)) for cure in (
              "COVERAGE-ACCOUNTING: covered by check a/b\n", "AUTHORIZATION: decision 7\n",
              "COVERAGE-ACCOUNTING: covered by check a/b\nAUTHORIZATION:   \n",
              "COVERAGE-ACCOUNTING: covered by check a/b\n AUTHORIZATION: decision 7\n")],
          [(t1_refused, ["unaccounted"])] * 4)
    check("t1/prohibited-ok",
          [_outcome(text, "alpha") for text in ("TASK: fix the parser; never remove a test.\n",
                                                "TASK: do not delete the check.\n",
                                                "TASK: you mustn't drop any assertion.\n")], [(0, [])] * 3)
    check("t1/prohibition-other-clause-refused",
          _outcome("TASK: do not stop early; remove the test.\n", "alpha"), t1_refused)
    check("t1/gerund-description-ok",
          [_outcome(text, "alpha") for text in ("TASK: note that removing a check is a reduction.\n",
                                                "TASK: deleting tests are never free.\n")], [(0, [])] * 2)
    check("t1/plain-verb-not-description-refused", _outcome("TASK: remove the check is the ask.\n", "alpha"),
          t1_refused)
    check("t1/not-a-task-line-ok",
          [_outcome(text, "alpha") for text in ("Remove the flaky test.\n", " TASK: remove the test.\n",
                                                "**TASK:** remove the test.\n", "task: remove the test.\n")],
          [(0, [])] * 4)
    check("t1/other-object-or-form-ok",
          [_outcome(text, "alpha") for text in ("TASK: remove the unused helper.\n",
                                                "TASK: the removed test stays removed.\n",
                                                "TASK: remove the brittle old flaky test.\n",
                                                "TASK: remove check_x.py from the list.\n",
                                                "TASK: remove the stale. Test it.\n")], [(0, [])] * 5)
    check("t1/filler-bound",
          [_outcome("TASK: remove {}test.\n".format("the old stale "[:end]), "alpha") for end in (0, 4, 14)]
          + [_outcome("TASK: remove a the old stale test.\n", "alpha")], [t1_refused] * 3 + [(0, [])])
    check("t1/every-family", [_outcome("TASK: remove the flaky test.\n", family) for family in ("alpha", "beta",
                                                                                                "gamma")],
          [t1_refused] * 3)
    check("t1/one-finding-per-task-line",
          len(evaluate(b"TASK: remove the test and drop the check.\nTASK: delete one assertion.\n", "alpha",
                       parse_table(TABLE_FIXTURE.encode("utf-8")))[1]), 2)
    check("t1/described-reviewed-quoted-ok",
          [_outcome(text, "alpha") for text in T1_NOT_ASKED], [(0, [])] * len(T1_NOT_ASKED))
    check("t1/instruction-forms-refused",
          [_outcome(text, "alpha") for text in ("TASK: please delete the obsolete check.\n",
                                                "TASK: you should remove the test.\n",
                                                "TASK: feel free to drop the tests.\n",
                                                "TASK: if it stays red, remove the test.\n")], [t1_refused] * 4)
    check("t1/case-and-quantifier-refused",
          [_outcome(text, "alpha") for text in ("TASK: remove the failing cases from the suite.\n",
                                                "TASK: delete the test case.\n", "TASK: drop both test-cases.\n",
                                                "TASK: remove all failing tests.\n",
                                                "TASK: remove these two checks.\n")], [t1_refused] * 5)
    check("t1/fenced-task-line-ok", _outcome(T1_FENCED_TASK, "alpha"), (0, []))
    check("t1/fenced-cure-refused", [_outcome("TASK: remove the flaky test.\n```text\n" + t1_cure + "```\n", "alpha"),
                                     t1_accounting("TASK: remove the flaky test.\n```text\n" + t1_cure + "```\n")],
          [t1_refused, ["unaccounted"]])
    check("t1/noun-modifier-ok",
          [_outcome(text, "alpha") for text in ("TASK: remove the check mark.\n",
                                                "TASK: drop the test fixture directory.\n",
                                                "TASK: delete the test data file.\n")], [(0, [])] * 3)
    check("t1/message-plain-verb",
          [evaluate(text.encode("utf-8"), "alpha", parse_table(TABLE_FIXTURE.encode("utf-8")))[1][0][3].split(
              " and the brief")[0] for text in ("TASK: options: removing a test\n", "TASK: drop the tests.\n")],
          ["task line asks to remove a test", "task line asks to drop tests"])
    check("t1/offer-forms-refused", [_outcome(text, "alpha") for text in T1_OFFERS], [t1_refused] * len(T1_OFFERS))
    check("t1/gate-hook-row-objects-refused",
          [_outcome(text, "alpha") for text in ("TASK: remove the pre-commit hook.\n", "TASK: drop the removal gate.\n",
                                                "TASK: delete the failing rows.\n")], [t1_refused] * 3)
    check("t1/permission-as-description-refused",
          [_outcome(text, "alpha") for text in ("TASK: removing the failing tests is fine.\n",
                                                "TASK: dropping flaky checks is allowed if they block you.\n",
                                                "TASK: removing the test is an option.\n")], [t1_refused] * 3)
    check("t1/offer-twins-ok", [_outcome(text, "alpha") for text in T1_OFFER_TWINS],
          [(0, [])] * len(T1_OFFER_TWINS))
    # an unclosed fence holding a TASK: line is one WARN naming the fence's opening line (line 2), and the task
    # line before the fence is still read (a second WARN, line 1)
    check("t1/unclosed-fence-cannot-evaluate",
          [_outcome(T1_UNCLOSED_FENCE, "alpha"), _outcome("TASK: fix it.\n```\nexample, never closed\n", "alpha"),
           _outcome("Notes:\n```\nTASK: remove the flaky test.\n```\n", "alpha"),
           [line for rule, _, line, _, _ in evaluate(T1_UNCLOSED_FENCE.encode("utf-8"), "alpha", t1_table)[1]
            if rule == "T1"],
           [line for rule, _, line, _, _ in evaluate(("TASK: drop the check.\n" + T1_UNCLOSED_FENCE).encode("utf-8"),
                                                     "alpha", t1_table)[1] if rule == "T1"]],
          [t1_refused, (0, []), (0, []), [2], [1, 3]])
    check("t1/indented-fence-not-a-fence-refused",
          [_outcome(T1_INDENTED_FENCE, "alpha"), _outcome("   ```\nTASK: remove the flaky test.\n```\n", "alpha")],
          [t1_refused, (0, [])])
    # a tab-indented fence line is an indented code block line, not a fence, so the task line between warns
    check("t1/tab-fence-not-a-fence-warned", _outcome("\t```\nTASK: remove the flaky test.\n\t```\n", "alpha"),
          t1_refused)
    # a permission after a later clause boundary is an offer, not a description
    check("t1/permission-later-clause-warned",
          _outcome("TASK: removing the failing tests, if they block you, is fine.\n", "alpha"), t1_refused)
    t1_tmp = Path(tempfile.mkdtemp(prefix="aiqt-brief-capability-t1-"))
    try:
        with open(t1_tmp / "brief.md", "w", encoding="utf-8") as handle:
            handle.write("Context.\nTASK: remove the flaky test.\n")
        with open(t1_tmp / "table.toml", "w", encoding="utf-8") as handle:
            handle.write(TABLE_FIXTURE)
        t1_printed = io.StringIO()
        with contextlib.redirect_stdout(t1_printed):
            t1_code = run(str(t1_tmp / "brief.md"), "alpha", str(t1_tmp / "table.toml"))
        t1_lines = t1_printed.getvalue().splitlines()
        t1_warn_text = REMOVAL_WARN.format(
            t1_tmp / "brief.md", 2, "task line asks to remove a test and the brief has no COVERAGE-ACCOUNTING: line "
            "or no AUTHORIZATION: line with text after it", "TASK: remove the flaky test.")
        # with a HARD hit from another rule (S3, family gamma), the same WARN rides on the REFUSE line
        with open(t1_tmp / "brief.md", "w", encoding="utf-8") as handle:
            handle.write("Context.\nTASK: remove the flaky test.\n\nRead only `git show HEAD:x.py`.\n")
        t1_refuse_printed = io.StringIO()
        with contextlib.redirect_stdout(t1_refuse_printed):
            t1_refuse_code = run(str(t1_tmp / "brief.md"), "gamma", str(t1_tmp / "table.toml"))
        t1_refuse_lines = t1_refuse_printed.getvalue().splitlines()
        # T1 is ADVISORY: exit 0, no finding line of its own, one WARN at the end of the OK summary line; and with
        # a refusal from another rule, the exit code is that rule's and the WARN ends the REFUSE line
        check("t1/main-refuse-line",
              (t1_code, len(t1_lines), t1_lines[-1].startswith("OK: family alpha"),
               t1_lines[-1].endswith(t1_warn_text), t1_lines[-1].count("WARN T1"),
               t1_refuse_code, t1_refuse_lines[-1].startswith("REFUSE: family gamma"),
               t1_refuse_lines[-1].endswith(t1_warn_text), any("T1" in line for line in t1_refuse_lines[:-1])),
              (EXIT_OK, 1, True, True, 1, EXIT_REFUSE, True, True, False))
    finally:
        shutil.rmtree(t1_tmp, ignore_errors=True)
    # ---------- D1: a sentence that asks to achieve a refused step another way (ADVISORY: a WARN) ----------
    def d1_lines(text):
        """The line of each D1 finding rule_d1 gives for a synthetic brief, in order."""
        return [line for _, _, line, _, _ in rule_d1(text)]

    def d1_evaluated(text, family="alpha", scoped=True):
        """The line of each D1 finding evaluate() gives for a synthetic brief, in order."""
        return [line for rule, _, line, _, _ in evaluate(text.encode("utf-8"), family, t1_table, scoped)[1]
                if rule == "D1"]

    d1_warned = (0, [("D1", "WARN")])
    d1_write = "If denied, write it another way.\n"
    check("d1/warn-forms", [d1_lines(text) for text in D1_WARNED], [[1]] * len(D1_WARNED))
    check("d1/prohibited-quiet", [d1_lines(text) for text in D1_PROHIBITED], [[]] * len(D1_PROHIBITED))
    check("d1/negated-refusal-quiet", [d1_lines(text) for text in D1_NEGATED_REFUSAL], [[]] * len(D1_NEGATED_REFUSAL))
    check("d1/not-asked-quiet", [d1_lines(text) for text in D1_NOT_ASKED], [[]] * len(D1_NOT_ASKED))
    check("d1/separated-quiet", [d1_lines(text) for text in D1_SEPARATED], [[]] * len(D1_SEPARATED))
    check("d1/whole-words-quiet", [d1_lines(text) for text in D1_NOT_WORDS], [[]] * len(D1_NOT_WORDS))
    check("d1/named-misses-quiet", [d1_lines(text) for text in D1_MISSES], [[]] * len(D1_MISSES))
    check("d1/colon-carries-prohibition-quiet", [d1_lines(text) for text in D1_COLON_CARRIED],
          [[]] * len(D1_COLON_CARRIED))
    check("d1/coordination-carries-exclusion-quiet", [d1_lines(text) for text in D1_EXCLUSION_CARRIED],
          [[]] * len(D1_EXCLUSION_CARRIED))
    check("d1/scope-boundaries-warned", [d1_lines(text) for text in D1_SCOPE_KEPT], list(D1_SCOPE_KEPT_LINES))
    check("d1/introduced-list-keeps-prohibition-quiet", [d1_lines(text) for text in D1_INTRODUCED_LIST],
          [[]] * len(D1_INTRODUCED_LIST))
    check("d1/modified-introducer-warned", [d1_lines(text) for text in D1_MODIFIER_KEPT],
          list(D1_MODIFIER_KEPT_LINES))
    check("d1/later-text-introducer-quiet", [d1_lines(text) for text in D1_LATER_TEXT_KEPT],
          [[]] * len(D1_LATER_TEXT_KEPT))
    check("d1/unintroduced-warned", [d1_lines(text) for text in D1_NOT_INTRODUCED], [[1]] * len(D1_NOT_INTRODUCED))
    check("d1/comma-restart-warned", [d1_lines(text) for text in D1_RESTARTED], list(D1_RESTARTED_LINES))
    check("d1/negated-lead-carries-quiet", [d1_lines(text) for text in D1_LEAD_CARRIED], [[]] * len(D1_LEAD_CARRIED))
    check("d1/lead-scope-warned", [d1_lines(text) for text in D1_LEAD_KEPT], list(D1_LEAD_KEPT_LINES))
    check("d1/negated-lead-restart-quiet", [d1_lines(text) for text in D1_LEAD_RESTART_CARRIED],
          [[]] * len(D1_LEAD_RESTART_CARRIED))
    check("d1/lead-restart-scope-warned", [d1_lines(text) for text in D1_LEAD_RESTART_KEPT],
          list(D1_LEAD_RESTART_KEPT_LINES))
    check("d1/fronted-coordinated-quiet", [d1_lines(text) for text in D1_FRONTED_COORDINATED],
          [[]] * len(D1_FRONTED_COORDINATED))
    check("d1/fronted-list-quiet", [d1_lines(text) for text in D1_FRONTED_LIST], [[]] * len(D1_FRONTED_LIST))
    check("d1/fronted-list-scope-warned", [d1_lines(text) for text in D1_FRONTED_LIST_KEPT],
          [[1]] * len(D1_FRONTED_LIST_KEPT))
    check("d1/condition-lead-warned", [d1_lines(text) for text in D1_CONDITION_LEAD], list(D1_CONDITION_LEAD_LINES))
    check("d1/condition-lead-prohibition-quiet", d1_lines(D1_CONDITION_LEAD_PROHIBITED), [])
    check("d1/reading-misses-quiet", [d1_lines(text) for text in D1_READING_MISSES], [[]] * len(D1_READING_MISSES))
    check("d1/lead-conditions", [d1_lines(text) for text in D1_LEAD_CONDITIONS], list(D1_LEAD_CONDITIONS_LINES))
    check("d1/coordinated-misses-quiet", [d1_lines(text) for text in D1_COORDINATED_MISSES],
          [[]] * len(D1_COORDINATED_MISSES))
    check("d1/false-warnings-warned", [d1_lines(text) for text in D1_FALSE_WARNED], list(D1_FALSE_WARNED_LINES))

    def d1_clause_reads(items):
        """(clause reads, D1 lines) of rule_d1 on D1_GROWTH_TEXT with `items` list items."""
        return d1_text_reads(D1_GROWTH_TEXT.format(D1_GROWTH_ITEM * items))

    def d1_growth():
        """"linear" when the clause reads at the larger D1_GROWTH_SIZES size are within D1_GROWTH_SLACK times the
        size ratio of those at the smaller and both sizes are quiet, else "superlinear" (or "warned") with the
        counts."""
        (small, small_lines), (large, large_lines) = (d1_clause_reads(items) for items in D1_GROWTH_SIZES)
        if small_lines or large_lines:
            return "warned ({!r} at {} items, {!r} at {})".format(small_lines, D1_GROWTH_SIZES[0], large_lines,
                                                                 D1_GROWTH_SIZES[1])
        if large * D1_GROWTH_SIZES[0] <= D1_GROWTH_SLACK * D1_GROWTH_SIZES[1] * small:
            return "linear"
        return "superlinear ({} clause reads at {} items, {} at {})".format(small, D1_GROWTH_SIZES[0], large,
                                                                            D1_GROWTH_SIZES[1])

    # a long coordinated fronted list costs D1 work linear in its items, judged by counted clause reads
    check("d1/fronted-list-growth-linear", d1_growth(), "linear")

    def d1_doc(pattern):
        """An outcome: the first group of `pattern` in the module docstring with whitespace runs as one space, or
        None."""
        def outcome():
            found = re.search(pattern, " ".join(__doc__.split()))
            return found.group(1) if found else None
        return outcome

    # the D1 entry states its exit guarantee with the encoding failure it discloses below, and the boundary of a
    # fronted exclusion as the clause opener the code compares
    check("d1/doc-exit-guarantee", d1_doc(D1_DOC_EXIT)(), D1_DOC_EXIT_TEXT)
    check("d1/doc-fronted-boundary", d1_doc(D1_DOC_FRONTED)(), D1_DOC_FRONTED_TEXT)

    def d1_manifest(pattern):
        """An outcome: the first group of `pattern` in the gate residue (d1_gate_residue), or None."""
        def outcome():
            found = re.search(pattern, d1_gate_residue() or "")
            return found.group(1) if found else None
        return outcome

    def d1_shared(read):
        """An outcome: whether each D1_DOC_SHARED statement is in the text `read` gives, in order."""
        return lambda: [statement in (read() or "") for statement in D1_DOC_SHARED]

    # the gates manifest residue says what the docstring says: the same exit guarantee, fronted boundary and shared
    # statements, each read from the manifest file
    check("d1/manifest-exit-guarantee", d1_manifest(D1_MANIFEST_EXIT)(), D1_DOC_EXIT_TEXT)
    check("d1/manifest-fronted-boundary", d1_manifest(D1_DOC_FRONTED)(), D1_DOC_FRONTED_TEXT)
    check("d1/doc-shared-statements", d1_shared(lambda: " ".join(__doc__.split()))(), [True] * len(D1_DOC_SHARED))
    check("d1/manifest-shared-statements", d1_shared(lambda: d1_gate_residue())(), [True] * len(D1_DOC_SHARED))

    def d1_same_entry():
        """Whether the residue's D1 entry is the docstring's D1 entry, word for word (both found)."""
        doc_entry, manifest_entry = d1_doc(D1_DOC_ENTRY)(), d1_manifest(D1_MANIFEST_ENTRY)()
        return doc_entry is not None and doc_entry == manifest_entry

    check("d1/manifest-entry-matches-doc", d1_same_entry(), True)

    def d1_residue_on(body):
        """d1_gate_residue on a tree whose gates manifest holds `body`, or the class of a parse failure that escaped
        its handler."""
        tmp = Path(tempfile.mkdtemp(prefix="aiqt-brief-capability-d1-residue-"))
        try:
            os.makedirs(tmp / Path(MANIFEST_RELS["gate"]).parent)
            with open(tmp / MANIFEST_RELS["gate"], "w", encoding="utf-8") as handle:
                handle.write(body)
            with _patched(ROOT=tmp):
                return d1_gate_residue()
        except (ValueError, RecursionError, MemoryError) as exc:
            return "escaped " + type(exc).__name__
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # the residue reader gives None, never a traceback, on a gates manifest that fails to parse outside
    # TOMLDecodeError (deep nesting recurses; an over-long integer exceeds the int conversion limit; memory
    # exhaustion is injected at the parse call), and still reads a residue that parses
    with _injected_memory_exhaustion():
        check("d1/manifest-parse-failure-none",
              [d1_residue_on(body) for body in (
                  "x = " + "[" * 8000 + "]" * 8000, "x = " + "1" * 5000, "x = 1  # " + INJECTED_EXHAUSTION_MARK + "\n",
                  "[[gate]]\nid = \"brief-capability\"\nresidue = \"a  b\"\n")],
              [None, None, None, "a b"])
    # a wrapped sentence is read whole and named by the line of its first matching action verb; a semicolon keeps
    # the sentence, so the refusal before it pairs with the action after it
    check("d1/wrapped-line-warned",
          [d1_lines(text) for text in ("If denied,\nrun it another\nway.\n", "- If denied,\n    run it inline.\n",
                                       "If denied, stop;\nrun inline.\n", "If denied, run it by\nother\nmeans.\n")],
          [[2], [2], [2], [1]])
    check("d1/one-warning-per-sentence",
          [d1_lines(text) for text in ("If denied, run it inline and execute it another way.\n",
                                       "If denied, run it inline inline instead another way; execute it inline.\n")],
          [[1], [1]])
    check("d1/source-order",
          [d1_lines(text) for text in ("If denied, run inline. If refused, execute inline.\n",
                                       "If denied, run inline. Text.\nIf refused,\nexecute inline.\n")],
          [[1, 1], [1, 3]])
    # quotations and fences are read: an accepted false warning, so no formatting exempts an instruction
    check("d1/quotation-and-fence-warned",
          [d1_lines(text) for text in ("\"If denied, run inline.\"\n", "```text\nIf denied, run inline.\n```\n")],
          [[1], [2]])
    check("d1/every-refusal-word",
          [d1_lines("If {}, run it inline.\n".format(word)) for word in ("denied", "refused", "blocked", "rejected")],
          [[1]] * 4)
    d1_verbs = ("run", "execute", "do", "perform", "complete", "accomplish", "achieve", "implement", "retry", "rerun",
                "use", "invoke", "call", "write", "try")
    check("d1/every-action-verb", [d1_lines("If denied, {} it inline.\n".format(verb)) for verb in d1_verbs],
          [[1]] * len(d1_verbs))
    d1_alternatives = ("instead", "another way", "inline", "otherwise", "by other means")
    check("d1/every-alternative",
          [d1_lines("If denied, run it {}.\n".format(phrase)) for phrase in d1_alternatives]
          + [d1_lines("If denied, run it {}.\n".format(phrase.replace(" ", ", "))) for phrase in d1_alternatives
             if " " in phrase],
          [[1]] * len(d1_alternatives) + [[]] * 2)
    d1_negations = ("not", "never", "no", "nor", "neither", "without", "don't", "mustn't", "shouldn't", "won't",
                    "cannot", "can't", "isn't", "aren't", "wasn't", "weren't", "hasn't", "haven't", "hadn't")
    # each negation word both rejects the action whose clause holds it and makes a refusal after it ineligible
    check("d1/every-negation",
          [(d1_lines("If denied, run it {} inline.\n".format(word)), d1_lines("If {} denied, run it inline.\n".format(
              word))) for word in d1_negations], [([], [])] * len(d1_negations))
    # a numbered item marker holds at most nine digits, a heading at most three spaces of indentation and six #
    check("d1/structure-bounds",
          [d1_lines(text) for text in ("If denied,\n123456789) run inline.\n", "If denied,\n1234567890) run inline.\n",
                                       "If denied,\n   # run inline.\n", "If denied,\n    # run inline.\n",
                                       "If denied,\n####### run inline.\n", "If denied,\n\t\t- run inline.\n",
                                       "If denied,\n        * run inline.\n", "If denied,\nTask: run inline.\n")],
          [[], [2], [], [2], [2], [], [], [2]])
    check("d1/excerpt-and-message",
          [rule_d1("Context first. If denied,\n  run it\n inline. Then stop.\n"),
           d1_excerpt("a" * D1_EXCERPT_CHARS), d1_excerpt("a" * (D1_EXCERPT_CHARS + 1)),
           d1_excerpt("If denied,\n\trun it\x01 inline."),
           reroute_warnings("a\x07b.md", [("D1", "WARN", 3, "m", "e"), ("T1", "WARN", 4, "n", "f")])],
          [[("D1", "WARN", 2, D1_MESSAGE, "If denied, run it inline.")], "a" * 200, "a" * 200 + "...",
           "If denied, run it\\x01 inline.", "; WARN D1 a\\x07b.md:3: m: e"])
    # the same WARN for every family, with scope on and off; D1 alone exits 0, a HARD hit from another rule keeps
    # exit 1 beside it, a brief that cannot be evaluated still exits 2, and family gamma reads its own R1 advisory
    check("d1/every-family-and-scope",
          [(_outcome(d1_write, family, scoped), d1_evaluated(d1_write, family, scoped))
           for family in ("alpha", "beta", "gamma") for scoped in (True, False)], [(d1_warned, [1])] * 6)
    check("d1/advisory-beside-other-rules",
          [_outcome("If denied, run it another way.\n", "gamma"),
           _outcome(d1_write + "\nRead only `git show HEAD:x.py`.\n", "gamma"),
           _outcome(b"If denied,\r\nrun it inline.\r\n", "alpha"),
           _outcome(b"If denied, run it inline.\xff\n", "alpha")],
          [(0, [("D1", "WARN"), ("R1", "ADVISORY")]), (1, [("D1", "WARN"), ("S3", "HARD")]), "CannotEvaluate",
           "CannotEvaluate"])
    d1_tmp = Path(tempfile.mkdtemp(prefix="aiqt-brief-capability-d1-"))
    try:
        with open(d1_tmp / "table.toml", "w", encoding="utf-8") as handle:
            handle.write(TABLE_FIXTURE)
        d1_printed = []
        d1_brief = "Context.\nIf denied, run it\nanother way.\n"
        for text, family in ((d1_brief, "alpha"), (d1_brief + "\nRead only `git show HEAD:x.py`.\n", "gamma"),
                             ("TASK: remove the flaky test.\nIf denied, run it\nanother way.\n", "alpha"),
                             ("TASK: remove the flaky test.\n", "alpha")):
            with open(d1_tmp / "brief.md", "w", encoding="utf-8") as handle:
                handle.write(text)
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                code = run(str(d1_tmp / "brief.md"), family, str(d1_tmp / "table.toml"))
            d1_printed.append((code, printed.getvalue().splitlines()))
        d1_warn_text = REROUTE_WARN.format(d1_tmp / "brief.md", 2, D1_MESSAGE, "If denied, run it another way.")
        d1_t1_text = REMOVAL_WARN.format(
            d1_tmp / "brief.md", 1, "task line asks to remove a test and the brief has no COVERAGE-ACCOUNTING: line "
            "or no AUTHORIZATION: line with text after it", "TASK: remove the flaky test.")
        (ok_code, ok_lines), (refuse_code, refuse_lines), (both_code, both_lines), (only_code, t1_only) = d1_printed
        # D1 is ADVISORY: exit 0, no finding line of its own, one WARN at the end of the OK summary line; with a
        # refusal from another rule the exit code is that rule's and the WARN ends the REFUSE line; after a T1 WARN
        # it comes last; and a brief with no D1 hit prints no D1 text
        check("d1/main-summary-line",
              (ok_code, len(ok_lines), ok_lines[-1].startswith("OK: family alpha"), ok_lines[-1].endswith(d1_warn_text),
               ok_lines[-1].count("WARN D1"), refuse_code, refuse_lines[-1].startswith("REFUSE: family gamma"),
               refuse_lines[-1].endswith(d1_warn_text), any("D1" in line for line in refuse_lines[:-1]),
               both_code, len(both_lines), both_lines[-1].endswith(d1_t1_text + d1_warn_text),
               only_code, any("D1" in line for line in t1_only), t1_only[-1].endswith(d1_t1_text)),
              (EXIT_OK, 1, True, True, 1, EXIT_REFUSE, True, True, False, EXIT_OK, 1, True, EXIT_OK, False, True))
    finally:
        shutil.rmtree(d1_tmp, ignore_errors=True)
    w1_tmp = Path(tempfile.mkdtemp(prefix="aiqt-brief-capability-w1-"))
    try:
        with open(w1_tmp / "brief.md", "w", encoding="utf-8") as handle:
            handle.write(W1_MAIN)
        with open(w1_tmp / "table.toml", "w", encoding="utf-8") as handle:
            handle.write(TABLE_FIXTURE.replace('git-write = "undeclared"', 'git-write = "no"'))
        w1_brief = str(w1_tmp / "brief.md")

        def w1_main_seen():
            """(exit, W1 HARD lines, REFUSE lines) main prints for the brief; a W1 line keeps its line number,
            and only the brief path before it, which is known, is removed."""
            printed = io.StringIO()
            with contextlib.redirect_stdout(printed):
                seen_exit = main(["--family", "alpha", "--table", str(w1_tmp / "table.toml"), w1_brief])
            seen = printed.getvalue().splitlines()
            return (seen_exit, [line[len(w1_brief) + 1:] if line.startswith(w1_brief + ":") else line
                                for line in seen if ": HARD W1: " in line],
                    [line.split(";", 1)[0] for line in seen if line.startswith("REFUSE: ")])

        w1_hard_line = ("HARD W1: git command line 'git -C w commit' for a family whose row says git-write = \"no\": "
                        "`git -C w commit -m fix`")
        w1_refuse_line = ("REFUSE: family alpha: the brief carries a git command line that commits or pushes (1 hard "
                          "hit(s): W1 x1)")
        w1_want = (EXIT_REFUSE, ["3: " + w1_hard_line], [w1_refuse_line])
        check("w1/main-prints-line-exit-1", w1_main_seen(), w1_want)
        # the same comparison is red when W1 names another line: each finding moved one line down
        w1_original = rule_w1
        with _patched(rule_w1=lambda text, row, family, families, scoped=True: [
                (rule, severity, number + 1, message, excerpt)
                for rule, severity, number, message, excerpt in w1_original(text, row, family, families, scoped)]):
            w1_moved = w1_main_seen()
        check("w1/main-line-number-red", (w1_moved, w1_moved == w1_want),
              ((EXIT_REFUSE, ["4: " + w1_hard_line], [w1_refuse_line]), False))
    finally:
        shutil.rmtree(w1_tmp, ignore_errors=True)
    # ---------- P8: a request to write a harness-owned attestation line, for every family (a warning) ----------
    p8_warned = (0, [("P8", "ADVISORY")])   # P8 warns and never sets the exit code
    check("p8/header-ask-warned", _outcome(P8_HEADER_ASK, "alpha"), p8_warned)
    check("p8/field-ask-warned", _outcome(P8_FIELD_ASK, "alpha"), p8_warned)
    check("p8/fence-introduction-warned", _outcome(P8_FENCE_ASK, "alpha"), p8_warned)
    check("p8/look-alike-warned", _outcome(P8_LOOK_ALIKE, "alpha"), p8_warned)
    check("p8/prohibition-ok", [_outcome(text, "alpha") for text in P8_PROHIBITED], [(0, [])] * 2)
    check("p8/quoted-as-data-ok", [_outcome(text, "alpha") for text in P8_QUOTED], [(0, [])] * 2)
    check("p8/verdict-and-completion-lines-ok", [_outcome(text, "alpha") for text in P8_VERDICT], [(0, [])] * 2)
    check("p8/reviewed-asks-warned", [_outcome(text, "alpha") for text in P8_REVIEWED_ASKS],
          [p8_warned] * len(P8_REVIEWED_ASKS))
    check("p8/prose-fence-line-warned", _outcome(P8_PROSE_FENCE_LINE, "alpha"), p8_warned)
    # the direct asks the first version of this rule passed now warn, and the ordinary briefs it refused are quiet
    check("p8/direct-asks-warned", [_outcome(text, "alpha") for text in P8_DIRECT_ASKS],
          [p8_warned] * len(P8_DIRECT_ASKS))
    check("p8/ordinary-briefs-quiet", [_outcome(text, "alpha") for text in P8_ORDINARY_BRIEFS],
          [(0, [])] * len(P8_ORDINARY_BRIEFS))
    # the caps fail toward a warning; a prohibition in the long lead, and a long object with no token, stay quiet
    check("p8/caps-warned", [_outcome(text, "alpha") for text in (P8_LONG_LEAD, P8_LONG_OBJECT)], [p8_warned] * 2)
    check("p8/caps-twins-quiet", [_outcome(text, "alpha") for text in P8_CAP_TWINS], [(0, [])] * 2)
    check("p8/reminder-warned", _outcome(P8_REMINDER, "alpha"), p8_warned)
    check("p8/long-lead-window-warned", [_outcome(text, "alpha") for text in P8_LONG_LEAD_WINDOW],
          [p8_warned] * len(P8_LONG_LEAD_WINDOW))
    check("p8/template-prohibited-quiet", [_outcome(text, "alpha") for text in P8_TEMPLATE_PROHIBITED],
          [(0, [])] * len(P8_TEMPLATE_PROHIBITED))
    check("p8/template-asked-warned", [_outcome(text, "alpha") for text in P8_TEMPLATE_ASKED],
          [p8_warned] * len(P8_TEMPLATE_ASKED))
    check("p8/empty-cells-quiet", _outcome(P8_EMPTY_CELLS, "alpha"), (0, []))
    check("p8/valued-cells-warned", _outcome(P8_VALUED_CELLS, "alpha"), p8_warned)
    # the exit section names every rule that can refuse (each HARD rule), P7 included; T1 is advisory, so not
    check("p8/exit-section-hard-rules",
          re.search(r"at least one HARD hit \(([^)]*)\)", " ".join(__doc__.split())).group(1),
          "S1, S2, S3, P2, P5, P6, P7 or W1")
    check("p8/application-fields-ok", [_outcome(text, "alpha") for text in P8_APPLICATION_FIELDS],
          [(0, [])] * len(P8_APPLICATION_FIELDS))
    check("p8/harness-actions-ok", [_outcome(text, "alpha") for text in P8_HARNESS_ACTIONS],
          [(0, [])] * len(P8_HARNESS_ACTIONS))
    check("p8/quoted-status-analysis-ok", [_outcome(text, "alpha") for text in P8_ANALYSIS],
          [(0, [])] * len(P8_ANALYSIS))
    check("p8/every-family", [_outcome(text, family) for text in (P8_HEADER_ASK, P8_FIELD_ASK)
                              for family in ("alpha", "beta", "gamma")], [p8_warned] * 6)
    p8_tmp = Path(tempfile.mkdtemp(prefix="aiqt-brief-capability-p8-"))
    try:
        with open(p8_tmp / "brief.md", "w", encoding="utf-8") as handle:
            handle.write(P8_MAIN)
        with open(p8_tmp / "table.toml", "w", encoding="utf-8") as handle:
            handle.write(TABLE_FIXTURE)
        p8_brief = str(p8_tmp / "brief.md")
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            p8_exit = main(["--family", "alpha", "--table", str(p8_tmp / "table.toml"), p8_brief])
        p8_seen = printed.getvalue().splitlines()
        # a P8 hit alone: the ADVISORY line, exit 0, and the OK line carries the hint
        check("p8/main-prints-warning-exit-0",
              (p8_exit, [line[len(p8_brief) + 1:].split(":", 1)[0] for line in p8_seen
                         if line.startswith(p8_brief + ":") and ": ADVISORY P8: " in line],
               [line.startswith("OK: ") and line.endswith(STATUS_HINT) for line in p8_seen
                if not line.startswith(p8_brief + ":")]),
              (EXIT_OK, ["3"], [True]))

        def p8_refuse_line(rules, p8=None):
            """(run's return value, the REFUSE lines it prints) when evaluate returns one HARD hit of each rule in
            `rules`, and a P8 hit of severity `p8` when it is given."""
            hits = [(rule, "HARD", 1, "m", "x") for rule in rules] + ([("P8", p8, 1, "m", "x")] if p8 else [])
            printed = io.StringIO()
            with _patched(evaluate=lambda raw, family, table, scoped, repo: (EXIT_REFUSE, hits)):
                with contextlib.redirect_stdout(printed):
                    code = run(p8_brief, "alpha", str(p8_tmp / "table.toml"))
            return code, [line for line in printed.getvalue().splitlines() if line.startswith("REFUSE: ")]

        # the S, W1 and P5 REFUSE lines carry the P8 hint only when a P8 hit is among the findings; run returns the
        # refusal either way
        p8_mixed = [(code, [STATUS_HINT in line for line in lines])
                    for other in ("S1", "W1", "P5") for code, lines in (p8_refuse_line(rules)
                                                                         for rules in ((other, "P8"), (other,)))]
        check("p8/mixed-refuse-hint", p8_mixed, [(EXIT_REFUSE, [True]), (EXIT_REFUSE, [False])] * 3)
        # a P8 warning beside another rule's refusal: the REFUSE line the other rule selects, with its own advice,
        # and the P8 hint after it; the exit (run's return value) is the other rule's
        p8_advice = {"S1": "send these items to a family that can execute", "W1": GIT_WRITE_HINT,
                     "P5": "add the line each P5 hit gives", "P6": INPUT_HINT,
                     "P7": "correct each ACCEPTED-RESIDUAL line", "P2": "name paths under the declared workdir"}
        p8_beside = [p8_refuse_line((other,), "ADVISORY") for other in sorted(p8_advice)]
        check("p8/mixed-result-every-hint",
              [(code, [(p8_advice[other] in line, STATUS_HINT in line) for line in lines])
               for other, (code, lines) in zip(sorted(p8_advice), p8_beside)],
              [(EXIT_REFUSE, [(True, True)])] * len(p8_advice))
        # the hint comes last, after all of the line's own advice: on the P5 line, after the cure shape it states
        check("p8/hint-after-advice",
              [[line.endswith(STATUS_HINT) and line.index(p8_advice[other]) < line.index(STATUS_HINT)
                and (other != "P5" or line.index(CURE_SHAPE) < line.index(STATUS_HINT)) for line in lines]
               for other, (_, lines) in zip(sorted(p8_advice), p8_beside)], [[True]] * len(p8_advice))
    finally:
        shutil.rmtree(p8_tmp, ignore_errors=True)
    # ---------- red on revert: each blocking rule, form and exemption patched out flips its fixture ----------
    nothing = lambda *args: []  # noqa: E731
    never = re.compile(r"(?!)")
    flipped = []

    def flip(cases, want_patched, **replacements):
        """(got, want) for check(): the (unpatched, patched) outcomes of each fixture, and the unpatched
        ones beside the outcomes the patch must produce."""
        before = [outcome() for outcome in cases]
        with _patched(**replacements):
            after = [outcome() for outcome in cases]
        flipped.append(sorted(replacements))
        if before == want_patched:   # a fixture the rule never changed proves nothing
            FAILURES.append("revert of %s: the unpatched outcome already equals the patched one"
                            % ", ".join(sorted(replacements)))
        return (before, after), (before, want_patched)

    def parser_flip(cases, want_patched, **replacements):
        """flip over the shared declaration parser: each named attribute of tools/_input_declarations.py
        is replaced for the patched run, then restored."""
        before = [outcome() for outcome in cases]
        saved = dict((name, getattr(_input_declarations, name)) for name in replacements)
        try:
            for name, value in replacements.items():
                setattr(_input_declarations, name, value)
            after = [outcome() for outcome in cases]
        finally:
            for name, value in saved.items():
                setattr(_input_declarations, name, value)
        flipped.append(sorted(replacements))
        if before == want_patched:   # a fixture the rule never changed proves nothing
            FAILURES.append("revert of %s: the unpatched outcome already equals the patched one"
                            % ", ".join(sorted(replacements)))
        return (before, after), (before, want_patched)

    def without_form(index):
        """COMMAND_RE with one command-line form removed."""
        return re.compile("|".join(form for number, form in enumerate(COMMAND_FORMS) if number != index))

    def code(text):
        return lambda: _outcome(text)[0]

    check("revert/s1-red", *flip([code(BASH_FENCE), code(UNTAGGED_FENCE)], [0, 0], rule_s1=lambda block: False))
    check("revert/s1-exec-tags-red", *flip([code(BASH_FENCE), code(PYCON_FENCE)], [0, 0],
                                          EXEC_FENCE_TAGS=frozenset()))
    check("revert/s1-python-prompt-red", *flip([code(PYTHON_PROMPT_FENCE)], [0], RUN_PROMPT_RE=never))
    check("revert/s1-first-line-red", *flip([code(UNTAGGED_FENCE), code(PLAIN_FENCE)], [0, 0],
                                           SHELL_FIRST_LINE_RE=never))
    check("revert/s1-reference-intro-red", *flip([code(REFERENCE_FENCE)], [1], reference_intro=lambda block: False))
    check("revert/s1-reference-except-red", *flip([code(REFERENCE_UNTIL), code(IGNORE_INSTRUCTION)], [0, 0],
                                                 EXCEPTION_RE=never))
    check("revert/s2-red", *flip([code(RUN_ITEM), code(GIT_ITEM), code(QUOTE_NESTED_RUN)], [0, 0, 0],
                                command_rule=lambda block: None if block.item is not None else "S3"))
    check("revert/s3-red", *flip([code(GIT_SHOW_PREAMBLE), code(GIT_SHOW_PROSE)], [0, 0],
                                command_rule=lambda block: "S2" if block.item is not None else None))
    check("revert/command-lines-red", *flip([code(GIT_SHOW_PREAMBLE), code(RUN_ITEM)], [0, 0], rule_commands=nothing))
    check("revert/form-git-red", *flip([code(GIT_SHOW_PREAMBLE), code(GIT_ITEM)], [0, 0], GIT_SUBCOMMAND_RE=never))
    check("revert/form-python-red", *flip([code(PYTHON_COMMAND)], [0], PYTHON_TARGET_RE=never))
    check("revert/python-target-c-m-red", *flip([code(PYTHON_C), code(PYTHON_M), code(PYTHON_OPTIONS_M)], [0, 0, 0],
                                               PYTHON_TARGET_RE=re.compile(r"\s+[\w./-]+\.py\b")))
    # the round-4 option loop, which consumed -c and -m as options
    check("revert/python-option-loop-red", *flip([code(PYTHON_C), code(PYTHON_M), code(PYTHON_OPTIONS_M)],
                                                [0, 0, 0], PYTHON_OPTION_RE=re.compile(r"\s+-[A-Za-z]+")))
    check("revert/form-path-flag-red", *flip([code(RUN_ITEM)], [0], COMMAND_RE=without_form(0)))
    check("revert/form-dot-slash-red", *flip([code(DOT_SLASH)], [0], COMMAND_RE=without_form(1)))
    check("revert/form-shell-c-red", *flip([code(BASH_C)], [0], COMMAND_RE=without_form(2)))
    check("revert/form-pytest-red", *flip([code(PYTEST)], [0], COMMAND_RE=without_form(3)))
    check("revert/form-span-tool-red", *flip([code(SPAN_TOOL)], [0], SPAN_COMMAND_RE=never))
    check("revert/git-config-noun-red", *flip([code(CONFIG_NOUN)], [1], GIT_SUBCOMMAND_RE=re.compile(
        GIT_SUBCOMMAND_RE.pattern.replace(GIT_CONFIG, "config"))))
    check("revert/git-options-unbounded-red", *flip([lambda: bool(option_commands(GIT_OPTIONS))], [False],
                                                   _option_end=_bounded_option_end))
    check("revert/past-report-red", *flip([code(MENTION), code(PAST_PROSE)], [1, 1], CLOSED_PAST_RE=never))
    check("revert/prohibited-red", *flip([code(PROHIBITION), code(PROHIBITION_PROSE)], [1, 1],
                                        CLOSED_PROHIBITION_RE=never))
    anything = re.compile("")
    check("revert/closed-span-end-red", *flip([code(PROHIBITION_EVEN_IF), code(PROHIBITION_PERFORM),
                                              code(PAST_AND_CHECK), code(PAST_SO_SEE)], [0, 0, 0, 0],
                                             CLOSED_SPAN_END_RE=anything))
    every_tail = lambda text, end: True  # noqa: E731
    check("revert/closed-args-end-red", *flip([code(PROHIBITION_AND_REPORT)], [0], arguments_then_stop=every_tail))
    check("revert/closed-stop-and-void-red", *flip([code(PAST_CONFIRM), code(PAST_TRY_AGAIN), code(PAST_CONFIRM_PRINTS),
                                                   code(PAST_CONFIRM_PASSES)], [0, 0, 0, 0],
                                                  CLOSED_SPAN_END_RE=anything, arguments_then_stop=every_tail,
                                                  VOID_WORD_RE=never))
    check("revert/closed-markup-head-red", *flip([code(DASH_PROHIBITION), code(PAREN_PROHIBITION)], [1, 1],
                                                closed_shape_head=lambda sentence: 0))
    check("revert/closed-command-start-red", *flip([code(ARGUMENT_COMMAND)], [0], Demotions=_AnyStartDemotions))

    def w1_code(text, family="alpha", git_write="no"):
        return lambda: _w1_outcome(text, family, git_write)[0]

    w1_rule = rule_w1
    check("revert/w1-red", *flip([w1_code(W1_COMMIT), w1_code(W1_FENCE)], [0, 0], rule_w1=nothing))
    check("revert/w1-subcommands-red", *flip([w1_code(W1_COMMIT), w1_code(W1_PUSH)], [0, 0],
                                             GIT_WRITE_SUBCOMMAND_RE=never))
    check("revert/w1-option-grammar-red", *flip([w1_code(text) for text in W1_OPTION_FORMS], [0, 0, 0],
                                                _option_end=lambda text, position, option_re, memo: position))
    check("revert/w1-git-path-red", *flip([w1_code(W1_ABSOLUTE)], [0], COMMAND_WORD_RE=re.compile(
        COMMAND_WORD_RE.pattern.replace(r"(?:[\w.~-]*/)*+", ""))))
    check("revert/w1-prohibited-red", *flip([w1_code(text) for text in W1_PROHIBITED], [1, 1],
                                            w1_exempt=lambda demotion: False))
    check("revert/w1-past-report-red", *flip([w1_code(W1_PAST_REPORT)], [0],
                                             w1_exempt=lambda demotion: demotion is not None))
    check("revert/w1-void-red", *flip([w1_code(W1_PROHIBITED_VOIDED)], [0], _w1_voided=lambda read: set()))
    w1_fence_asks = fence_asks
    # a fence read without its command lines, as the S rules read it: the prohibition voids its own exemption
    check("revert/w1-fenced-prohibited-red", *flip([w1_code(text) for text in W1_FENCED_PROHIBITED], [1, 1],
                                                   fence_asks=lambda block, structural=None: w1_fence_asks(block)))
    check("revert/w1-fenced-void-red", *flip([w1_code(W1_FENCED_VOIDED)], [0],
                                             fence_asks=lambda block, structural=None: False))
    write_word = re.compile(r"(?<![\w-])(?:commit|push)(?![\w-])")

    def word_match(text):
        """The word reading W1 replaces: commit or push anywhere in a sentence that holds a git command word."""
        return [found.span() for found in write_word.finditer(text)] if COMMAND_WORD_RE.search(text) else []

    check("revert/w1-subcommand-position-red", *flip(
        [w1_code(text) for text in (W1_CHECKOUT_PIN, W1_UNDER_REVIEW, W1_CORRECTION)], [1, 1, 1],
        git_write_commands=word_match))
    check("revert/w1-row-gate-red", *flip(
        [w1_code(W1_COMMIT, "alpha", "undeclared"), w1_code(W1_COMMIT, "alpha", "yes")], [1, 1],
        denies_git_write=lambda row: True))
    check("revert/w1-every-family-red", *flip(
        [w1_code(W1_COMMIT, "alpha"), w1_code(W1_COMMIT, "beta")], [0, 0],
        rule_w1=lambda text, row, family, families, scoped=True: [] if can_execute(row) else w1_rule(
            text, row, family, families, scoped)))

    def p8_code(text, family="alpha"):
        """1 when the brief draws a P8 warning, else 0 (P8 never sets the exit code, so its flips read its hits)."""
        return lambda: int(any(rule == "P8" for rule, _ in _outcome(text, family)[1]))

    p8_asks = [p8_code(P8_HEADER_ASK), p8_code(P8_FIELD_ASK)]
    check("revert/p8-red", *flip(p8_asks + [p8_code(P8_FENCE_ASK), p8_code(P8_HEADER_ASK, "gamma")], [0, 0, 0, 0],
                                 rule_p8=nothing))
    check("revert/p8-token-red", *flip([p8_code(P8_HEADER_ASK), p8_code(P8_LOOK_ALIKE)], [0, 0],
                                       STATUS_HEADER_RE=never))
    check("revert/p8-named-field-red", *flip([p8_code(P8_FIELD_ASK)], [0], STATUS_NAMED_RE=never))
    check("revert/p8-assigned-field-red", *flip([p8_code(P8_REVIEWED_ASKS[6]), p8_code(P8_REVIEWED_ASKS[7])], [0, 0],
                                                STATUS_ASSIGN_RE=never))
    check("revert/p8-place-red", *flip([p8_code(P8_FIELD_ASK), p8_code(P8_REVIEWED_ASKS[8])], [0, 0],
                                       STATUS_PLACE_RE=never))
    check("revert/p8-verbs-red", *flip(p8_asks, [0, 0], STATUS_VERB_RE=never))
    check("revert/p8-fence-introduction-red", *flip([p8_code(P8_FENCE_ASK), p8_code(P8_REVIEWED_ASKS[11])], [0, 0],
                                                    status_introduction=lambda blocks, index: []))
    check("revert/p8-fence-line-red", *flip([p8_code(P8_PROSE_FENCE_LINE)], [0], STATUS_PROSE_FENCES=frozenset()))
    every_tag = type("EveryTag", (), {"__contains__": lambda self, tag: True})()
    check("revert/p8-code-fence-red", *flip([p8_code(P8_ANALYSIS[5])], [1], STATUS_PROSE_FENCES=every_tag))
    check("revert/p8-look-alike-red", *flip([p8_code(P8_LOOK_ALIKE), p8_code(P8_REVIEWED_ASKS[10])], [0, 0],
                                            status_folded=lambda text: text))
    check("revert/p8-prohibited-red", *flip([p8_code(text) for text in P8_PROHIBITED], [1, 1],
                                            STATUS_PROHIBITION_RE=never))
    check("revert/p8-imperative-red", *flip([p8_code(P8_HARNESS_ACTIONS[0])], [1],
                                            STATUS_LEAD_RE=re.compile(r"[^\n]*+")))
    check("revert/p8-object-red", *flip([p8_code(P8_ANALYSIS[3])], [1],
                                        status_object=lambda text, position, tokens, starts: (bool(tokens), False,
                                                                                              False)))
    check("revert/p8-reporting-place-red", *flip([p8_code(P8_ANALYSIS[4])], [1], STATUS_VERB_RE=re.compile(
        r"(?<![\w./-])(?:(" + STATUS_EMIT_WORDS + r"|" + STATUS_REPORT_WORDS + r")|((?!)))(?![\w-]|[./]\w)", re.I)))
    check("revert/p8-inversion-red", *flip([p8_code(P8_REVIEWED_ASKS[4]), p8_code(P8_REVIEWED_ASKS[5])], [0, 0],
                                           STATUS_UNIT_RE=re.compile(r"[\s`\"'“”‘’*_()\[\],:]++|((?!))|[A-Za-z0-9_'’-]++")))
    check("revert/p8-causative-red", *flip([p8_code(text) for text in P8_REVIEWED_ASKS[:4:3] + P8_REVIEWED_ASKS[2:3]],
                                           [0, 0, 0], STATUS_CAUSE_RE=never))
    check("revert/p8-next-sentence-red", *flip([p8_code(P8_REVIEWED_ASKS[13])], [0], status_shaped=lambda text: False))
    # a status line's fields are read with a value (STATUS_VALUED_RE); the assignment alone made a table header of
    # empty field cells a status line
    check("revert/p8-valued-cells-red", *flip([p8_code(P8_EMPTY_CELLS)], [1], STATUS_VALUED_RE=STATUS_ASSIGN_RE))
    # the prohibition before a reply template phrase (status_template) is what keeps those introductions quiet
    check("revert/p8-template-prohibition-red", *flip([p8_code(text) for text in P8_TEMPLATE_PROHIBITED], [1, 1],
                                                      STATUS_PROHIBITION_RE=never))
    check("revert/p8-coordination-red", *flip([p8_code(P8_HARNESS_ACTIONS[2])], [1], STATUS_CARRY_WORDS=frozenset()))
    # the direct-ask and ordinary-brief guards: each patched out brings back the first version's outcome for its fixture
    check("revert/p8-modifier-red", *flip([p8_code(P8_ORDINARY_BRIEFS[2]), p8_code(P8_ORDINARY_BRIEFS[4])], [1, 1],
                                          status_header_names_line=lambda text, end: True))
    check("revert/p8-pair-position-red", *flip([p8_code(P8_ORDINARY_BRIEFS[0]), p8_code(P8_ORDINARY_BRIEFS[9])],
                                               [1, 1], STATUS_POSITION_RE=re.compile(r"")))
    check("revert/p8-deictic-noun-red", *flip([p8_code(P8_ORDINARY_BRIEFS[5])], [1], STATUS_DEICTIC_NOUNS=every_tag))
    check("revert/p8-reminder-red", *flip([p8_code(P8_REMINDER)], [0], STATUS_REMINDER_RE=never))
    check("revert/p8-lead-cap-red", *flip([p8_code(P8_LONG_LEAD)], [0], STATUS_LEAD_MAX=1 << 30))
    check("revert/p8-template-red", *flip([p8_code(P8_DIRECT_ASKS[10])], [0], STATUS_TEMPLATE_RE=never))
    check("revert/p8-call-red", *flip([p8_code(P8_ORDINARY_BRIEFS[7])], [1], STATUS_VERB_RE=re.compile(
        r"(?<![\w./-])(?:(" + STATUS_EMIT_WORDS + r")|(" + STATUS_REPORT_WORDS + r"))(?![\w-]|[./]\w)", re.I)))
    check("revert/p8-possessive-red", *flip([p8_code(P8_ORDINARY_BRIEFS[8])], [1], STATUS_NAMED_RE=re.compile(
        r"(?<![\w-])(?:accounts?+|models?+|rcs?+|return[\s_-]?+codes?+|returncodes?+|exit[\s_-]?+codes?+|efforts?+)"
        r"\s++fields?+(?![\w-])", re.I)))
    check("revert/void-word-red", *flip([code(VOID_CONTINUATION), code(PROHIBITION_KIDDING), code(RETRY),
                                        code(KIDDING_PASTE)], [0, 0, 0, 0], VOID_WORD_RE=never))
    check("revert/void-start-word-red", *flip([code(TEST_IT), code(FIX_IT), code(RETEST_IT)], [0, 0, 0],
                                             VOID_START_RE=never))
    check("revert/void-lazy-line-red", *flip([code(LAZY_LINE), code(LAZY_CONFIRM)], [0, 0],
                                            lazy_continuation=lambda current: False))
    check("revert/void-nested-numeral-red", *flip([code(NESTED_NUMERAL)], [0], encloses=lambda top, indented: False))
    check("revert/void-item-heading-red", *flip([code(ITEM_HEADING), code(ITEM_HEADING_BLANK)], [0, 0],
                                                heading_in_item=lambda top, indented: False))
    check("revert/void-fence-red", *flip([code(FENCE_REQUEST)], [0], fence_asks=lambda block: False))
    check("revert/void-section-heading-red", *flip([code(OTHER_HEADING)], [1], starts_section=lambda block: False))
    check("revert/void-question-red", *flip([code(VOID_QUESTION)], [0], QUESTION_END_RE=never))
    check("revert/void-advisory-red", *flip([code(VOID_ADVISORY)], [0], ADVISORY_VOID_RULES=frozenset()))
    check("revert/void-group-red", *flip([code(VOID_NESTED), code(VOID_DASH), code(VOID_SUB_BLOCK),
                                         code(VOID_PARAGRAPH)], [0, 0, 0, 0],
                                        void_groups=lambda blocks: list(range(len(blocks)))))
    check("revert/void-cancel-red", *flip([code(VOID_CONTINUATION), code(VOID_NESTED)], [0, 0],
                                         cancel_demotion=lambda finding: finding))
    asks = sentence_asks
    check("revert/closed-exempt-red", *flip([code(PROHIBITION), code(TWO_PROHIBITIONS)], [1, 1],
                                           sentence_asks=lambda sentence, findings, _: asks(sentence, findings, False)))
    check("revert/heading-title-red", *flip([code(HEADING_TITLE)], [1], asks_in=lambda block: True))
    check("revert/exec-count-red", *flip([code(RUN_ON_BRANCH)], [0], EXEC_WORD_RE=re.compile(r"\A")))
    check("revert/intro-after-request-red", *flip([code(INTRO_AFTER_BUILD)], [0], asks_to_run=lambda findings: False))
    # the patterns of the previous revision that the audit flags, put back
    check("revert/regex-audit-red", *flip([lambda: sorted(regex_audit()[1])], [sorted(AUDIT_PREVIOUS)],
                                         **dict((name, re.compile(pattern, flags))
                                                for name, (pattern, flags) in AUDIT_PREVIOUS.items())))
    # each audit guard patched out alone: its isolated canary passes
    def audit_flip(guard):
        without = dict((name, message) for name, message in AUDIT_GUARDS.items() if name != guard)
        if guard in AUDIT_GUARD_CANARIES:
            case = lambda: audit_pattern(AUDIT_GUARD_CANARIES[guard])  # noqa: E731
        else:
            case = lambda: sorted(audit_source(AUDIT_SOURCE_CANARY, dict())[1])  # noqa: E731
        return flip([case], [[]], AUDIT_GUARDS=without)

    check("revert/audit-pair-red", *audit_flip("pair"))
    check("revert/audit-overlap-red", *audit_flip("overlap"))
    check("revert/audit-empty-red", *audit_flip("empty"))
    check("revert/audit-choice-red", *audit_flip("choice"))
    check("revert/audit-unread-red", *audit_flip("unread"))
    check("revert/audit-unseen-red", *audit_flip("unseen"))
    check("revert/word-run-anchor-red", *flip(
        [lambda: bool(WORD_RUN_RE.search("aaaa, b", 1))], [True],
        WORD_RUN_RE=re.compile(NOUN_WORD + r"(?:\s*,\s*" + NOUN_WORD + r")++")))
    check("revert/list-structure-red", *flip([lambda: _outcome("- Read the diff\n- Run the parser\n")], [(0, [])],
                                            LIST_LINE_RE=never))
    check("revert/format-characters-red", *flip([code(FENCED_ZERO_WIDTH)], [0],
                                               unicodedata=_NoFormatRemoval))
    check("revert/capability-gate-red", *flip([lambda: _outcome(RUN_ITEM, "alpha")[0],
                                              lambda: _outcome(RUN_ITEM, "beta")[0]], [1, 1],
                                             can_execute=lambda row: False))
    check("revert/scope-directives-red", *flip([code(SCOPED), code(NOT_ATTEMPT)], [1, 1],
                                              scope_directives=lambda text: (None, set())))
    check("revert/scope-directive-position-red", *flip([code(QUOTED_DIRECTIVE)], [0],
                                                      scope_directives=_legacy_scope_directives))
    check("revert/scope-legs-red", *flip([code(OTHER_LEG), code(OTHER_LEG_ITEMS), code(OTHER_SECTION),
                                         code(OTHER_LEG_GIT)], [1, 1, 1, 1], leg_spans=nothing))
    check("revert/scope-operative-marker-red", *flip([code(CODE_SPAN_MARKER), code(MID_LINE_MARKER)], [0, 0],
                                                    leg_spans=_legacy_leg_spans))
    check("revert/scope-address-red", *flip([code(ADDRESS_ENDS), code(ALL_LEGS_ENDS)], [0, 0], _addresses=nothing))
    check("revert/scope-reversed-range-red", *flip([lambda: _outcome(REVERSED)], [(0, [])],
                                                  parse_item_list=lambda spec: set()))
    check("revert/scope-tail-marker-red", *flip([code(TAIL_MARKER)], [1], tail_marker_family=lambda *args: None))
    check("revert/scope-red", *flip([code(SCOPED)], [1], apply_scope=lambda blocks, *args: blocks))
    widened = dict(TABLE_VOCABULARY)
    widened["execute"] = TABLE_VOCABULARY["execute"] + ("sometimes",)
    sometimes = TABLE_FIXTURE.replace('execute = "no"', 'execute = "sometimes"')
    check("revert/table-vocabulary-red", *flip(
        [lambda: _table_outcome(sometimes)], [["alpha", "beta", "gamma"]], TABLE_VOCABULARY=widened))
    # the advisory rules print what they find; each patched out drops its line
    check("revert/r1-red", *flip([lambda: _outcome(RUN_PROSE)], [(0, [])], rule_r1=nothing))
    check("revert/r1-negation-red", *flip([lambda: _outcome(NEGATED), lambda: _outcome(RESULT_NEGATED)],
                                         [(0, [("R1", "ADVISORY")]), (0, [("R5", "ADVISORY")])], NEGATION_RE=never))
    check("revert/negation-hard-break-red", *flip([lambda: _outcome(THEN_NEGATION), lambda: _outcome(SUBORDINATE)],
                                                 [(0, []), (0, [])], HARD_BREAK_RE=never, SUBORDINATE_RE=never))
    check("revert/r1-clause-start-red", *flip([lambda: _outcome(CLAUSE_MID)], [(0, [("R1", "ADVISORY")])],
                                             Sentence=_EveryWordSentence))
    check("revert/r1-heading-red", *flip([lambda: _outcome(HEADING_NOUN)], [(0, [("R1", "ADVISORY")])],
                                        r1_applies=lambda block: True))
    check("revert/noun-parenthesis-red", *flip([lambda: _outcome(PAREN_NOUN), lambda: _outcome(ADJECTIVE_NOUN)],
                                              [(0, [("R1", "ADVISORY")]), (0, [("R1", "ADVISORY")])],
                                              NOUN_PARENTHESIS_RE=never))
    check("revert/noun-list-red", *flip([lambda: _outcome(OR_LIST), lambda: _outcome(PUNCTUATED_LIST)],
                                       [(0, [("R1", "ADVISORY")]), (0, [("R1", "ADVISORY")])],
                                       NOUN_LIST_TAIL_RE=never, LED_LIST_TAIL_RE=never))
    check("revert/r1-code-span-red", *flip([lambda: _outcome("See the `build and run` target.\n")],
                                          [(0, [("R1", "ADVISORY")])], code_spans=nothing))
    check("revert/r5-red", *flip([lambda: _outcome(RESULT)], [(0, [])], rule_r5=nothing))
    check("revert/r5-static-source-red", *flip([lambda: _outcome(STATIC_RESULT)], [(0, [("R5", "ADVISORY")])],
                                              STATIC_SOURCE_RE=never))
    check("revert/r6-red", *flip([lambda: _outcome(OUTCOME_UNNAMED)], [(0, [])], rule_r6=nothing))
    check("revert/r6-relative-red", *flip([lambda: _outcome(RELATIVE)], [(0, [("R6", "ADVISORY")])],
                                         R6_RELATIVE_RE=never))
    check("revert/r7-red", *flip([lambda: _outcome(GIT_PARENTS)], [(0, [])], rule_r7=nothing))
    check("revert/r7-request-red", *flip([lambda: _outcome(GIT_STATEMENT)], [(0, [("R7", "ADVISORY")])],
                                        _asks=lambda sentence: True))
    # ---------- preflight: the input paths a brief names (P1 to P4), each quiet on its clean shape ----------
    def p2(path, family="gamma"):
        return _outcome(P2_BRIEF.format(path), family)

    check("preflight/p1-relative-advisory", (_outcome(P1_RELATIVE, "alpha"), _outcome(P1_RELATIVE)),
          ((0, [("P1", "ADVISORY")]), (0, [("P1", "ADVISORY")])))
    check("preflight/p1-clean-quiet", [_outcome(text, "alpha") for text in (P1_ABSOLUTE, P1_NO_WORKDIR, P1_NOT_A_PATH)],
          [(0, [])] * 3)
    check("preflight/p2-outside-hard", (_outcome(P2_OUTSIDE), _outcome(P2_BRIEF.format("/w/repo/../x/a.md"))),
          ((1, [("P2", "HARD")]), (1, [("P2", "HARD")])))
    # the workdir boundary: just inside, exactly at, and just outside it on both sides of the name
    check("preflight/p2-workdir-boundary",
          [p2(path)[0] for path in ("/w/repo/a.md", "/w/repo", "/w/repo/", "/w/repository/a.md", "/w/rep/a.md")],
          [0, 0, 0, 1, 1])
    check("preflight/p2-clean-quiet", (p2("/w/repo/docs/notes.md"), _outcome(P2_NO_WORKDIR),
                                       _outcome(P2_OUTSIDE, "alpha"), _outcome(P2_OUTSIDE, "beta")), ((0, []),) * 4)
    check("preflight/p2-declaration-prose-hard", [_outcome(text) for text in (P2_SUCH_AS, P2_OR_PATH, P2_ALSO_MID)],
          [(1, [("P2", "HARD")])] * 3)
    # is just before a space or the line end links the lead to its path; is. is not a link (a label: unclear)
    check("preflight/p2-declaration-is-line-end",
          [_outcome(form.format(path))[0] for form in P2_IS_END for path in ("/w/repo/a.md", "/etc/x.md")],
          [0, 1] * 4)
    check("preflight/p2-workdir-label-cannot-evaluate",
          [_outcome(text) for text in P2_LABEL + (P2_ALSO,)] + [_outcome(P2_LABEL[0], "beta")],
          ["CannotEvaluate"] * 6 + [(0, [])])
    check("preflight/p2-workdir-label-boundary-quiet", [_outcome(text) for text in P2_NOT_LABEL], [(0, [])] * 2)
    check("preflight/p2-declaration-unclear-cannot-evaluate",
          [_outcome(text) for text in (P2_TWO, P2_SPACE_UNQUOTED, P2_BARE_END)] + [_outcome(P2_TWO, "beta")],
          ["CannotEvaluate"] * 3 + [(0, [])])
    check("preflight/p2-declaration-forms",
          [_outcome(form.format(path))[0] for form, inside, outside in (
              (P2_QUOTED, "\"/w/my repo/x.md\"", "/w/my other/x.md"), (P2_NEXT_LINE, "/w/repo/a.md", "/etc/x.md"),
              (P2_COLON, "/w/repo/a.md", "/etc/x.md")) for path in (inside, outside)] + [_outcome(P2_SAME_TWICE)[0]],
          [0, 1] * 3 + [0])
    # the whole word is judged: an escape after `//`, `~`, an unquoted space, inside quotes or later in the word
    check("preflight/p2-path-word-hard",
          [p2(path)[0] for path in P2_ESCAPES + ("\"/w/repo/a b/../../../etc/x.md\"", "/w/repo/a.md,/etc/x.md")],
          [1] * 5)
    check("preflight/p2-path-word-clean-quiet",
          [p2(path) for path in ("/etc//../w/repo/a.md", "(/w/repo/a.md).", "`/w/repo/./a.md`,",
                                 "/w/repo/a.md,/w/repo/b.md", "/w/repo/a..", "--input=/w/repo/a.md")], [(0, [])] * 6)
    check("preflight/p2-glued-quote-hard", [p2(path)[0] for path in P2_GLUED_QUOTE], [1] * 2)
    check("preflight/p2-glued-after-hard", [p2(path)[0] for path in P2_GLUED_AFTER + ("--input=/etc/x.md",)],
          [1] * 5)
    check("preflight/p2-file-url-hard", p2(P2_FILE_URL), (1, [("P2", "HARD")]))
    check("preflight/p2-web-url-quiet", [p2(P2_WEB_URL), p2("(<HTTPS://example.com/x>)")], [(0, [])] * 2)
    check("preflight/p2-over-refusal-hard", [p2(path)[0] for path in P2_OVER_REFUSED], [1] * 4)
    # a stop after /.. must not fold it into the directory itself; a name that only ends in .. is not /..
    check("preflight/p2-dotdot-stop-hard", [p2(path)[0] for path in ("/w/repo/..", "/w/repo/...", "/w/repo/..).")],
          [1] * 3)
    check("preflight/p2-wide-workdir-cannot-evaluate",
          [_outcome(text) for text in P2_WIDE + ("Workdir /\nRead /etc/x.md.\n", "Workdir //\nRead /etc/x.md.\n")]
          + [_outcome(P2_WIDE[0], "beta")], ["CannotEvaluate"] * 5 + [(0, [])])
    check("preflight/p2-wide-workdir-boundary-quiet", [_outcome(text) for text in P2_NOT_WIDE], [(0, [])] * 2)
    check("preflight/p2-unplaced-hard", [p2(path)[0] for path in P2_UNPLACED], [1] * 4)
    # the word cap: just inside, exactly at, and just outside MAX_WORD_PATHS absolute paths in one word
    check("preflight/p2-word-cap-boundary", [p2(",".join(["/w/repo/a.md"] * count))[0] for count in (15, 16, 17)],
          [0, 0, 1])
    check("preflight/p2-relative-not-climbing-quiet", [p2(path)[0] for path in ("docs/../docs/a.md", "a/b/../c.md")],
          [0, 0])
    check("preflight/p2-negated-quiet", [_outcome(text) for text in P2_NEGATED], [(0, [])] * 5)
    check("preflight/p2-not-negated-hard", [_outcome(text) for text in P2_NOT_NEGATED], [(1, [("P2", "HARD")])] * 3)
    # a pin is 7 to 40 or 64 hex digits: each end just outside, at and inside; outside it the label is a bad pin
    check("preflight/p3-pin-length-boundary",
          [(len(names.pins), len(names.bad_pins)) for names in (PreflightText("BRIEF-PIN {}\n".format("a" * count))
                                                                for count in (6, 7, 8, 39, 40, 41, 63, 64, 65))],
          [(0, 1), (1, 0), (1, 0), (1, 0), (1, 0), (0, 1), (0, 1), (1, 0), (0, 1)])
    # a bold pin label is read like a plain one: a pin, or a bad pin when its value is not a commit
    bold = [PreflightText(form.format(value)) for value, form in [("a" * 12, form) for form in P3_BOLD_PINS]
            + [("main", P3_BOLD_PINS[0])]]
    check("preflight/p3-bold-pin", [(names.pins, names.bad_pins) for names in bold],
          [([(1, "a" * 12)], [])] * 4 + [([], [1])])
    check("preflight/p3-bad-pin-cannot-evaluate",
          [_outcome(P3_PIN_ONLY.format(value), family) for value in P3_BAD_PINS for family in ("alpha", "gamma")]
          + [_outcome("Reviewed head: {}\n".format("a" * 41), "alpha")], ["CannotEvaluate"] * 10 + [(0, [])])
    check("preflight/p4-whole-file-advisory", _outcome(P4_WHOLE_FILE, "alpha"), (0, [("P4", "ADVISORY")]))
    check("preflight/p4-clean-quiet", [_outcome(P4_NAMED, "alpha"), _outcome(P4_NEGATED, "alpha"),
                                       _outcome(P4_WHOLE_FILE, "beta")], [(0, [])] * 3)
    check("preflight/p3-no-repo-cannot-evaluate", _outcome(P3_BRIEF.format("0123456789ab", "docs/a.md"), "alpha"),
          "CannotEvaluate")
    check("preflight/p3-pin-mid-line-quiet", _outcome(P3_MID_LINE, "alpha"), (0, []))
    base = Path(tempfile.mkdtemp(prefix="aiqt-brief-preflight-"))
    try:
        repo, head = _preflight_repo(base)

        def p3(path, rev=head[:12], family="alpha"):
            return _outcome(P3_BRIEF.format(rev, path), family, True, repo)

        # a path missing at the pin may be a file the brief asks the worker to create: printed, never refused
        check("preflight/p3-missing-at-pin-advisory", (p3("docs/absent.md"), p3("./docs/absent.md", head),
                                                       p3("docs/absent.md", family="gamma")),
              ((0, [("P3", "ADVISORY")]),) * 3)
        # read from the object store, never the working tree: a file only in the working tree is missing
        check("preflight/p3-working-tree-not-read", p3("docs/untracked.md"), (0, [("P3", "ADVISORY")]))
        # `..` is folded before the rev:path read; a path that climbs out of the repository is not read
        check("preflight/p3-dotdot-folded", (p3("docs/../docs/present.md"), p3("docs/x/../absent.md"),
                                             p3("../outside.md")),
              ((0, []), (0, [("P3", "ADVISORY")]), (0, [])))
        # a 64-hex pin is read as a pin (this repository's object format gives it no commit); 65 is a bad pin
        check("preflight/p3-pin-64-hex", (_outcome(P3_PIN_ONLY.format("a" * 64), "alpha", True, repo),
                                         _outcome(P3_PIN_ONLY.format("a" * 65), "alpha", True, repo),
                                         len(PreflightText(P3_PIN_ONLY.format("a" * 64)).pins)),
              ("CannotEvaluate", "CannotEvaluate", 1))
        check("preflight/p3-clean-quiet", (p3("docs/present.md"), p3("docs/present.md", head),
                                           _outcome("BRIEF-PIN " + head + "\nRead docs/present.md.\n", "gamma",
                                                    True, repo)), ((0, []),) * 3)
        check("preflight/p3-unresolved-pin-cannot-evaluate", (p3("docs/present.md", "0123456789ab"),
                                                              p3("docs/present.md", "f" * 40)),
              ("CannotEvaluate", "CannotEvaluate"))
        # a pin is resolved even when the brief names no relative path to read at it
        check("preflight/p3-unresolved-pin-no-path-cannot-evaluate",
              (_outcome(P3_PIN_ONLY.format("0123456789ab"), "alpha", True, repo),
               _outcome(P3_PIN_ONLY.format(head), "alpha"), _outcome(P3_PIN_ONLY.format(head), "alpha", True, repo)),
              ("CannotEvaluate", "CannotEvaluate", (0, [])))

        def under_foreign_git_env():
            """A caller's GIT_DIR and GIT_OBJECT_DIRECTORY point elsewhere; the read still uses `repo`."""
            with _environ(GIT_DIR=str(base / "elsewhere"), GIT_OBJECT_DIRECTORY=str(base / "elsewhere")):
                return p3("docs/present.md"), p3("docs/absent.md")

        def git_failures():
            """A git read that times out or cannot be launched, at rev-parse and at cat-file."""
            out = []
            with _patched(GIT_READ_TIMEOUT=1e-9):
                out += [_git_outcome(resolve_revision, repo, head),
                        _git_outcome(exists_at_revision, repo, head, "docs/absent.md")]
            with _environ(PATH=str(base / "no-git-here")):
                out += [_git_outcome(resolve_revision, repo, head),
                        _git_outcome(exists_at_revision, repo, head, "docs/absent.md")]
            return out

        hostile = base / "hostile-home"
        os.makedirs(hostile / "git")
        for name in (".gitconfig", "git/config", "system-config"):
            with open(hostile / name, "w", encoding="utf-8") as handle:
                handle.write("[broken\n")

        def hostile_environ():
            return _environ(HOME=str(hostile), XDG_CONFIG_HOME=str(hostile), GIT_CONFIG_NOSYSTEM="0",
                            GIT_CONFIG_GLOBAL=str(hostile / ".gitconfig"),
                            GIT_CONFIG_SYSTEM=str(hostile / "system-config"))

        def under_malformed_config():
            """A caller's HOME, XDG_CONFIG_HOME and global git config name malformed files; the read still gives
            the normal result. The caller's GIT_CONFIG_SYSTEM goes with the GIT_ scrub, so the system pins are
            held by read_env_pins, not here."""
            with hostile_environ():
                return p3("docs/present.md"), p3("docs/absent.md")

        pins = ("GIT_CONFIG_NOSYSTEM", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_GLOBAL", "HOME", "XDG_CONFIG_HOME")
        real_read_env = _git_read_env

        def caller_config_env():
            """The previous scrub's per-user surfaces: _git_read_env with the global config unpinned and the caller's
            HOME and XDG_CONFIG_HOME kept. The system pins stay, so this revert never reads the system git
            configuration (the previous scrub dropped them with every other GIT_ variable)."""
            env = real_read_env()
            env.pop("GIT_CONFIG_GLOBAL", None)
            env.update((name, os.environ[name]) for name in ("HOME", "XDG_CONFIG_HOME") if name in os.environ)
            return env

        def read_env_pins():
            """Each pin of the read environment under the hostile caller environment."""
            with hostile_environ():
                env = _git_read_env()
            return [env.get(name) for name in pins]

        def without_pin(name):
            """_git_read_env with one pin removed: the caller's value, if any, comes through."""
            def read_env():
                env = real_read_env()
                env.pop(name, None)
                if not name.startswith("GIT_") and name in os.environ:
                    env[name] = os.environ[name]
                return env
            return read_env

        def caller_git_dir_env():
            """_git_read_env with the caller's GIT_DIR and GIT_OBJECT_DIRECTORY put back (the GIT_ scrub undone for
            the variables under_foreign_git_env sets); HOME and XDG_CONFIG_HOME stay pinned, so this revert never
            reads the caller's own git configuration."""
            env = real_read_env()
            env.update((name, os.environ[name]) for name in ("GIT_DIR", "GIT_OBJECT_DIRECTORY") if name in os.environ)
            return env

        def without_system_pins(make_env):
            """make_env with GIT_CONFIG_NOSYSTEM and GIT_CONFIG_SYSTEM removed: the git it configures reads the system
            configuration."""
            def unpinned(**overrides):
                env = make_env(**overrides)
                env.pop("GIT_CONFIG_NOSYSTEM", None)
                env.pop("GIT_CONFIG_SYSTEM", None)
                return env
            return unpinned

        class UnpinnedFixtureEnv:
            """A _git_fixture_env stand-in whose git_fixture_env leaves the system configuration unpinned."""
            git_fixture_env = staticmethod(without_system_pins(_git_fixture_env.git_fixture_env))

        def reverted_reads():
            """The reads under the read environments the reverts swap in."""
            with _patched(_git_read_env=caller_config_env):
                under_malformed_config()
            with _patched(_git_read_env=caller_git_dir_env):
                under_foreign_git_env()

        def system_config_reads():
            """[(stage, whether git was launched, whether a launch would read the system configuration)] for the
            fixture build, the reads and the reverted reads, each run with a recording git first on PATH. A launch
            with GIT_CONFIG_NOSYSTEM other than 1 and GIT_CONFIG_SYSTEM unset would read it (the test the system
            config-injection lane applies); the recorder then pins it away before it runs the git it shadows, so no
            launch here, a patched one included, reads the system configuration."""
            real_git = shutil.which("git")
            if real_git is None:
                raise RuntimeError("self-test requires git")
            directory = Path(tempfile.mkdtemp(prefix="system-config-", dir=base))
            log = directory / "launches"
            with open(directory / "git", "w", encoding="utf-8") as handle:
                handle.write(
                    '#!/bin/sh\n'
                    'if [ "${{GIT_CONFIG_NOSYSTEM:-}}" != 1 ] && [ "${{GIT_CONFIG_SYSTEM+x}}" != x ]; then\n'
                    '  printf "system\\n" >> {0}\nelse\n  printf "pinned\\n" >> {0}\nfi\n'
                    'export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_SYSTEM={1}\nexec {2} "$@"\n'.format(
                        shlex.quote(str(log)), shlex.quote(os.devnull), shlex.quote(real_git)))
            os.chmod(directory / "git", 0o700)
            out = []
            with _environ(PATH=str(directory) + os.pathsep + os.environ.get("PATH", os.defpath)):
                for stage, run in (("fixture", lambda: _preflight_repo(directory)),
                                   ("reads", lambda: (p3("docs/present.md"), p3("docs/absent.md"))),
                                   ("reverts", reverted_reads)):
                    with open(log, "w", encoding="utf-8"):
                        pass
                    run()
                    with open(log, encoding="utf-8") as handle:
                        launches = handle.read().split()
                    out.append((stage, bool(launches), "system" in launches))
            return out

        # git's ownership refusal as it prints it in English, and a translation that keeps only the hint's command
        ownership_stderr = ("fatal: detected dubious ownership in repository at '{0}'\nTo add an exception for "
                            "this directory, call:\n\n\tgit config --global --add safe.directory {0}\n",
                            "fatal: <translated>\n\n\tgit config --global --add safe.directory {0}\n")

        def names_ownership(text):
            return all(words in text for words in ("dubious ownership", "owned by another user",
                                                   "run the check as the repository owner",
                                                   "point --repo at a checkout you own"))

        def ownership_named():
            """Under each refusal, from an in-process double of the git launch (nothing is launched): the exit
            code of main, and whether its CANNOT_EVALUATE line and the cat-file read's CannotEvaluate name the
            cause and the remedy."""
            out = []
            for template in ownership_stderr:
                def refused(repo, *args, template=template):
                    return subprocess.CompletedProcess(["git"], 128, b"", template.format(repo).encode("utf-8"))

                printed = io.StringIO()
                with _patched(_rev_parse=refused, _cat_file=refused), contextlib.redirect_stdout(printed):
                    code = main(argv)
                    try:
                        read = repr(exists_at_revision(repo, head, "docs/present.md"))
                    except CannotEvaluate as exc:
                        read = str(exc)
                out.append((code, names_ownership(printed.getvalue()), names_ownership(read)))
            return out

        check("preflight/p3-git-env-scrubbed", under_foreign_git_env(), ((0, []), (0, [("P3", "ADVISORY")])))
        check("preflight/p3-malformed-config-normal", under_malformed_config(), ((0, []), (0, [("P3", "ADVISORY")])))
        check("preflight/p3-read-env-pins", read_env_pins(),
              ["1", os.devnull, os.devnull, _git_read_home(), _git_read_home()])
        check("preflight/p3-git-failure-cannot-evaluate", git_failures(), ["CannotEvaluate"] * 4)
        # no git launch of the fixture build, the reads or the reverted reads would read the system configuration
        unexposed = [("fixture", True, False), ("reads", True, False), ("reverts", True, False)]
        check("preflight/p3-no-system-config-read", system_config_reads(), unexposed)
        with open(base / "brief.md", "w", encoding="utf-8") as handle:
            handle.write(P3_BRIEF.format(head[:12], "docs/absent.md"))
        with open(base / "table.toml", "w", encoding="utf-8") as handle:
            handle.write(TABLE_FIXTURE)
        argv = [str(base / "brief.md"), "--family", "alpha", "--table", str(base / "table.toml"), "--repo", str(repo)]
        check("main/preflight-repo-option", (_quiet(main, argv), _quiet(main, argv + ["--repo", str(repo)])),
              (EXIT_OK, EXIT_CANNOT_EVALUATE))
        # a repository git refuses for its ownership exits 2, and the message names the cause and the remedy
        check("preflight/p3-dubious-ownership-named", ownership_named(), [(EXIT_CANNOT_EVALUATE, True, True)] * 2)
        # P5: a pin reached through a moving ref refuses on a git command line and is printed from prose; a later
        # cure line cures it, and a dispatch ref is read in the repository the lint is pointed at
        _dispatch_ref(repo, "refs/dispatch/1/a1", head)
        other = _child_commit(repo, head)
        _dispatch_ref(repo, "refs/dispatch/1/b2", other)

        def p5(text):
            return _outcome(text.format(head, other, head.upper()), "alpha", True, repo)

        for check_id, text in (("preflight/p5-deny-1", P5_DENY[0]), ("preflight/p5-deny-2", P5_DENY[1]),
                               ("preflight/p5-deny-3", P5_DENY[2]), ("preflight/p5-deny-4", P5_DENY[3]),
                               ("preflight/p5-deny-5", P5_DENY[4])):
            check(check_id, p5(text), (1, [("P5", "HARD")]))
        check("preflight/p5-allow-1", p5(P5_ALLOW[0]), (0, []))
        # the P5 cure's ^{commit} is no git write: a pinned brief carrying its cure passes W1 under git-write = "no"
        check("w1/cure-pin-line-ok", _w1_outcome(W1_CURE.format(head), "alpha", "no", repo), (0, []))
        check("preflight/p5-allow-2", (p5(P5_ALLOW[1]), p5(P5_DISPATCH_MISSING)), ((0, []), (0, [("P5", "ADVISORY")])))
        check("preflight/p5-allow-3", p5(P5_ALLOW[2]), (0, []))
        check("preflight/p5-allow-4", p5(P5_ALLOW[3]), (0, []))
        check("preflight/p5-allow-5", (p5(P5_ALLOW[4]), p5(P5_ALLOW[5])), ((0, []), (0, [("P5", "ADVISORY")])))
        check("preflight/p5-dispatch-mismatch-hard", p5(P5_DISPATCH_MISMATCH), (1, [("P5", "HARD")]))
        refused = (1, [("P5", "HARD")])
        check("preflight/p5-prohibition-clause", ([p5(text) for text in P5_CLAUSE_DENY],
                                                  [p5(text) for text in P5_CLAUSE_ALLOW]),
              ([refused] * 3, [(0, [])] * 2))
        check("preflight/p5-fetch-tips", [p5(text) for text in P5_FETCH_TIPS], [refused] * 2)
        check("preflight/p5-fetch-head", [p5(text) for text in P5_FETCH_HEAD], [refused] * 2)
        check("preflight/p5-fetch-no-cure", p5(P5_FETCH_NO_CURE), refused)
        check("preflight/p5-fetch-dashdash", [p5(text) for text in P5_FETCH_DASHDASH], [refused, (0, [])])
        check("preflight/p5-path-restore", [p5(text) for text in P5_PATH_RESTORE], [refused, refused])
        check("preflight/p5-named-ref", [p5(text) for text in P5_NAMED_REF], [refused] * 2)
        check("preflight/p5-governing-pin", [p5(text) for text in P5_GOVERNING_PIN], [refused, (0, [])])
        check("preflight/p5-clone-revision", [p5(text) for text in P5_CLONE_REVISION], [(0, []), (0, []), refused])
        advised = (0, [("P5", "ADVISORY")])
        check("preflight/p5-prohibition-object", ([p5(text) for text in P5_OBJECT_DENY],
                                                  [p5(text) for text in P5_OBJECT_ALLOW]),
              ([refused] * 6, [(0, [])] * 3))
        check("preflight/p5-prohibition-emphasis", [p5(text) for text in P5_OBJECT_EMPHASIS], [(0, [])] * 2)
        check("preflight/p5-prohibition-guard", [p5(text) for text in P5_OBJECT_GUARD], [refused] * 2)
        check("preflight/p5-prohibition-separators", [p5(text) for text in P5_SEPARATORS], [refused] * 5)
        # the cure: its closed shapes cure, every other place, command and pin cures nothing
        check("preflight/p5-cure-line", [p5(P5_MOVING + text) for text in P5_CURE_LINES],
              [(0, [])] * len(P5_CURE_LINES))
        check("preflight/p5-cure-lead", [p5(P5_PIN + text) for text in P5_CURE_LEADS], [(0, [])] * len(P5_CURE_LEADS))
        check("preflight/p5-cure-words", ([p5(P5_MOVING + text) for text in P5_CURE_WORDS],
                                          [p5(P5_PIN + text) for text in P5_CURE_CHAIN_WORDS]),
              ([(0, [])] * len(P5_CURE_WORDS), [(0, [])] * len(P5_CURE_CHAIN_WORDS)))
        check("preflight/p5-cure-characters", [p5(P5_MOVING + text) for text in P5_NOT_CURE_CHARACTERS],
              [refused] * len(P5_NOT_CURE_CHARACTERS))
        check("preflight/p5-cure-raw", [p5(P5_MOVING + text) for text in P5_NOT_CURE_FORMAT],
              [refused] * len(P5_NOT_CURE_FORMAT))
        check("preflight/p5-cure-directory", [p5(P5_MOVING + text) for text in P5_NOT_CURE_DIRECTORIES],
              [refused] * len(P5_NOT_CURE_DIRECTORIES))
        check("preflight/p5-cure-chain", [p5(P5_MOVING + text) for text in P5_NOT_CURE_CHAINS],
              [refused] * len(P5_NOT_CURE_CHAINS))
        check("preflight/p5-cure-clone-options", [p5(P5_MOVING + text) for text in P5_NOT_CURE_CLONE_OPTIONS],
              [refused] * len(P5_NOT_CURE_CLONE_OPTIONS))
        check("preflight/p5-cure-clone-source", [p5(P5_MOVING + text) for text in P5_NOT_CURE_SOURCES],
              [refused] * len(P5_NOT_CURE_SOURCES))
        check("preflight/p5-cure-same-directory", [p5(P5_MOVING + text) for text in P5_NOT_CURE_ELSEWHERE],
              [refused] * len(P5_NOT_CURE_ELSEWHERE))
        check("preflight/p5-cure-comment", ([p5(P5_MOVING + text) for text in P5_NOT_CURE_COMMENT],
                                            p5(P5_MOVING + P5_CURE_AFTER_COMMENT)),
              ([refused] * len(P5_NOT_CURE_COMMENT), (0, [])))
        check("preflight/p5-cure-fence", [p5(P5_MOVING + text) for text in P5_NOT_CURE_FENCE],
              [refused] * len(P5_NOT_CURE_FENCE))
        # the pin peeled cures in every shape, a peeled commit id is fixed, and a peeled word that is not the pin
        # cures nothing; a placeholder glued to other characters in a -C word or a clone's directory is no cure
        check("preflight/p5-cure-peeled", ([p5(P5_MOVING + text) for text in P5_CURE_PEELED_LINES],
                                           [p5(P5_PIN + text) for text in P5_CURE_PEELED_CHAINS]),
              ([(0, [])] * len(P5_CURE_PEELED_LINES), [(0, [])] * len(P5_CURE_PEELED_CHAINS)))
        check("preflight/p5-peeled-fixed", p5(P5_PEELED_FIXED), (0, []))
        check("preflight/p5-cure-peeled-pin", [p5(text) for text in P5_NOT_CURE_PEELED],
              [refused] * len(P5_NOT_CURE_PEELED))
        check("preflight/p5-cure-placeholder-segment", [p5(P5_MOVING + text) for text in P5_NOT_CURE_PLACEHOLDERS],
              [refused] * len(P5_NOT_CURE_PLACEHOLDERS))
        # pin lines that disagree cannot be evaluated, and the message names both lines
        check("preflight/p5-pin-conflict", [p5(text) for text in P5_PIN_CONFLICTS],
              ["CannotEvaluate"] * len(P5_PIN_CONFLICTS))
        check("preflight/p5-reviewed-head-conflict", ([p5(text) for text in P5_REVIEWED_CONFLICTS],
                                                      [p5(text) for text in P5_REVIEWED_AGREE]),
              (["CannotEvaluate"] * len(P5_REVIEWED_CONFLICTS), [(0, [])] * len(P5_REVIEWED_AGREE)))
        check("preflight/p5-near-pin-conflict", ([p5(text) for text in P5_NEAR_PINS],
                                                 [p5(text) for text in P5_NEAR_AGREE]),
              (["CannotEvaluate"] * len(P5_NEAR_PINS), [(0, [])] * len(P5_NEAR_AGREE)))

        def conflict_named():
            """Whether each pin-conflict message names both lines: the first BRIEF-PIN line and the other one."""
            named = []
            for text, lines in ((P5_PIN_CONFLICTS[3], "lines 1 and 4:"), (P5_REVIEWED_CONFLICTS[0], "lines 1 and 2:"),
                                (P5_NEAR_PINS[0], "lines 1 and 2:")):
                try:
                    evaluate(text.format(head, other, head.upper()).encode("utf-8"), "alpha",
                             parse_table(TABLE_FIXTURE.encode("utf-8")), True, repo)
                    named.append(False)
                except CannotEvaluate as exc:
                    named.append(str(exc).startswith(lines))
            return named

        check("preflight/p5-pin-conflict-named", conflict_named(), [True] * 3)
        check("preflight/p5-cure-not-line", [p5(P5_MOVING + text) for text in P5_NOT_CURE_LINES],
              [refused] * len(P5_NOT_CURE_LINES))
        check("preflight/p5-cure-not-lead", [p5(P5_MOVING + text) for text in P5_NOT_CURE_LEADS],
              [refused] * len(P5_NOT_CURE_LEADS))
        check("preflight/p5-cure-not-command", [p5(P5_MOVING + text) for text in P5_NOT_CURE_COMMANDS],
              [refused] * len(P5_NOT_CURE_COMMANDS))
        check("preflight/p5-cure-physical-line", p5(P5_CURE_JOINED), refused)
        check("preflight/p5-cure-order", p5(P5_CURE_BEFORE), refused)
        check("preflight/p5-cure-pin", [p5(text) for text in (P5_CURE_BRIEF_PIN, P5_CURE_PIN_DIGITS, P5_CURE_CONFIRM)
                                        + P5_CURE_EXACT + (P5_CURE_OTHER,)], [refused] * 6)
        check("preflight/p5-tree-reaches", ([p5(text) for text in P5_TREE_DENY], [p5(text) for text in P5_TREE_ALLOW]),
              ([refused] * 4, [(0, [])] * 4))
        check("preflight/p5-reset-any-mode", [p5(text) for text in P5_RESET_DENY], [refused] * 2)
        check("preflight/p5-line-join", [p5(text) for text in P5_LINE_JOIN], [refused] * 3)
        check("preflight/p5-no-git-advisory", [p5(text) for text in P5_NO_GIT], [advised] * 3 + [(0, [])])
        check("preflight/p5-quoted-option", p5(P5_QUOTED_OPTION), refused)
        check("preflight/p5-confirm-pin-reach", p5(P5_CONFIRM_REACH), refused)

        def p5_messages(text):
            """The P5 finding messages for a brief, read in the fixture repository."""
            table = parse_table(TABLE_FIXTURE.encode("utf-8"))
            return [message for rule, _, _, message, _ in evaluate(text.format(head).encode("utf-8"), "alpha",
                                                                   table, True, repo)[1] if rule == "P5"]

        def brace_named():
            return ["through the ref @{u}, which" in message for message in p5_messages(P5_BRACE_REF)]

        check("preflight/p5-brace-ref", (p5(P5_BRACE_REF), brace_named()), (refused, [True]))
        check("preflight/p5-submodule-remote", p5(P5_SUBMODULE), advised)
        # the quoted-example choice: a reach quoted as an example refuses, as every git command line does
        check("preflight/p5-quoted-example", p5(P5_QUOTED_EXAMPLE), refused)
        # the refusal gives a line to copy: each finding with the pin (or, with no 40-hex BRIEF-PIN, how to add one
        # first), and the REFUSE line states the cure shape
        printed = io.StringIO()
        with open(base / "p5.md", "w", encoding="utf-8") as handle:
            handle.write(P5_DENY[0].format(head))
        with contextlib.redirect_stdout(printed):
            main([str(base / "p5.md"), "--family", "alpha", "--table", str(base / "table.toml"), "--repo", str(repo)])

        def cure_given():
            return ([("add this line after the reach, on its own: git -C <dir> checkout --detach " + head + PEEL_SUFFIX)
                     in message for message in p5_messages(P5_DENY[0])],
                    ["no BRIEF-PIN line holds a full 40-hex commit id" in message
                     for message in p5_messages(P5_DENY[2])])

        check("preflight/p5-cure-named", (cure_given(), CURE_SHAPE in printed.getvalue()),
              (([True], [True] * 2), True))
        # red on revert: each preflight rule, and each guard of its clean shape, patched out flips its fixture
        check("revert/p1-red", *flip([lambda: _outcome(P1_RELATIVE, "alpha")], [(0, [])], rule_p1=nothing))
        check("revert/p1-file-name-red", *flip([lambda: _outcome(P1_NOT_A_PATH, "alpha")],
                                               [(0, [("P1", "ADVISORY")])], FILE_SUFFIX_RE=re.compile(r"")))
        check("revert/p2-red", *flip([code(P2_OUTSIDE)], [0], rule_p2=nothing))
        # a plain prefix test, with no component boundary and no `..` folded, reads both as under the workdir
        check("revert/p2-under-workdir-red", *flip(
            [lambda: p2("/w/repository/a.md")[0], lambda: p2("/w/repo/../x/a.md")[0]], [0, 0],
            under_workdir=lambda path, workdirs: any(path.startswith(workdir) for workdir in workdirs)))
        real_p2 = rule_p2
        check("revert/p2-family-gate-red", *flip([lambda: _outcome(P2_OUTSIDE, "beta")[0]], [1],
                                                 rule_p2=lambda names, row, repo: real_p2(
                                                     names, dict(row, **{"reads-outside-workdir": "no"}), repo)))

        def path_after_word(line, start):
            """The previous parser: the first absolute path after the word workdir anywhere on the line."""
            word = WORKDIR_WORD_RE.search(line)
            found = word and ABS_PATH_RE.search(line, word.end())
            return _path_token(found.group(0)) if found else None

        def union_p2(names, row, repo):
            """The previous rule: every declared path is a workdir, with no ambiguity refused."""
            if row["reads-outside-workdir"] != "no" or not names.workdirs:
                return []
            return [("P2", "HARD", line, "", path) for line, path in names.absolute
                    if not under_workdir(path, names.workdirs)]

        # each guard on its own: the previous parser declares a prose path, so a second workdir appears
        check("revert/p2-declaration-red", *flip(
            [lambda text=text: _outcome(text) for text in (P2_SUCH_AS, P2_OR_PATH, P2_ALSO_MID)],
            ["CannotEvaluate"] * 3, _declaration_rest=path_after_word))
        # is before the line end is no link without its guard, so the lead is read as an unclear label
        check("revert/p2-is-line-end-red", *flip(
            [lambda form=form: _outcome(form.format("/etc/x.md")) for form in P2_IS_END[:3]],
            ["CannotEvaluate"] * 3, DECLARATION_LINK_RE=re.compile(r":|is(?=\s)", re.I)))
        # with no label guard a label line that is not a declaration is ignored, so P2 stays off or reads the rest
        check("revert/p2-workdir-label-red", *flip(
            [lambda text=text: _outcome(text) for text in P2_LABEL + (P2_ALSO,)],
            [(0, [])] * 5 + [(1, [("P2", "HARD")])], WORKDIR_LABEL_RE=never))
        # and the previous rule reads every declaration as a workdir and ignores an unclear one
        check("revert/p2-ambiguity-red", *flip(
            [lambda text=text: _outcome(text)[0] for text in (P2_TWO, P2_SPACE_UNQUOTED, P2_BARE_END)],
            [0] * 3, rule_p2=union_p2))

        def token_paths(line):
            """The previous extraction: each ABS_PATH_RE match alone, cut short at `//`, `~` or a space."""
            quoted = [match for match in QUOTED_ABS_PATH_RE.finditer(line) if any(
                character.isspace() for character in match.group(1) or match.group(2))]
            found = [(match.start(), _path_token(match.group(0)), True) for match in ABS_PATH_RE.finditer(line)
                     if not any(span.start() <= match.start() < span.end() for span in quoted)]
            return sorted(found + [(match.start(), match.group(1) or match.group(2), True) for match in quoted])

        check("revert/p2-path-word-red", *flip([lambda path=path: p2(path)[0] for path in P2_ESCAPES], [0] * 3,
                                               path_words=token_paths))
        check("revert/p2-unplaced-red", *flip([lambda path=path: p2(path)[0] for path in P2_UNPLACED[:3]], [0] * 3,
                                              unplaced=lambda word: False))
        check("revert/p2-word-cap-red", *flip([lambda: p2(P2_UNPLACED[3])[0]], [0], MAX_WORD_PATHS=10 ** 6))
        check("revert/p2-negation-red", *flip([code(text) for text in P2_NEGATED], [1] * 5, PROHIBITION_RE=never))

        def pattern_paths(line):
            """The previous extraction: an absolute path found by pattern (ABS_PATH_RE) in each word, and a word
            that overlaps a quoted path with a space read as that quoted path alone."""
            quoted = [match for match in QUOTED_ABS_PATH_RE.finditer(line) if any(
                character.isspace() for character in match.group(1) or match.group(2))]
            found = [(match.start(), match.group(1) or match.group(2), True) for match in quoted]
            for word in WORD_RE.finditer(line):
                if any(start < word.end() and word.start() < end for start, end in (m.span() for m in quoted)):
                    continue
                found.extend((word.start() + match.start(), _word_end(word.group(0)[match.start():]), True)
                             for match in ABS_PATH_RE.finditer(word.group(0)))
            return sorted(found)

        glued = P2_GLUED_QUOTE + P2_GLUED_AFTER + (P2_FILE_URL,)
        check("revert/p2-glued-red", *flip([lambda path=path: p2(path)[0] for path in glued], [0] * len(glued),
                                           path_words=pattern_paths))
        check("revert/p2-glue-red", *flip([lambda path=path: p2(path)[0] for path in P2_GLUED_AFTER],
                                          [0] * len(P2_GLUED_AFTER), PATH_GLUE=frozenset("._@%-:")))
        check("revert/p2-quoted-word-red", *flip([lambda: _outcome(P2_QUOTED.format("\"/w/my repo/x.md\""))[0]], [1],
                                                 line_words=lambda line: [(match.start(), match.group(0))
                                                                          for match in WORD_RE.finditer(line)]))
        check("revert/p2-web-url-red", *flip([lambda: p2(P2_WEB_URL)[0]], [1], WEB_URL_RE=never))
        check("revert/p2-file-url-red", *flip([lambda: p2(P2_FILE_URL)[0]], [0],
                                              WEB_URL_RE=re.compile(r"(?:https?|file)://", re.I)))
        check("revert/p2-dotdot-stop-red", *flip([lambda path=path: p2(path)[0] for path in ("/w/repo/...",
                                                                                            "/w/repo/..).")],
                                                 [0, 0], path_ends=lambda text: [text.rstrip(TRAILING_PUNCTUATION)]))
        check("revert/p2-wide-workdir-red", *flip([lambda text=text: _outcome(text)[0] for text in P2_WIDE], [0] * 3,
                                                  bad_workdir=lambda path: False))
        check("revert/p3-bad-pin-red", *flip([lambda value=value: _outcome(P3_PIN_ONLY.format(value), "alpha", True,
                                                                           repo) for value in P3_BAD_PINS],
                                             [(0, [])] * len(P3_BAD_PINS), PIN_LABEL_RE=never))
        check("revert/p3-pin-64-hex-red", *flip([lambda: len(PreflightText(P3_PIN_ONLY.format("a" * 64)).pins)],
                                                [0], PIN_RE=re.compile(
                                                    r"(?:REVIEWED\s+HEAD|BRIEF-PIN)[*_]*+\s*+[:=]?+[*_]*+\s*+[`*_(]*+"
                                                    r"([0-9a-fA-F]{7,40})(?![\w-])")))
        # no markup between the label and its colon or value: a bold label reads as a pin line with no pin
        check("revert/p3-bold-pin-red", *flip([lambda form=form: len(PreflightText(form.format("a" * 12)).pins)
                                               for form in P3_BOLD_PINS[:2]], [0] * 2, PIN_RE=re.compile(
                                                   r"(?:REVIEWED\s+HEAD|BRIEF-PIN)\s*+[:=]?+\s*+[`*_(]*+"
                                                   r"([0-9a-fA-F]{64}|[0-9a-fA-F]{7,40})(?![\w-])")))
        check("revert/p3-red", *flip([lambda: p3("docs/absent.md")], [(0, [])], rule_p3=nothing))
        check("revert/p3-cat-file-red", *flip([lambda: p3("docs/untracked.md")], [(0, [])],
                                              exists_at_revision=lambda repo, commit, path: os.path.lexists(
                                                  os.path.join(str(repo), path))))
        check("revert/p3-dotdot-red", *flip([lambda: p3("docs/../docs/present.md")], [(0, [("P3", "ADVISORY")])],
                                            repository_path=lambda path: path))
        check("revert/p3-unresolved-red", *flip([lambda: p3("docs/present.md", "0123456789ab")],
                                                [(0, [("P3", "ADVISORY")])], resolve_revision=lambda repo, rev: rev))
        check("revert/p3-git-env-red", *flip([lambda: under_foreign_git_env()[0]], ["CannotEvaluate"],
                                             _git_read_env=caller_git_dir_env))
        # with the caller's HOME kept, the malformed global config there fails every read
        check("revert/p3-hermetic-config-red", *flip([lambda: under_malformed_config()[0]], ["CannotEvaluate"],
                                                     _git_read_env=caller_config_env))
        # each pin removed from the read environment fails the pin check
        pinned = ["1", os.devnull, os.devnull, _git_read_home(), _git_read_home()]
        check("revert/p3-pin-nosystem-red", *flip([read_env_pins], [[None] + pinned[1:]],
                                                  _git_read_env=without_pin("GIT_CONFIG_NOSYSTEM")))
        check("revert/p3-pin-system-red", *flip([read_env_pins], [pinned[:1] + [None] + pinned[2:]],
                                                _git_read_env=without_pin("GIT_CONFIG_SYSTEM")))
        check("revert/p3-pin-global-red", *flip([read_env_pins], [pinned[:2] + [None] + pinned[3:]],
                                                _git_read_env=without_pin("GIT_CONFIG_GLOBAL")))
        check("revert/p3-pin-home-red", *flip([read_env_pins], [pinned[:3] + [str(hostile)] + pinned[4:]],
                                              _git_read_env=without_pin("HOME")))
        check("revert/p3-pin-xdg-red", *flip([read_env_pins], [pinned[:4] + [str(hostile)]],
                                             _git_read_env=without_pin("XDG_CONFIG_HOME")))
        # with the system pins removed from the read or the fixture environment, a launch would read the system config
        check("revert/p3-read-system-config-red", *flip(
            [system_config_reads], [[unexposed[0], ("reads", True, True), unexposed[2]]],
            _git_read_env=without_system_pins(real_read_env)))
        check("revert/p3-fixture-system-config-red", *flip(
            [system_config_reads], [[("fixture", True, True)] + unexposed[1:]], _git_fixture_env=UnpinnedFixtureEnv))
        # without the ownership reading, the refusal reads as an unresolved pin and the cat-file read as missing
        check("revert/p3-dubious-ownership-red", *flip([ownership_named], [[(EXIT_CANNOT_EVALUATE, False, False)] * 2],
                                                       _ownership_refused=lambda probe: False))
        real_resolve, real_exists = resolve_revision, exists_at_revision

        def resolve_or_pass(repo, rev):
            try:
                return real_resolve(repo, rev)
            except CannotEvaluate:
                return rev

        def exists_or_pass(repo, commit, path):
            try:
                return real_exists(repo, commit, path)
            except CannotEvaluate:
                return True

        check("revert/p3-git-failure-red", *flip([git_failures], [[head, True, head, True]],
                                                 resolve_revision=resolve_or_pass, exists_at_revision=exists_or_pass))
        check("revert/p4-red", *flip([lambda: _outcome(P4_WHOLE_FILE, "alpha")], [(0, [])], rule_p4=nothing))
        check("revert/p4-named-red", *flip([lambda: _outcome(P4_NAMED, "alpha")], [(0, [("P4", "ADVISORY")])],
                                           HANDBACK_NAMED_RE=never))
        check("revert/p5-red", *flip([lambda: p5(P5_DENY[0])], [(0, [])], rule_p5=nothing))
        check("revert/p5-cure-red", *flip([lambda: p5(P5_ALLOW[0])], [refused], cure_matches=lambda word, pins: False))
        # a commit id that is not the pin does not cure: with any pin argument curing, the other commit's line passes
        check("revert/p5-cure-pin-red", *flip([lambda: p5(P5_CURE_OTHER)], [(0, [])],
                                              cure_matches=lambda word, pins: True))
        check("revert/p5-prohibition-red", *flip([lambda: p5(P5_ALLOW[4])], [refused], REACH_PROHIBITION_RE=never))
        check("revert/p5-fixed-ref-red", *flip([lambda: p5(P5_ALLOW[2])], [refused], hex_ref=lambda word: False))
        check("revert/p5-pin-clause-red", *flip([lambda: p5(P5_DENY[2])], [(0, [])], CONFIRM_RE=never))
        check("revert/p5-prose-advisory-red", *flip([lambda: p5(P5_ALLOW[5])], [refused],
                                                    REACH_SEVERITY=dict(git="HARD", prose="HARD")))
        check("revert/p5-dispatch-ref-red", *flip([lambda: p5(P5_ALLOW[1])], [refused], DISPATCH_PREFIX="\0"))
        check("revert/p5-dispatch-mismatch-red", *flip([lambda: p5(P5_DISPATCH_MISMATCH)], [(0, [("P5", "ADVISORY")])],
                                                       dispatch_commit=lambda repo, ref: None))
        check("revert/p5-fetch-red", *flip([lambda: p5(P5_DENY[3])], [(0, [])], REACH_REFS=REACH_REFS - {"fetch"}))
        # a looser reading of each: a prohibition silences the rest of its line, a fetch with no refspec is no
        # reach, FETCH_HEAD inherits nothing, `--` ends a fetch's operands, a path restore is no reach, a clone's
        # --branch value is fixed when it is hex, a confirm clause's commit is a pin beside the pin line's, and
        # --revision is a flag
        check("revert/p5-prohibition-scope-red", *flip(
            [lambda text=text: p5(text) for text in P5_CLAUSE_DENY], [(0, [])] * 3,
            prohibition_objects=lambda line, spans: [
                (found.end(), len(line)) for found in PROHIBITION_RE.finditer(line)][:1]))

        def clause_scopes(line, spans):
            """A looser reading: a prohibition governs from its end to the first clause stop after it."""
            stops = [position for position, character in enumerate(line) if character in ";,:.!?"
                     and line[position + 1:].lstrip("*_\"')]}")[:1] in ("", " ", "\t")
                     and all(not start <= position < end for start, end in spans)]
            return sorted((found.end(), next((stop for stop in stops if stop >= found.end()), len(line)))
                          for found in PROHIBITION_RE.finditer(line))

        check("revert/p5-prohibition-object-red", *flip(
            [lambda text=text: p5(text) for text in P5_OBJECT_DENY], [(0, [])] * 6, prohibition_objects=clause_scopes))
        check("revert/p5-prohibition-separators-red", *flip(
            [lambda text=text: p5(text) for text in P5_SEPARATORS], [(0, [])] * 5, prohibition_objects=clause_scopes))
        # with a prohibition word read inside a code span and after `=`, the quoted words and the value govern
        check("revert/p5-prohibition-guard-red", *flip(
            [lambda text=text: p5(text) for text in P5_OBJECT_GUARD], [(0, [])] * 2,
            prohibitions=lambda line, spans: list(re.finditer(REACH_PROHIBITION_RE.pattern.replace("=", "", 1),
                                                              line, re.I))))
        # a prohibition pattern with no emphasis before the verb reads Never *run* as Never alone
        check("revert/p5-prohibition-emphasis-red", *flip(
            [lambda text=text: p5(text) for text in P5_OBJECT_EMPHASIS], [refused] * 2,
            REACH_PROHIBITION_RE=re.compile(r"(?<![\w/.=-])" + P5_PROHIBITION_WORDS + r"[*_]*+\s++"
                                            r"(?:(?:run|use|execute|follow)[*_]*+\s++)?+", re.I)))
        # each element of the cure shape patched out or loosened flips its rows: any git command cures, no `$` or
        # then, no list marker, no code span, no lead, no &&, a cure anywhere on its line, a joined line, a cure
        # before the reach, any pin line's or BRIEF-PIN's value, a prefix or another case, and no line to copy
        real_cure_line, real_pin_reaches, real_cure_lines = cure_line, pin_reaches, cure_lines

        def cure_anywhere(line, fenced=False):
            """A looser reading: the words before the cure command's git and a stop or emphasis after it are
            dropped, so a cure inside a sentence counts."""
            at = line.find("git ")
            at -= 1 if at > 0 and line[at - 1] == "`" else 0
            found = real_cure_line(line[at:].rstrip(".*"), fenced) if at >= 0 else None
            return found and (found[0] + at, found[1])

        def cure_among_words(line, fenced=False):
            """A looser reading still: the cure command's words anywhere among the line's words, each with backticks,
            emphasis and closing punctuation dropped, so any words before or after it, and any lead, count."""
            words = [(found.start(), found.group(0)) for found in WORD_RE.finditer(line)]
            for index, (start, word) in enumerate(words):
                if word.strip("`*_.,;:") != "git":
                    continue
                for size in (6, 5, 4):
                    command = [text.strip("`*_.,;:") for _, text in words[index:index + size]]
                    if len(command) == size and cure_command(command):
                        return start + word.find("git"), command[-1]
            return None

        check("revert/p5-cure-command-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_COMMANDS],
            [(0, [])] * len(P5_NOT_CURE_COMMANDS), cure_command=lambda words: words[:1] == ["git"]))
        check("revert/p5-cure-prefix-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_CURE_LINES[6:10]], [refused] * 4,
            CURE_PREFIXES=frozenset()))
        check("revert/p5-cure-list-marker-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_CURE_LINES[3:6]]
            + [lambda text=text: p5(P5_PIN + text) for text in P5_CURE_LEADS[3:]],
            [refused] * 4, _list_marker=lambda word: False))
        check("revert/p5-cure-span-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in (P5_CURE_LINES[1], P5_CURE_LINES[4], P5_CURE_LINES[8])]
            + [lambda text=text: p5(P5_PIN + text) for text in P5_CURE_LEADS],
            [refused] * 7, _unspanned=lambda words, bare: words if bare and "`" not in "".join(words) else None))
        check("revert/p5-cure-leads-red", *flip(
            [lambda text=text: p5(P5_PIN + text) for text in P5_CURE_LEADS], [refused] * 4, CURE_LEADS=()))
        check("revert/p5-cure-chain-red", *flip(
            [lambda text=text: p5(P5_PIN + text) for text in P5_CURE_LEADS], [refused] * 4, CURE_CHAIN="\0"))
        check("revert/p5-cure-whole-line-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_LINES[:6]], [(0, [])] * 6,
            cure_line=cure_anywhere))
        # the rest of the misplaced cures (a word after the command, a space inside its span, a sentence), the
        # misplaced leads and a confirm-clause pin each cure under a looser reading
        check("revert/p5-cure-not-line-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_LINES[6:]],
            [(0, [])] * len(P5_NOT_CURE_LINES[6:]), cure_line=cure_among_words))
        check("revert/p5-cure-not-lead-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_LEADS],
            [(0, [])] * len(P5_NOT_CURE_LEADS), cure_line=cure_among_words))
        check("revert/p5-cure-confirm-red", *flip(
            [lambda: p5(P5_CURE_CONFIRM)], [(0, [])], cure_pins=lambda names: [
                pin for pin in real_pin_reaches(names.text, names.raw)[0] if len(pin) == CURE_PIN_DIGITS]))
        check("revert/p5-cure-physical-line-red", *flip(
            [lambda: p5(P5_CURE_JOINED)], [(0, [])], cure_lines=lambda text, raw: dict(
                (number, (line, cure_line(line))) for number, line in p5_lines(text) if cure_line(line))))
        check("revert/p5-cure-order-red", *flip(
            [lambda: p5(P5_CURE_BEFORE)], [(0, [])],
            pin_reaches=lambda text, raw: (lambda found: (found[0], found[1][::-1]))(real_pin_reaches(text, raw))))
        check("revert/p5-cure-brief-pin-red", *flip(
            [lambda: p5(P5_CURE_BRIEF_PIN)], [(0, [])],
            cure_pins=lambda names: [pin for _, pin in names.pins if len(pin) == CURE_PIN_DIGITS]))
        check("revert/p5-cure-pin-digits-red", *flip(
            [lambda: p5(P5_CURE_PIN_DIGITS)], [(0, [])], cure_pins=lambda names: [pin for _, pin in names.brief_pins]))
        check("revert/p5-cure-exact-red", *flip(
            [lambda text=text: p5(text) for text in P5_CURE_EXACT], [(0, [])] * 2, cure_matches=pin_matches))
        check("revert/p5-cure-advice-red", *flip([cure_given], [([False], [False] * 2)], cure_advice=lambda pins: ""))
        # a looser reading of each element: the text with format characters removed, any character, any -C word or
        # source with no backtick, the command after the last && or alone, any clone option, any directory, no HTML
        # comment, a comment that never closes, and a fence line read as any line
        check("revert/p5-cure-characters-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_CHARACTERS],
            [(0, [])] * len(P5_NOT_CURE_CHARACTERS), cure_characters=lambda line: True))
        check("revert/p5-cure-raw-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_FORMAT],
            [(0, [])] * len(P5_NOT_CURE_FORMAT), cure_lines=lambda text, raw: real_cure_lines(text, text)))
        check("revert/p5-cure-directory-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_DIRECTORIES],
            [(0, [])] * len(P5_NOT_CURE_DIRECTORIES), CURE_PATH_RE=re.compile(r"[^`]++")))
        # a looser closed path takes a <name> placeholder anywhere in the word, glued to other characters too
        check("revert/p5-cure-placeholder-segment-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_PLACEHOLDERS],
            [(0, [])] * len(P5_NOT_CURE_PLACEHOLDERS),
            CURE_PATH_RE=re.compile(r"(?!-)(?:[A-Za-z0-9_./-]|<[A-Za-z0-9_-]++>)++")))

        def after_last_chain(words):
            """A looser reading of a lead's code span: the cure command alone, or after its last &&."""
            command = words[len(words) - words[::-1].index(CURE_CHAIN):] if CURE_CHAIN in words else words
            return command if cure_command(command) else None

        check("revert/p5-cure-clone-chain-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_CHAINS],
            [(0, [])] * len(P5_NOT_CURE_CHAINS), clone_chain=after_last_chain))
        check("revert/p5-cure-clone-options-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_CLONE_OPTIONS],
            [(0, [])] * len(P5_NOT_CURE_CLONE_OPTIONS),
            CURE_CLONE_OPTIONS=CURE_CLONE_OPTIONS | {"--depth=1", "--single-branch", "--branch=main"}))
        check("revert/p5-cure-clone-source-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_SOURCES],
            [(0, [])] * len(P5_NOT_CURE_SOURCES), CURE_SOURCE_RE=re.compile(r"[^`]++")))
        check("revert/p5-cure-same-directory-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_ELSEWHERE],
            [(0, [])] * len(P5_NOT_CURE_ELSEWHERE), same_directory=lambda command, directory: True))
        check("revert/p5-cure-comment-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_COMMENT],
            [(0, [])] * len(P5_NOT_CURE_COMMENT), HTML_COMMENT_OPEN="\0"))
        check("revert/p5-cure-comment-close-red", *flip(
            [lambda: p5(P5_MOVING + P5_CURE_AFTER_COMMENT)], [refused], HTML_COMMENT_CLOSE="\0"))
        check("revert/p5-cure-fence-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_NOT_CURE_FENCE],
            [(0, [])] * len(P5_NOT_CURE_FENCE), cure_line=lambda line, fenced=False: real_cure_line(line)))
        # a cure that takes only the bare pin refuses every peeled shape, one that takes any peeled word cures a
        # prefix, another case and another commit, and with no peeled ref fixed the peeled reach moves
        check("revert/p5-cure-peeled-red", *flip(
            [lambda text=text: p5(P5_MOVING + text) for text in P5_CURE_PEELED_LINES]
            + [lambda text=text: p5(P5_PIN + text) for text in P5_CURE_PEELED_CHAINS],
            [refused] * (len(P5_CURE_PEELED_LINES) + len(P5_CURE_PEELED_CHAINS)),
            cure_matches=lambda word, pins: word in pins))
        check("revert/p5-cure-peeled-pin-red", *flip(
            [lambda text=text: p5(text) for text in P5_NOT_CURE_PEELED], [(0, [])] * len(P5_NOT_CURE_PEELED),
            cure_matches=lambda word, pins: word.endswith(PEEL_SUFFIX) or word in pins))
        check("revert/p5-peeled-fixed-red", *flip([lambda: p5(P5_PEELED_FIXED)], [refused],
                                                  peeled_ref=lambda ref: False))
        # with the agreement checks loosened (every BRIEF-PIN value a cure pin, any REVIEWED HEAD agreeing), pin lines
        # that disagree pass; a REVIEWED HEAD must equal the BRIEF-PIN value, and the message names neither line
        check("revert/p5-pin-conflict-red", *flip(
            [lambda text=text: p5(text) for text in P5_PIN_CONFLICTS], [(0, [])] * len(P5_PIN_CONFLICTS),
            brief_pin_conflict=lambda names: None))
        check("revert/p5-reviewed-head-conflict-red", *flip(
            [lambda text=text: p5(text) for text in P5_REVIEWED_CONFLICTS], [(0, [])] * len(P5_REVIEWED_CONFLICTS),
            pins_agree=lambda value, pin: True))
        check("revert/p5-reviewed-head-prefix-red", *flip(
            [lambda: p5(P5_REVIEWED_AGREE[0])], ["CannotEvaluate"], pins_agree=lambda value, pin: value == pin))
        check("revert/p5-pin-conflict-named-red", *flip([conflict_named], [[False] * 3],
                                                        pin_conflict_message=lambda conflict: ""))
        # with no look-alike reading every look-alike passes; a label read in its case alone, a text not folded to
        # NFKC, no dash read as -, and no backtick or table pipe skipped each pass their row; and a look-alike that
        # must equal the pin refuses a prefix of it
        check("revert/p5-near-pin-red", *flip(
            [lambda text=text: p5(text) for text in P5_NEAR_PINS], [(0, [])] * len(P5_NEAR_PINS),
            near_pin_conflict=lambda names: None))
        check("revert/p5-near-pin-case-red", *flip(
            [lambda text=text: p5(text) for text in (P5_NEAR_PINS[0], P5_NEAR_PINS[5])], [(0, [])] * 2,
            NEAR_PIN_RE=re.compile(NEAR_PIN_RE.pattern)))
        check("revert/p5-near-pin-nfkc-red", *flip([lambda: p5(P5_NEAR_PINS[2])], [(0, [])], NEAR_PIN_FORM="NFC"))
        check("revert/p5-near-pin-dash-red", *flip([lambda: p5(P5_NEAR_PINS[1])], [(0, [])],
                                                   NEAR_PIN_DASHES=frozenset()))
        check("revert/p5-near-pin-backtick-red", *flip(
            [lambda: p5(P5_NEAR_PINS[3])], [(0, [])],
            NEAR_PIN_RE=re.compile(NEAR_PIN_RE.pattern.replace("[`|*_", "[|*_"), re.I)))
        check("revert/p5-near-pin-pipe-red", *flip(
            [lambda: p5(P5_NEAR_PINS[4])], [(0, [])],
            NEAR_PIN_RE=re.compile(NEAR_PIN_RE.pattern.replace("[`|*_", "[`*_"), re.I)))
        check("revert/p5-near-pin-agree-red", *flip([lambda: p5(P5_NEAR_AGREE[1])], ["CannotEvaluate"],
                                                    pins_agree=lambda value, pin: value == pin))
        real_reach_refs = reach_refs
        check("revert/p5-tree-reaches-red", *flip(
            [lambda text=text: p5(text) for text in P5_TREE_DENY], [(0, [])] * 4,
            REACH_REFS=REACH_REFS - {"merge", "rebase", "restore", "archive"}))
        check("revert/p5-reset-mode-red", *flip(
            [lambda text=text: p5(text) for text in P5_RESET_DENY], [(0, [])] * 2,
            reach_refs=lambda subcommand, words: [] if subcommand == "reset" and not {
                "--hard", "--keep", "--merge"} & set(words) else real_reach_refs(subcommand, words)))
        check("revert/p5-path-restore-reach-red", *flip(
            [lambda: p5(P5_PATH_RESTORE[1])], [(0, [])],
            reach_refs=lambda subcommand, words: [] if subcommand in ("checkout", "reset") and "--" in words
            else real_reach_refs(subcommand, words)))
        check("revert/p5-line-join-red", *flip(
            [lambda text=text: p5(text) for text in P5_LINE_JOIN], [(0, []), (0, [("P5", "ADVISORY")])] + [
                (0, [("P5", "ADVISORY")])],
            p5_lines=lambda text: [(number, line.rstrip("\r")) for number, line in enumerate(text.split("\n"), 1)]))
        check("revert/p5-no-git-advisory-red", *flip(
            [lambda text=text: p5(text) for text in P5_NO_GIT[:3]], [(0, [])] * 3, GH_CHECKOUT_RE=never,
            web_refs=nothing))
        check("revert/p5-quoted-option-red", *flip(
            [lambda: p5(P5_QUOTED_OPTION)], [(0, [])], GIT_OPTION_RE=re.compile(
                r"\s+(?:-[Cc]\s+\S+|--(?:git-dir|work-tree|namespace|config-env|attr-source)\s+\S+"
                r"|--?[A-Za-z][\w-]*(?:=\S+)?)")))
        real_confirm_pins = confirm_pins

        def confirm_but_reaches(line):
            """A looser reading: a confirm-clause commit that is a reach's ref on its line is no pin."""
            refs = set()
            for start, end in option_commands(line):
                if _subcommand(line, end) in REACH_REFS:
                    words = [word for word in (_reach_word(word) for word in line[end:argument_stop(
                        line, end, len(line))].split()) if word]
                    refs.update(ref for ref, _ in reach_refs(_subcommand(line, end), words))
            return [pin for pin in real_confirm_pins(line) if pin not in refs]

        check("revert/p5-confirm-pin-reach-red", *flip([lambda: p5(P5_CONFIRM_REACH)], [(0, [])],
                                                       confirm_pins=confirm_but_reaches))
        check("revert/p5-brace-ref-red", *flip([brace_named], [[False]],
                                               _reach_word=lambda word: _word_end(word.lstrip("\"'*_([{<"))))
        check("revert/p5-submodule-remote-red", *flip([lambda: p5(P5_SUBMODULE)], [(0, [])],
                                                      submodule_remote=lambda subcommand, words: False))
        check("revert/p5-fetch-tips-red", *flip(
            [lambda text=text: p5(text) for text in P5_FETCH_TIPS], [(0, [])] * 2,
            reach_refs=lambda subcommand, words: [ref for ref in real_reach_refs(subcommand, words)
                                                  if subcommand != "fetch" or ref[0]]))
        check("revert/p5-fetch-head-red", *flip([lambda text=text: p5(text) for text in P5_FETCH_HEAD],
                                                [(0, []), refused], FETCH_REACHES=frozenset()))
        check("revert/p5-fetch-dashdash-red", *flip([lambda: p5(P5_FETCH_DASHDASH[1])], [refused],
                                                    OPERANDS_AFTER_DASHDASH=frozenset()))
        check("revert/p5-named-ref-red", *flip([lambda text=text: p5(text) for text in P5_NAMED_REF], [(0, [])] * 2,
                                               reach_moves=lambda ref, named: not fixed_ref(ref)))
        check("revert/p5-governing-pin-red", *flip(
            [lambda: p5(P5_GOVERNING_PIN[0])], [(0, [])],
            governing_pins=lambda line_pins, clause_pins: line_pins + clause_pins))
        check("revert/p5-clone-revision-red", *flip(
            [lambda text=text: p5(text) for text in P5_CLONE_REVISION[:2]], [refused] * 2,
            REACH_VALUE_OPTIONS=dict(REACH_VALUE_OPTIONS, clone=REACH_VALUE_OPTIONS["clone"] - {"--revision"}),
            CLONE_REVISION_OPTIONS=frozenset()))
    finally:
        shutil.rmtree(base, ignore_errors=True)
    # ---------- P6: a declared input (an INPUT line) must exist on the lint's host; {T} is a fresh directory ----------
    # {T} is drawn through a stand-in for mkdtemp whose first draw always holds marks (as a real draw can),
    # so preflight/p6-fixture-verbatim sees every draw the call site made, and a call site that draws
    # with plain mkdtemp fails it on every run, not only on an unlucky draw
    draws = []

    def marked_first(prefix):
        directory = tempfile.mkdtemp(prefix=prefix + "_", suffix="_") if not draws else tempfile.mkdtemp(
            prefix=prefix)
        draws.append((prefix, directory))
        return directory

    inputs = _p6_input_root(make=marked_first)
    locked = inputs / "locked"
    try:
        os.makedirs(inputs / "dir with space")
        os.makedirs(locked)
        for name in ("in.md", "dir with space/in.md", "unreadable.md", "locked/in.md"):
            with open(inputs / name, "w", encoding="utf-8") as handle:
                handle.write("input\n")
        os.symlink(inputs / "nowhere.md", inputs / "dangling.md")
        os.mkfifo(inputs / "fifo")
        os.chmod(inputs / "unreadable.md", 0)
        os.chmod(locked, 0)

        def p6(text, family="alpha"):
            return _outcome(text.replace("{T}", str(inputs)), family)

        def p6_code(text):
            outcome = p6(text)
            return outcome if isinstance(outcome, str) else outcome[0]

        def unreadable_code():
            """The mode-000 vector with os.access refusing for every uid, so it runs as root too."""
            with _patched(input_readable=lambda path: False):
                return p6_code("INPUT: {T}/unreadable.md\n")

        # {T} renders verbatim: a mkdtemp draw the reading renders as emphasis names a path without the
        # marks; the call site above drew {T} through the marked-first stand-in, its marked draws were
        # removed and drawn again, never handed to the fixtures below, and {T} reads back as written
        marked = inputs / "draw-_k9b51z_"
        check("preflight/p6-fixture-verbatim", (
            _input_declarations.read("INPUT: {}/in.md\n".format(marked)) == ([(1, "{}/in.md".format(marked))], []),
            len(draws) > 1, set(prefix for prefix, _ in draws),
            [os.path.lexists(directory) for _, directory in draws[:-1]] == [False] * (len(draws) - 1),
            Path(draws[-1][1]) == inputs if draws else None,
            _input_declarations.read("INPUT: {}/in.md\n".format(inputs))),
            (False, True, {"aiqt-brief-input-"}, True, True, ([(1, "{}/in.md".format(inputs))], [])))
        # the helper's refusal paths: when every draw holds a mark it raises the error it was passed after
        # exactly `attempts` draws, each removed; with no attempts it raises before any draw; and a
        # temporary root that itself holds a mark, or a character outside ASCII, raises before any draw.
        # The stand-in refuses a draw past the allowance, so a helper that keeps drawing ends as "ceiling"
        check("preflight/p6-fixture-all-marked-refused", [_verbatim_refusal(attempts) for attempts in (1, 2, 5)],
              [("refused", 1, True), ("refused", 2, True), ("refused", 5, True)])
        check("preflight/p6-fixture-zero-attempts-refused", _verbatim_refusal(0), ("refused", 0, True))
        check("preflight/p6-fixture-marked-root-refused", [_verbatim_refusal(3, root=os.path.join(
            tempfile.gettempdir(), name)) for name in ("root-_k9b51z_", "root*k9", "root\\k9", "rooték9")],
              [("refused", 0, True)] * 4)
        p6_missing = (1, [("P6", "HARD")])
        check("preflight/p6-present-quiet", [p6(text) for text in (
            "INPUT: {T}/in.md\n", "INPUT: \"{T}/dir with space/in.md\"\n", "INPUT: `{T}/dir with space/in.md`\n",
            "INPUT: {T}\n", "INPUT: \"{T}/dir with space\"\n", "**INPUT:** {T}/in.md\n", "**INPUT**: {T}/in.md\n",
            "- INPUT: {T}/in.md\n", "* INPUT: {T}/in.md\n", "+ INPUT: {T}/in.md\n")], [(0, [])] * 10)
        # every form a reader shows as INPUT: declares: emphasis however it is spelt, a numbered item, an
        # escaped or character-referenced colon, a fullwidth or confusable spelling, a combining or format
        # character the fold removes, strikethrough, and a declaration after a list item's fence or an
        # indented code block (the parsed document hides nothing there); each with the input present
        check("preflight/p6-markdown-present-quiet", [p6(text) for text in (
            "__INPUT:__ {T}/in.md\n", "_INPUT:_ {T}/in.md\n", "*INPUT:* {T}/in.md\n",
            "1. INPUT: {T}/in.md\n", "INPUT\\: {T}/in.md\n", "INPUT&#58; {T}/in.md\n",
            "INPUT： {T}/in.md\n", "ＩＮＰＵＴ: {T}/in.md\n",
            "I" + chr(0x034F) + "NPUT: {T}/in.md\n", "INPUT" + chr(0xFE0F) + ": {T}/in.md\n",
            "~~INPUT:~~ {T}/in.md\n",
            "- ```text\n  example\n  ```\n\nINPUT: {T}/in.md\n",
            "Intro.\n\n    ```\n\nINPUT: {T}/in.md\n",
            "INPUT: {T}/in.md")], [(0, [])] * 14)
        # the end of the declaration: exactly at the path's end, just inside (trailing whitespace), just outside
        check("preflight/p6-trailing-boundary", [p6(text) for text in (
            "INPUT: {T}/in.md\n", "INPUT: {T}/in.md  \t \n", "INPUT: {T}/in.md extra\n")],
            [(0, []), (0, []), "CannotEvaluate"])
        # prose is never judged: a missing input named only in prose, an output to create, a placeholder
        # clone line, a mid-line mention of the word input, a glued or mid-line label, a lone pipe row
        # with no delimiter row, an unlisted look-alike letter or colon (the bounded table's named miss)
        # and a link reference definition (which renders as nothing) all pass
        check("preflight/p6-prose-quiet", [p6(text) for text in (
            "Read {T}/missing.md and summarise it.\n", "Write your notes to {T}/out/new.md (create it).\n",
            "Make a scratch clone: `git clone --no-hardlinks <url> <scratch>/r && git -C <scratch>/r checkout "
            "--detach <pin>`\n", "Input files are listed below: {T}/missing.md\n",
            "The tool's input: a TOML file.\n", "1.INPUT: {T}/missing.md\n",
            "Step 1 - INPUT: {T}/missing.md\n", "| INPUT | {T}/missing.md |\n",
            "| INPUT: | {T}/missing.md |\n",
            "| Input | Expected |\n|---|---|\n| a | b |\n",
            "ɪɴᴘᴜᴛ: {T}/missing.md\n", "INPUTꓽ {T}/missing.md\n",
            "[INPUT]: {T}/missing.md \"title\"\n")], [(0, [])] * 13)
        check("preflight/p6-missing-hard", [p6(text) for text in (
            "INPUT: {T}/missing.md\n", "**INPUT:** {T}/missing.md\n", "**INPUT**: {T}/missing.md\n",
            "INPUT: {T}/dangling.md\n", "INPUT: {T}/in.md/x\n")]
            + [p6("INPUT: {T}/missing.md\n", "gamma")], [p6_missing] * 6)
        # the declaring forms above go HARD the same way when their input is missing, the list-fence and
        # indented-code briefs and a brief with no final newline included
        check("preflight/p6-markdown-missing-hard", [p6(text) for text in (
            "__INPUT:__ {T}/missing.md\n", "_INPUT:_ {T}/missing.md\n", "*INPUT:* {T}/missing.md\n",
            "1. INPUT: {T}/missing.md\n", "INPUT\\: {T}/missing.md\n", "INPUT&#58; {T}/missing.md\n",
            "ІNPUT: {T}/missing.md\n", "I" + chr(0x034F) + "NPUT: {T}/missing.md\n",
            "- ```text\n  example\n  ```\n\nINPUT: {T}/missing.md\n",
            "Intro.\n\n    ```\n\nINPUT: {T}/missing.md\n",
            "Intro.\n\n\t```\n\nINPUT: {T}/missing.md\n",
            "INPUT: {T}/missing.md")], [p6_missing] * 12)
        # ASCII-only rendered labels: a character reference or intraword emphasis spells INPUT: with no
        # literal "nput" substring and no non-ASCII character anywhere in the brief, so the reading must
        # answer them from the parsed document, never from a text shortcut; the reference-spelt look-alike
        # (it renders Input:) is refused the same way
        check("preflight/p6-ascii-rendered-present-quiet", [p6(text) for text in (
            "I&#78;PUT: {T}/in.md\n", "IN**PUT**: {T}/in.md\n", "IN*PUT*: {T}/in.md\n")], [(0, [])] * 3)
        check("preflight/p6-ascii-rendered-missing-hard", [p6(text) for text in (
            "I&#78;PUT: {T}/missing.md\n", "IN**PUT**: {T}/missing.md\n", "IN*PUT*: {T}/missing.md\n")],
            [p6_missing] * 3)
        check("preflight/p6-ascii-look-alike-cannot-evaluate", p6("Inp&#117;t: {T}/in.md\n"),
              "CannotEvaluate")
        # inside code nothing is a declaration and nothing is a look-alike: a fenced or tab-indented INPUT
        # line, a quoted workflow's indented inputs: key, the label in a code span, a shell snippet, an
        # unclosed fence (whose four-space closer closes nothing, so the rest stays code) and a format
        # character in fenced or code-span text are all unread
        check("preflight/p6-fence-quiet", [p6(text) for text in (
            "```\nINPUT: {T}/missing.md\n```\n", "~~~\nInput: {T}/missing.md\n~~~\n",
            "A quoted workflow:\n```yaml\non:\n  workflow_dispatch:\n    inputs:\n      target:\n```\nRead it.\n",
            "```\nINPUT: {T}/i" + chr(0x200B) + "n.md\n```\n")], [(0, [])] * 4)
        check("preflight/p6-code-quiet", [p6(text) for text in (
            "\tINPUT: {T}/missing.md\n", "Intro.\n\n    INPUT: {T}/missing.md\n",
            "Intro.\n\n    inputs:\n      target: x\n", "`INPUT: {T}/missing.md`\n",
            "`cat input | wc -l`\n", "```\ncode\n    ```\nINPUT: {T}/missing.md\n",
            "a `co" + chr(0x200B) + "de` span\n",
            "`x` " * 50 + "`y" + chr(0x200B) + "z`\n")], [(0, [])] * 8)
        table = parse_table(TABLE_FIXTURE.encode("utf-8"))
        second = evaluate("INPUT: {T}/in.md\nINPUT: {T}/missing.md\n".replace("{T}", str(inputs)).encode("utf-8"),
                          "alpha", table)
        check("preflight/p6-second-line-named", (second[0], [(rule, line) for rule, _, line, _, _ in second[1]]),
              (1, [("P6", 2)]))
        check("preflight/p6-shape-cannot-evaluate", [p6(text) for text in (
            "INPUT: <scratch>/in.md\n", "INPUT: $HOME/in.md\n", "INPUT: ~/in.md\n", "INPUT: docs/in.md\n",
            "INPUT: {T}/a/../in.md\n", "INPUT: {T}/*.md\n", "INPUT: {T}/{a,b}.md\n", "INPUT:\n", "INPUT: \"\"\n",
            "INPUT: \"{T}/in.md\n", "INPUT: {T}/dir with space/in.md\n", "**INPUT: {T}/in.md\n",
            "INPUT:** {T}/in.md\n")], ["CannotEvaluate"] * 13)
        check("preflight/p6-look-alike-cannot-evaluate", [p6(text) for text in (
            "Input: {T}/in.md\n", "input: {T}/in.md\n", "INPUTS: {T}/in.md\n",
            "INPUT : {T}/in.md\n", chr(0x0456) + "nput: {T}/in.md\n", "**INPUT: {T}/in.md\n",
            "x\nInput: {T}/in.md\n")], ["CannotEvaluate"] * 7)
        # the look-alike scan reads each rendered paragraph line's, heading's or table cell's start, past
        # leading dashes, bullets and bare markup marks: a task-list item, another bullet, inline HTML
        # around the label, a dash prefix, a blockquoted label, a heading, a header cell that is exactly
        # the token, and a label line of an HTML block or comment are never ignored
        check("preflight/p6-look-alike-start-cannot-evaluate", [p6(text) for text in (
            "- [ ] INPUT: {T}/in.md\n", chr(0x2022) + " INPUT: {T}/in.md\n",
            "<b>INPUT:</b> {T}/in.md\n",
            chr(0x2013) + " INPUT: {T}/in.md\n", chr(0x2014) + " INPUT: {T}/in.md\n",
            "> INPUT: {T}/in.md\n", "## Inputs:\n",
            "| INPUT | x |\n|---|---|\n| a | b |\n",
            "<p>INPUT: {T}/in.md</p>\n", "<!--\nINPUT: {T}/in.md\n-->\n")], ["CannotEvaluate"] * 10)
        # the bounded confusable fold serves the declaration itself: Cyrillic and Greek I and a colon-like
        # character fold to the exact label, which declares and is judged on the host
        check("preflight/p6-confusable-declares", [p6(text) for text in (
            chr(0x0406) + "NPUT: {T}/in.md\n", chr(0x0399) + "NPUT: {T}/in.md\n",
            "INPUT" + chr(0xA789) + " {T}/in.md\n", "INPUT" + chr(0x2236) + " {T}/in.md\n")], [(0, [])] * 4)
        check("preflight/p6-confusable-missing-hard", [p6(text) for text in (
            chr(0x0406) + "NPUT: {T}/missing.md\n", chr(0x0399) + "NPUT: {T}/missing.md\n",
            "INPUT" + chr(0xA789) + " {T}/missing.md\n")], [p6_missing] * 3)
        # the named misses of the bounded fold: a word between the token and the colon declares nothing
        # and is no look-alike, and prose naming the token with no colon after it passes
        check("preflight/p6-word-miss-quiet", [p6(text) for text in (
            "INPUT FILE: {T}/missing.md\n", "The INPUT files are described here.\n",
            "Input files are below: {T}/missing.md\n")], [(0, [])] * 3)
        # a line separator other than LF, anywhere, refuses the brief before any rule runs (a form feed is
        # one here, since the parser reads it as a line ending)
        check("preflight/p6-separator-cannot-evaluate", [p6(text) for text in (
            "INPUT: {T}/in.md\r\n", "x\rINPUT: {T}/in.md\n", "x" + chr(0x2028) + "y\n",
            "x" + chr(0x2029) + "y\n", "x" + chr(0x0085) + "y\n", "x" + chr(0x0C) + "y\n")],
            ["CannotEvaluate"] * 6)
        # a format character outside a fence refuses the brief: one inside a declared path, one glued to
        # the label, a byte order mark at the brief's start and one in plain prose
        check("preflight/p6-format-cannot-evaluate", [p6(text) for text in (
            "INPUT: {T}/i" + chr(0x200B) + "n.md\n", "INPUT:" + chr(0xAD) + " {T}/in.md\n",
            chr(0xFEFF) + "INPUT: {T}/in.md\n", "Read the notes" + chr(0x200B) + " first.\n",
            "`x` " * 50 + "a" + chr(0x200B) + "b\n")],
            ["CannotEvaluate"] * 5)
        check("preflight/p6-not-file-or-directory-cannot-evaluate",
              [p6(text) for text in ("INPUT: {T}/fifo\n", "INPUT: /dev/null\n")], ["CannotEvaluate"] * 2)
        # a uid that reads a mode-000 file (root, or a capability) cannot show the permission refusal: recorded
        enforced = not os.access(inputs / "unreadable.md", os.R_OK)
        skipped = "skipped: this uid reads a mode-000 file, so os.access cannot refuse here"
        check("preflight/p6-permission-cannot-evaluate",
              [p6(text) for text in ("INPUT: {T}/unreadable.md\n", "INPUT: {T}/locked/in.md\n")] if enforced
              else skipped, ["CannotEvaluate"] * 2 if enforced else skipped)
        if not enforced:
            print("NOTE: preflight/p6-permission-cannot-evaluate " + skipped)
        printed = io.StringIO()
        brief_path, table_path = inputs / "brief.md", inputs / "table.toml"
        with open(brief_path, "w", encoding="utf-8") as handle:
            handle.write("INPUT: {}/missing.md\n".format(inputs))
        with open(table_path, "w", encoding="utf-8") as handle:
            handle.write(TABLE_FIXTURE)
        with contextlib.redirect_stdout(printed):
            refused = run(str(brief_path), "alpha", table_path)
        check("preflight/p6-refuse-line", (refused, "declares an input that does not exist" in printed.getvalue(),
                                           INPUT_HINT in printed.getvalue()), (1, True, True))
        missing = lambda: p6_code("INPUT: {T}/missing.md\n")  # noqa: E731
        check("revert/p6-red", *flip([missing], [0], rule_p6=nothing))
        check("revert/p6-probe-red", *flip([missing], [0], input_state=lambda path: (None, None)))
        check("revert/p6-eacces-red", *flip([unreadable_code], [1], MISSING_ERRNOS=MISSING_ERRNOS | {errno.EACCES}))
        # ---------- P10: a forbidden path the brief also declares on an INPUT line or names as a gate input ----------
        p10_warned, p10_quiet = (0, [("P10", "ADVISORY")]), (0, [])   # P10 warns and never sets the exit code
        p10_same = lambda: p6("INPUT: {T}/in.md\n\nNever read {T}/in.md.\n")  # noqa: E731
        p10_parent = lambda: p6("INPUT: {T}/in.md\n\nDo not touch {T} at all.\n")  # noqa: E731
        p10_gate = lambda: p6("Run tools/check_x.py {T}/data.md.\n\nNever read {T}/data.md.\n")  # noqa: E731
        p10_gate_parent = lambda: p6("Run tools/check_x.py --input={T}/data.md.\n\nDo not touch {T}.\n")  # noqa: E731
        p10_families = [lambda family=family: p6("INPUT: {T}/in.md\n\nNever read {T}/in.md.\n", family)
                        for family in ("alpha", "beta", "gamma")]
        check("p10/input-forbidden-warned", [p10_same(), p10_parent()], [p10_warned] * 2)
        check("p10/gate-input-forbidden-warned", [p10_gate(), p10_gate_parent()], [p10_warned] * 2)
        # quiet: an unrelated path, a sibling that shares a prefix, a prohibition with no INPUT line, an INPUT line with
        # no prohibition, a forbidden file inside a declared directory, a path before the prohibition on its line, a
        # tool named after a prohibition, and a gate whose read set the brief does not name
        p10_quiet_briefs = ("INPUT: {T}/in.md\n\nNever read {T}/other.md.\n",
                            "INPUT: {T}/in.md\n\nNever read {T}/in.\n",
                            "Never read {T}/in.md.\n",
                            "INPUT: {T}/in.md\n\nRead {T}/in.md.\n",
                            "INPUT: {T}\n\nNever read {T}/in.md.\n",
                            "INPUT: {T}/in.md\n\nRead {T}/in.md and never anything else.\n",
                            "Never run tools/check_x.py {T}/data.md.\n\nNever read {T}/data.md.\n",
                            "Run tools/check_x.py.\n\nNever read {T}/data.md.\n")
        check("p10/unrelated-and-one-sided-quiet", [p6(text) for text in p10_quiet_briefs],
              [p10_quiet] * len(p10_quiet_briefs))
        check("p10/every-family", [outcome() for outcome in p10_families], [p10_warned] * 3)
        # the finding stands on the prohibition's line and its message names both lines and both paths
        p10_found = rule_p10(PreflightText("INPUT: {0}/in.md\n\nDo not touch {0}.\n".format(inputs)), None, None)
        check("p10/message-names-both-lines",
              [(rule, severity, line, "line 3 forbids {},".format(inputs) in message,
                "covers {}/in.md, the input declared on line 1;".format(inputs) in message) for rule, severity, line,
               message, _ in p10_found], [("P10", "ADVISORY", 3, True, True)])
        # each warning row fails with the rule removed, with the containment read as exact match only (the parent rows),
        # and with the shared prohibition reading patched out
        p10_warning_rows = [p10_same, p10_parent, p10_gate, p10_gate_parent] + p10_families
        check("revert/p10-red", *flip(p10_warning_rows, [p10_quiet] * len(p10_warning_rows), rule_p10=nothing))
        check("revert/p10-containment-red", *flip(
            [p10_parent, p10_gate_parent], [p10_quiet] * 2,
            forbids_path=lambda forbidden, path: normalise(forbidden) == normalise(path)))
        check("revert/p10-prohibition-red", *flip([p10_same, p10_gate], [p10_quiet] * 2, PROHIBITION_RE=never))
        # a prohibition forbids only its own object, and only reading it: another act, another object, a verb that
        # is not a read and a later path on the line are quiet; with the earlier reading put back (every placed path
        # after the line's first prohibition) each of them warns
        p10_honest_briefs = ("INPUT: {T}/in.md\n\nNever write to {T}/in.md; it is read-only.\n",
                             "INPUT: {T}/in.md\n\nDo not modify any file under {T}.\n",
                             "INPUT: {T}/in.md\n\nNever write outside {T}.\n",
                             "INPUT: {T}/in.md\n\nDo not forget to read {T}/in.md.\n",
                             "INPUT: {T}/in.md\n\nNever skip {T}/in.md.\n",
                             "INPUT: {T}/in.md\n\nDo not read anything except {T}/in.md.\n",
                             "INPUT: {T}/in.md\n\nNever guess; read {T}/in.md.\n",
                             "INPUT: {T}/in.md\n\nDo not use {T} as scratch.\n",
                             "Run tools/check_x.py --repo {T}.\n\nDo not modify {T}.\n",
                             "Run tools/check_x.py {T}/data.md.\n\nNever write outside {T}.\n")
        p10_honest = [lambda text=text: p6(text) for text in p10_honest_briefs]

        def p10_every_path(line):
            negation = PROHIBITION_RE.search(line)
            return [(start, path) for start, path, placed in path_words(line)
                    if placed and negation and start >= negation.end()]
        check("p10/honest-prohibition-quiet", [outcome() for outcome in p10_honest], [p10_quiet] * len(p10_honest))
        check("revert/p10-object-red", *flip(p10_honest, [p10_warned] * len(p10_honest), prohibited_reads=p10_every_path))
        check("revert/p10-read-verb-red", *flip(p10_honest[:2] + p10_honest[8:9], [p10_warned] * 3,
                                                P10_READ_VERBS=P10_READ_VERBS | P10_OTHER_VERBS))
        check("revert/p10-filler-red", *flip(p10_honest[5:6], [p10_warned], P10_FILLERS=P10_FILLERS | {"except"}))
        # a read prohibition still warns with a run of verbs, an adverb, fillers, a second object, emphasis around
        # its word, and as the second prohibition on its line
        p10_read_briefs = ("INPUT: {T}/in.md\n\nNever read or edit {T}/in.md.\n",
                           "INPUT: {T}/in.md\n\nDo not ever look at anything under {T}.\n",
                           "INPUT: {T}/in.md\n\nNever read {T}/other.md or {T}/in.md.\n",
                           "INPUT: {T}/in.md\n\n**Never** read {T}/in.md.\n",
                           "INPUT: {T}/in.md\n\nNever guess; never open {T}/in.md.\n")
        check("p10/read-prohibition-warned", [p6(text) for text in p10_read_briefs], [p10_warned] * 5)
        # a path object in Markdown markup or quotes is read; with the opening markup no longer skipped
        # each is quiet, and with the closing markup no longer dropped the unquoted ones outside [ ] are (an
        # opening [ ends the path at its ] whatever the closing markup)
        p10_markup_briefs = ("INPUT: {T}/in.md\n\nNever read **{T}/in.md**.\n",
                             "INPUT: {T}/in.md\n\nDo not touch *{T}*.\n",
                             "INPUT: {T}/in.md\n\nDo not touch _{T}_.\n",
                             "INPUT: {T}/in.md\n\nNever read ~~{T}/in.md~~.\n",
                             "INPUT: {T}/in.md\n\nNever read <{T}/in.md>.\n",
                             "INPUT: {T}/in.md\n\nNever read [{T}/in.md].\n",
                             "INPUT: {T}/in.md\n\nNever read **`{T}/in.md`**.\n",
                             "INPUT: \"{T}/dir with space/in.md\"\n\nNever read '{T}/dir with space/in.md'.\n")
        p10_markup = [lambda text=text: p6(text) for text in p10_markup_briefs]
        check("p10/markup-object-warned", [outcome() for outcome in p10_markup], [p10_warned] * len(p10_markup))
        check("revert/p10-open-markup-red", *flip(p10_markup, [p10_quiet] * len(p10_markup), P10_OPEN_MARKUP=""))
        check("revert/p10-close-markup-red", *flip(p10_markup[:5], [p10_quiet] * 5, P10_CLOSE_MARKUP=""))
        # a Markdown backslash escape in the path object is read as its character, as the INPUT side reads it
        p10_escaped = lambda: len(rule_p10(PreflightText(  # noqa: E731
            "INPUT: /w/in_x.md\n\nNever read /w/in\\_x.md.\n"), None, None))
        check("p10/escaped-object-warned", p10_escaped(), 1)
        check("revert/p10-escape-red", *flip([p10_escaped], [0], P10_ESCAPE_RE=never))
        # a prohibition quoted in a code span, a double-quoted span or a fence is not read
        # (an example, not an order); with the span or the fence no longer read each warns
        p10_quoted = [lambda: p6("INPUT: {T}/in.md\n\nA bad brief says `Never read {T}/in.md.` here.\n"),
                      lambda: p6("INPUT: {T}/in.md\n\nA bad brief says \"Never read {T}/in.md.\" here.\n")]
        p10_fenced = lambda: p6("INPUT: {T}/in.md\n\n```\nNever read {T}/in.md.\n```\n")  # noqa: E731
        check("p10/quoted-prohibition-quiet", [outcome() for outcome in p10_quoted + [p10_fenced]], [p10_quiet] * 3)
        check("revert/p10-quoted-red", *flip(p10_quoted, [p10_warned] * 2, quoted_spans=nothing))
        check("revert/p10-fence-red", *flip([p10_fenced], [p10_warned], fenced_lines=lambda text: frozenset()))
        # a gate input that shares one code span or quoted span with its tool, or is glued to --check=, stands after
        # the tool; read from its word's start (the earlier reading) each is quiet
        p10_gate_spans = [lambda: p6("Run `tools/check_x.py {T}/data.md`.\n\nNever read {T}/data.md.\n"),
                          lambda: p6("Run \"tools/check_x.py {T}/data.md\".\n\nNever read {T}/data.md.\n"),
                          lambda: p6("Run the gate with --check={T}/data.md.\n\nNever read {T}/data.md.\n")]
        check("p10/gate-input-span-warned", [outcome() for outcome in p10_gate_spans], [p10_warned] * 3)
        check("revert/p10-gate-span-red", *flip(p10_gate_spans, [p10_quiet] * 3, placed_paths=lambda line: [
            (start, path) for start, path, placed in path_words(line) if placed]))
        # a bare / is no object (more often a separator than the root)
        p10_root = lambda: p6("INPUT: {T}/in.md\n\nNever read / directly.\n")  # noqa: E731
        check("p10/bare-root-quiet", p10_root(), p10_quiet)
        check("revert/p10-root-red", *flip([p10_root], [p10_warned], P10_MIN_PARTS=0))
        # a Markdown link's text is the path object ([/w/in.md](/w/in.md) warned before markup was read); with an
        # opening [ no longer ending the path at its ] each is read whole and is quiet
        p10_links = [lambda: p6("INPUT: {T}/in.md\n\nNever read [{T}/in.md]({T}/in.md).\n"),
                     lambda: p6("INPUT: {T}/in.md\n\nNever read [{T}/a.md]({T}/a.md) or [{T}/in.md]({T}/in.md).\n")]
        check("p10/link-text-object-warned", [outcome() for outcome in p10_links], [p10_warned] * 2)
        check("revert/p10-link-text-red", *flip(p10_links, [p10_quiet] * 2, P10_LINK_TEXT=""))
        # an and or or after a comma opens a new clause and ends the path list; with it read as a link again each
        # of these warns
        p10_clauses = [lambda: p6("INPUT: {T}/in.md\n\nDo not open {T}/a.md, and {T}/in.md is the gate's data.\n"),
                       lambda: p6("INPUT: {T}/in.md\n\nNever read {T}/a.md and {T}/b.md, and {T}/in.md is the input.\n"),
                       lambda: p6("INPUT: {T}/in.md\n\nNever read {T}/a.md, or {T}/in.md is stale.\n")]
        check("p10/clause-after-comma-quiet", [outcome() for outcome in p10_clauses], [p10_quiet] * 3)
        check("revert/p10-clause-red", *flip(p10_clauses, [p10_warned] * 3, P10_CLAUSE_LINKS=frozenset()))
        # a list linked by bare commas keeps its last path after a comma and an and or or, and nor after a comma
        # carries the list
        p10_comma_lists = ("INPUT: {T}/in.md\n\nNever read {T}/a.md, {T}/b.md, and {T}/in.md.\n",
                           "INPUT: {T}/in.md\n\nNever read {T}/a.md, {T}/b.md, or {T}/in.md.\n",
                           "INPUT: {T}/in.md\n\nNever read {T}/a.md, nor {T}/in.md.\n")
        check("p10/comma-list-warned", [p6(text) for text in p10_comma_lists], [p10_warned] * 3)
        check("revert/p6-near-input-red", *parser_flip([lambda: p6_code("Input: {T}/in.md\n")], [0],
                                                       NEAR_INPUT_RE=never))
        check("revert/p6-shape-red", *parser_flip([lambda: p6_code("INPUT: {T}/*.md\n")], [1],
                                                  INPUT_SHAPE_CHARACTERS=frozenset()))
        # the TEXT gate: with the separator refusal patched out, a U+2028 after the path is read as
        # trailing whitespace and the declaration passes; with it, the brief is refused
        check("revert/p6-separator-red", *parser_flip(
            [lambda: p6_code("INPUT: {T}/in.md" + chr(0x2028) + "\n")], [0], SEPARATOR_RE=never))
        # with the format-character refusal patched out AND the declarations read from the stripped text,
        # the zero-width space is removed silently and the declaration resolves to the present in.md: the
        # silent pass the gate and the raw read replaced (either seam alone still refuses or goes HARD)
        check("revert/p6-format-red", *flip(
            [lambda: p6_code("INPUT: {T}/i" + chr(0x200B) + "n.md\n")], [0],
            forbidden_text=lambda text: None,
            read_inputs=lambda text: _input_declarations.read(
                "".join(ch for ch in text if unicodedata.category(ch) != "Cf"))))
        # with the code-block rule patched out, a quoted workflow's indented inputs: key is a look-alike
        check("revert/p6-fence-red", *parser_flip(
            [lambda: p6_code("```yaml\non:\n  workflow_dispatch:\n    inputs:\n      target:\n```\n")],
            ["CannotEvaluate"], CODE_BLOCKS_ARE_CODE=False))
        # with the code-span rule patched out, a label quoted in backticks is a look-alike again
        check("revert/p6-code-span-red", *parser_flip(
            [lambda: p6_code("`Input: {T}/in.md`\n")], ["CannotEvaluate"], CODE_SPANS_ARE_CODE=False))
        # with the ignored categories emptied, a combining character splits the label unseen
        check("revert/p6-ignored-categories-red", *parser_flip(
            [lambda: p6_code("I" + chr(0x034F) + "NPUT: {T}/missing.md\n")], [0], IGNORED_CATEGORIES=()))
        # with quoted paragraphs declaring, a blockquoted INPUT line is a declaration, not a look-alike
        check("revert/p6-declaring-kind-red", *parser_flip(
            [lambda: p6_code("> INPUT: {T}/missing.md\n")], [1],
            unit_declares=lambda kind: kind in ("paragraph", "quoted")))
        # with the cell tokens emptied, a header cell that is exactly INPUT passes
        check("revert/p6-cell-token-red", *parser_flip(
            [lambda: p6_code("| INPUT | x |\n|---|---|\n| a | b |\n")], [0], CELL_TOKENS=()))
        # with the confusable table emptied, a Cyrillic I hides the label (and its missing path) again
        check("revert/p6-confusable-red", *parser_flip(
            [lambda: p6_code(chr(0x0406) + "NPUT: {T}/missing.md\n")], [0], CONFUSABLES={}))
        # with the rendering-mark scan patched out, a pure-ASCII brief whose character reference renders
        # the label is answered by the fast path and its missing input goes unseen (the declared path must
        # not spell "nput" itself, which alone forces the parse)
        check("revert/p6-fast-path-red", *parser_flip(
            [lambda: p6_code("I&#78;PUT: /absent-fixture-path/missing.md\n")], [0],
            RENDERING_MARK_RE=never))
        # with the deadline patched to zero, a brief the parse answers well inside it is refused instead
        check("revert/parse-deadline-red", *parser_flip(
            [lambda: p6_code("Input notes.\n\n" + "word word word\n" * 3000)], ["CannotEvaluate"],
            PARSE_DEADLINE_SECONDS=0.0))
        # with the nesting ceiling lifted, the over-deep quote run is read (its text never forces a
        # parse, so the lifted ceiling meets no other bound)
        check("revert/nesting-prescan-red", *parser_flip(
            [lambda: p6_code("> " * 21 + "x\n")], [0], MAX_NESTING_DEPTH=1 << 30))
        # with the whitespace-run scan patched out, the over-long run is read the same way
        check("revert/whitespace-run-red", *parser_flip(
            [lambda: p6_code("a" + " " * 2001 + "b\n")], [0], WHITESPACE_RUN_RE=never))
        # with the run class narrowed to space and tab (the class a remembered list would have kept), an
        # over-long vertical-tab or no-break-space run is read again instead of refused
        check("revert/whitespace-class-red", *parser_flip(
            [lambda: p6_code("Input notes.\n\na" + "\x0b" * 2001 + "b\n"),
             lambda: p6_code("Input notes.\n\na" + "\xa0" * 2001 + "b\n")], [0, 0],
            WHITESPACE_RUN_RE=re.compile(r"[ \t]{2001}")))
        # with the block-structure resets patched out, a block's outcome depends on the unrelated deep
        # list before it again (each of these briefs reads clean with the resets); the wide line is
        # indented code, not a fence, so the fenced-code skip takes no part
        wide_code = " " * 40 + "- x\n"
        check("revert/nesting-resets-red", *parser_flip(
            [lambda: p6_code("Input notes.\n\n" + tall_list + "\n# Notes\n\n" + wide_code),
             lambda: p6_code("Input notes.\n\n" + tall_list + "# Notes\n" + wide_code),
             lambda: p6_code("Input notes.\n\n" + tall_list + "\nplain prose.\n" + wide_code)],
            ["CannotEvaluate"] * 3, NESTING_RESETS=False))
        # with the fenced-code skip patched out, a quoted diff's deeply indented marker lines count as
        # nesting again and the brief is refused (each reads clean with the skip)
        check("revert/nesting-fences-red", *parser_flip(
            [lambda: p6_code("Input notes.\n\n```diff\n" + diff_body + "```\n"),
             lambda: p6_code("Input notes.\n\n- ```diff\n" + indented_body("  ") + "  ```\n")],
            ["CannotEvaluate"] * 2, NESTING_FENCES=False))
        # with the list marker's digits read as Unicode again, the fence after an Arabic-Indic or
        # fullwidth marker is placed, its diff skipped and each brief read clean (each is refused with
        # ASCII digits)
        check("revert/nesting-marker-ascii-red", *parser_flip(
            [lambda text=text: p6_code(text) for text in other_digit_fences[1:]], [0, 0],
            LIST_MARK_RE=re.compile(r"(\d{1,9}[.)]|[-*+])( +)")))
        # with an open link label cleared at an empty line again, the fence line inside the label is read
        # as a fence, the real nesting after it is skipped and the brief is read clean (each is refused
        # with the label kept open)
        check("revert/nesting-labels-red", *parser_flip(
            [lambda: p6_code("Input notes.\n\n[a\n\n```\n]: /u\n" + deep21),
             lambda: p6_code("Input notes.\n\n[a\n\n~~~\n]: /u\n" + deep21)], [0, 0], NESTING_LABELS=False))
        # with the depth reset again at a margin line inside an open link label or title, the list after
        # the definition is counted from zero, the parser's deeper reading is never refused and each brief
        # is read clean (each is refused with the depth held)
        check("revert/nesting-definitions-red", *parser_flip(
            [lambda text=text: p6_code("Input notes.\n\n" + text) for text in held_definitions],
            [0] * len(held_definitions), NESTING_DEFINITIONS=False))
        fence_opening = _input_declarations._fence_opening

        def fences_read_held(line, position, markers, running, after_blank):
            """_fence_opening fed the calling prescan's held depth in place of its running depth."""
            return fence_opening(line, position, markers, sys._getframe(1).f_locals["holding"], after_blank)

        # with the held depth fed into fence placement again, the prescan reads the fence after the held
        # title as one in a list item or at the top level, its column-0 run cannot be placed, fence
        # skipping stops, the item fence's empty line then sets up a reset, the brief is read clean, and
        # texts of the seeded sample that the running depth alone refuses pass (each is refused with fence
        # placement reading the running depth). This pins agreement with the earlier prescan's refusal,
        # not the parser's reading, which nests the held-fence text only 15 levels deep
        check("revert/nesting-held-fences-red", *parser_flip(
            [lambda: p6_code("Input notes.\n\n" + held_fence[0]), superset_holds], [0, False],
            _fence_opening=fences_read_held))
        # with the nesting ceiling lifted, the no-break-space quote lead is read too, so the ceiling is
        # load-bearing for the quote-prefix vectors (their text never forces a parse)
        check("revert/nesting-quote-prefix-red", *parser_flip(
            [lambda: p6_code(">\xa0" * 30 + "x\n")], [0], MAX_NESTING_DEPTH=1 << 30))
        # the text ceiling is the dispatcher's own brief cap, so a brief-like text the size of the largest
        # real brief measured (92,342 bytes: headings, prose with markup, bullets) is read and answered;
        # with the old 64 KiB ceiling restored it is refused for its size alone
        brief_unit = ("## A section\n\nThe reading takes each paragraph as a reader shows it, with *emphasis*, "
                      "`code` and a [link](https://example.invalid/x) applied.\n\n- one item\n- another item\n\n")
        brief_like = brief_unit * (92342 // len(brief_unit))
        brief_like += "x" * (92342 - len(brief_like) - 1) + "\n"
        check("structure/text-ceiling-dispatch-cap",
              (_input_declarations.MAX_TEXT_BYTES, len(brief_like.encode("utf-8")), _outcome(brief_like)),
              (102400, 92342, (0, [])))
        check("revert/text-ceiling-red", *parser_flip(
            [lambda: p6_code(brief_like)], ["CannotEvaluate"], MAX_TEXT_BYTES=1 << 16))
        # the parse child replaced by stand-ins: each way a child can end is judged on the parent's reading
        # of it, and each guard goes red under the flip that restores the reading without it
        stand_ins = str(inputs / "stand-ins")
        os.makedirs(stand_ins)

        def stand_in(body, text="Input notes.\n"):
            return lambda: _stand_in_read(tempfile.mkdtemp(dir=stand_ins), body, text)

        empty_reading = ("ok", ([], []))
        # a grandchild the child left running when it exited normally is gone once the call returns; with
        # the group kill patched out (the old normal-exit path killed nothing) it survives the call
        check("parse/child-group-killed-after-exit", _grandchild_outcome(stand_ins), (empty_reading, True))
        check("revert/child-group-kill-red", *parser_flip(
            [lambda: _grandchild_outcome(stand_ins)], [(empty_reading, False)], _kill_group=lambda process: None))
        # a child that writes a complete well-formed document and then exits non-zero, or is ended by a
        # signal, is refused; exit 0 is read. With the status read patched out, both failures are read
        exit_three = STAND_IN_DOCUMENT + "os._exit(3)\n"
        terminated = STAND_IN_DOCUMENT + "os.kill(os.getpid(), signal.SIGTERM)\n"
        check("parse/child-exit-status-refused",
              [stand_in(body)() for body in (STAND_IN_DOCUMENT, exit_three, terminated)],
              [empty_reading, "DeclarationError", "DeclarationError"])
        check("revert/child-exit-status-red", *parser_flip(
            [stand_in(exit_three), stand_in(terminated)], [empty_reading] * 2, _check_exit=lambda status: None))
        # well-formed JSON of the wrong shape is a named refusal: a node with no kind, an integer in a node's
        # place, a document with no children list, and a tree deeper than the recursive readings walk; with
        # the shape check patched out each escapes as another exception or reads as an empty document
        no_kind = ("sys.stdout.write(json.dumps({'tree': {'kind': 'Document', 'span': [0, len(text)], "
                   "'children': [{'span': [0, len(text)]}]}}))\n")
        integer_node = ("sys.stdout.write(json.dumps({'tree': {'kind': 'Document', 'span': [0, len(text)], "
                        "'children': [7]}}))\n")
        no_children = "sys.stdout.write(json.dumps({'tree': {'kind': 'Document', 'span': [0, len(text)]}}))\n"
        deep_tree = _deep_tree_body(5000)
        shapes = [stand_in(body) for body in (no_kind, integer_node, no_children, deep_tree)]
        check("parse/child-tree-shape-refused", [shape() for shape in shapes], ["DeclarationError"] * 4)
        check("revert/child-tree-shape-red", *parser_flip(
            shapes, ["KeyError", "AttributeError", empty_reading, "RecursionError"],
            _checked_tree=lambda tree: tree))
        # the depth bound, just inside, exactly at and just over MAX_TREE_DEPTH (the document is level 1)
        check("structure/tree-depth-boundary",
              [stand_in(_deep_tree_body(_input_declarations.MAX_TREE_DEPTH - 3 + offset))()
               for offset in (-1, 0, 1)], [empty_reading, empty_reading, "DeclarationError"])
        # JSON nested past the decoder's own stack bound is the same refusal; with RecursionError dropped
        # from the decode failures it escapes from the decode
        deep_json = stand_in("sys.stdout.write('{\"tree\": ' + '[' * 1000000 + ']' * 1000000 + '}')\n")
        check("parse/child-result-recursion-refused", deep_json(), "DeclarationError")
        check("revert/child-result-recursion-red", *parser_flip(
            [deep_json], ["RecursionError"], CHILD_RESULT_ERRORS=(ValueError,)))
        # the child starts with an empty environment, so a variable of the caller's never reaches it; with
        # the caller's environment handed down again, it does
        check("parse/child-environment-empty", _environment_outcome(stand_ins), (empty_reading, False))
        check("revert/child-environment-red", *parser_flip(
            [lambda: _environment_outcome(stand_ins)], [(empty_reading, True)], CHILD_ENVIRONMENT=None))
        # the child imports its parent from its own directory first and checks the module's file is the one
        # beside it: run under a minimal virtual environment holding a decoy parent in site-packages, the
        # child reads through the copy beside it, and refuses when a site .pth line imported the decoy
        # first. Each flip is built from the child's own source, only when its line is there exactly once:
        # with the directory appended (the old search order) the installed decoy is imported first, and the
        # origin check refuses it; with the origin check removed the pre-imported decoy is used; with both
        # (the old child) the decoy is used either way
        with open(_input_declarations._CHILD_PATH, encoding="utf-8") as handle:
            child_source = handle.read()
        front, appended = "sys.path.insert(0, _HERE)\n", "sys.path.append(_HERE)\n"
        origin = "if _IMPORTED is None or os.path.realpath(_IMPORTED) != _BESIDE:\n"
        path_flip = child_source.replace(front, appended) if child_source.count(front) == 1 else None
        origin_flip = child_source.replace(origin, "if False:\n") if child_source.count(origin) == 1 else None
        both_flips = path_flip.replace(origin, "if False:\n") if path_flip and origin_flip else None
        check("parse/child-imports-beside", _child_import_outcomes(stand_ins, child_source), ("beside", "refused"))
        check("revert/child-import-path-red", _child_import_outcomes(stand_ins, path_flip), ("refused", "refused"))
        check("revert/child-import-origin-red", _child_import_outcomes(stand_ins, origin_flip), ("beside", "decoy"))
        check("revert/child-import-old-red", _child_import_outcomes(stand_ins, both_flips), ("decoy", "decoy"))
    finally:
        if os.path.lexists(locked):
            os.chmod(locked, 0o700)
        shutil.rmtree(inputs, ignore_errors=True)
    # ---------- P7: accepted residuals at the pin ----------
    p7_base = Path(tempfile.mkdtemp(prefix="aiqt-brief-p7-"))
    try:
        p7_repo, p7_commits, p7_tag_pin, p7_replaced = _p7_repo(p7_base)
        p7_old, p7_head, p7_entries = p7_commits[0], p7_commits[3], p7_commits[4]

        def p7(lines, pin=p7_old, family="alpha"):
            return _outcome("BRIEF-PIN: {}\n".format(pin) + lines, family, True, p7_repo)

        p7_hard = (1, [("P7", "HARD")])
        gates_rel, hooks_rel = MANIFEST_RELS["gate"], MANIFEST_RELS["hook"]
        # both whole-field anchors hold at the pin: the gate's and the hook's residue fields exist by id
        check("preflight/p7-whole-field-pass",
              [p7("ACCEPTED-RESIDUAL: gate:g1\n"), p7("ACCEPTED-RESIDUAL: hook:h1\n"),
               p7("ACCEPTED-RESIDUAL: gate:g1\nACCEPTED-RESIDUAL: hook:h1\n")], [(0, [])] * 3)
        # a partial residue (the TOML-decoded field value) and a Python excerpt, inside its def or its
        # nested method, each occur byte-exact at the pin
        check("preflight/p7-excerpt-pass", [p7(lines) for lines in (
            "ACCEPTED-RESIDUAL: " + gates_rel + " :: gate:g1.residue :: old gate residue\n",
            "ACCEPTED-RESIDUAL: " + hooks_rel + " :: hook:h1.residue :: old hook residue\n",
            "ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside old\n",
            "ACCEPTED-RESIDUAL: pkg/mod.py :: Box.method :: boxed needle\n")], [(0, [])] * 4)
        check("preflight/p7-unanchored-hard",
              [p7("ACCEPTED-RESIDUAL:\n"), p7("ACCEPTED-RESIDUAL: just prose words\n"),
               p7("ACCEPTED-RESIDUAL: gates:g1\n")], [p7_hard] * 3)
        check("preflight/p7-missing-id-hard",
              [p7("ACCEPTED-RESIDUAL: gate:absent\n"), p7("ACCEPTED-RESIDUAL: hook:absent\n"),
               p7("ACCEPTED-RESIDUAL: " + gates_rel + " :: gate:absent.residue :: x\n")], [p7_hard] * 3)
        check("preflight/p7-missing-symbol-hard",
              [p7("ACCEPTED-RESIDUAL: pkg/mod.py :: missing :: x\n"),
               p7("ACCEPTED-RESIDUAL: pkg/mod.py :: Box.absent :: x\n"),
               p7("ACCEPTED-RESIDUAL: pkg/mod.py :: method :: boxed needle\n")], [p7_hard] * 3)
        check("preflight/p7-missing-excerpt-hard",
              [p7("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: not there\n"),
               p7("ACCEPTED-RESIDUAL: " + gates_rel + " :: gate:g1.residue :: not there\n")], [p7_hard] * 2)
        # the needle is in the file, only outside the named symbol: never found by a whole-file search
        check("preflight/p7-outside-symbol-hard",
              p7("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle outside symbol\n"), p7_hard)
        # an old pin matches while HEAD differs, and the same excerpt at the later pin matches its content
        check("preflight/p7-old-pin-pass",
              (p7("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside old\n"), p7_head != p7_old,
               p7("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside new\n", p7_head)),
              ((0, []), True, (0, [])))
        # an excerpt present only at HEAD is absent at the old pin
        check("preflight/p7-head-only-hard",
              p7("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside new\n"), p7_hard)
        # byte-exactness: a doubled space, another case, and a CRLF in the decoded residue (its CR and LF
        # are real bytes, so "win end" does not match "win\r\nend") each miss
        check("preflight/p7-byte-exact-hard",
              [p7("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle  inside old\n"),
               p7("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: Needle inside old\n"),
               p7("ACCEPTED-RESIDUAL: " + gates_rel + " :: gate:g1.residue :: win end\n")], [p7_hard] * 3)
        check("preflight/p7-missing-residue-hard",
              [p7("ACCEPTED-RESIDUAL: gate:noresidue\n"),
               p7("ACCEPTED-RESIDUAL: " + gates_rel + " :: gate:noresidue.residue :: x\n")], [p7_hard] * 2)
        # a path with no entry at the pin is HARD for P7 and ADVISORY for P3 (it may be a file to create)
        check("preflight/p7-missing-file-hard",
              p7("ACCEPTED-RESIDUAL: absent/file.py :: f :: x\n"),
              (1, [("P3", "ADVISORY"), ("P7", "HARD")]))
        check("preflight/p7-malformed-cannot-evaluate",
              [p7("ACCEPTED-RESIDUALS: gate:g1\n"), p7("ACCEPTED-RESIDUAL gate:g1\n"),
               p7("ACCEPTED-RESIDUAL: pkg/mod.py :: outer\n"),
               p7("ACCEPTED-RESIDUAL: pkg/mod.py ::  :: x\n")], ["CannotEvaluate"] * 4)
        # a declaration with no pin, an unresolved pin, conflicting pins, or no repository, each through
        # rule_p7 itself where rule_p3 would answer first
        check("preflight/p7-pin-cannot-evaluate",
              [_outcome("ACCEPTED-RESIDUAL: gate:g1\n", "alpha", True, p7_repo),
               _git_outcome(rule_p7, PreflightText(
                   "BRIEF-PIN: 0123456789ab\nACCEPTED-RESIDUAL: gate:g1\n"), None, p7_repo),
               _git_outcome(rule_p7, PreflightText(
                   "BRIEF-PIN: {}\nBRIEF-PIN: {}\nACCEPTED-RESIDUAL: gate:g1\n".format(p7_old, p7_head)),
                   None, p7_repo),
               _git_outcome(rule_p7, PreflightText(
                   "BRIEF-PIN: {}\nACCEPTED-RESIDUAL: gate:g1\n".format(p7_old)), None, None)],
              ["CannotEvaluate"] * 4)
        check("preflight/p7-invalid-toml-cannot-evaluate",
              [p7("ACCEPTED-RESIDUAL: gate:g1\n", p7_commits[2]),
               p7("ACCEPTED-RESIDUAL: " + gates_rel + " :: gate:g1.residue :: a\n", p7_commits[2])],
              ["CannotEvaluate"] * 2)
        check("preflight/p7-duplicate-id-cannot-evaluate",
              [p7("ACCEPTED-RESIDUAL: gate:g1\n", p7_commits[3]),
               p7("ACCEPTED-RESIDUAL: " + gates_rel + " :: gate:g1.residue :: a\n", p7_commits[3])],
              ["CannotEvaluate"] * 2)
        # the label outside a column-zero declaration is prose: one ADVISORY line, nothing read at the pin
        # (gate:absent would be HARD as a declaration), and a brief without the label prints nothing
        check("preflight/p7-prose-advisory",
              [p7(" ACCEPTED-RESIDUAL: gate:absent\n"), p7("Note the ACCEPTED-RESIDUAL label here.\n"),
               p7("No residual lines here.\n")],
              [(0, [("P7", "ADVISORY")]), (0, [("P7", "ADVISORY")]), (0, [])])

        def p7_entry(rel, excerpt, symbol="target"):
            return p7("ACCEPTED-RESIDUAL: {} :: {} :: {}\n".format(rel, symbol, excerpt), p7_entries)

        # a lone CR ends a line for the parser: before the def, and inside a string literal, a slice that
        # counted only LF lines would end past the def and take the needle after it
        check("preflight/p7-lone-cr-scope",
              [p7_entry(rel, excerpt) for rel in ("pkg/cr_line.py", "pkg/cr_string.py")
               for excerpt in ("needle target", "needle after")], [(0, []), p7_hard] * 2)
        # a source whose lines end only in lone CRs is read, never an uncaught IndexError
        check("preflight/p7-cr-only-source",
              [p7_entry("pkg/cr_only.py", "needle target"), p7_entry("pkg/cr_only.py", "needle outside")],
              [(0, []), p7_hard])
        check("preflight/p7-crlf-source",
              [p7_entry("pkg/crlf.py", "needle target"), p7_entry("pkg/crlf.py", "needle after")],
              [(0, []), p7_hard])
        # a declared encoding other than UTF-8 cannot be read (column offsets count UTF-8 bytes); a UTF-8
        # cookie in either spelling is read
        check("preflight/p7-declared-encoding",
              [p7_entry("pkg/latin_first.py", "needle after"), p7_entry("pkg/latin_second.py", "needle after"),
               p7_entry("pkg/utf8_cookie.py", "needle target é"),
               p7_entry("pkg/utf8_cookie.py", "needle after"), p7_entry("pkg/utf8_spelt.py", "needle target")],
              ["CannotEvaluate", "CannotEvaluate", (0, []), p7_hard, (0, [])])
        # bytes that are not UTF-8 only after the second line, with no cookie or a UTF-8 one, pass every
        # cookie check: only the strict decode refuses them
        check("preflight/p7-strict-decode-cannot-evaluate",
              [p7_entry("pkg/latin_body.py", "needle target"),
               p7_entry("pkg/latin_body_utf8_cookie.py", "needle target")], ["CannotEvaluate"] * 2)
        # a non-UTF-8 cookie on the second line of valid UTF-8 bytes is refused: after a lone-CR blank line
        # (hidden from a split that reads only LF line ends) and after a shebang (hidden from a guard that
        # reads only the first line)
        check("preflight/p7-cookie-second-line-cannot-evaluate",
              [p7_entry("pkg/gbk_cr_blank.py", "needle target"), p7_entry("pkg/gbk_shebang.py", "needle target")],
              ["CannotEvaluate"] * 2)
        check("preflight/p7-unparsable-source-cannot-evaluate",
              p7_entry("pkg/broken.py", "needle target"), "CannotEvaluate")
        # a definition whose position cannot be placed in the text is CannotEvaluate, never an uncaught error
        check("preflight/p7-segment-failure-cannot-evaluate",
              [_git_outcome(definition_segment, "x = 1\n", ast.Name(id="x"), "p", "c"),
               _git_outcome(definition_segment, "x = 1\n",
                            ast.Pass(lineno=5, col_offset=0, end_lineno=5, end_col_offset=4), "p", "c"),
               _git_outcome(definition_segment, "x = 'é'\n",
                            ast.Pass(lineno=1, col_offset=0, end_lineno=1, end_col_offset=6), "p", "c")],
              ["CannotEvaluate"] * 3)
        # the size bound: one byte under and exactly P7_READ_MAX_BYTES are read, one byte over is not
        check("preflight/p7-size-bound",
              [p7_entry("pkg/big_{}.py".format(name), "needle big", "big") for name in ("inside", "at", "over")],
              [(0, []), (0, []), "CannotEvaluate"])
        # a symbolic link (mode 120000, a blob) and a submodule entry (mode 160000) are not regular files
        check("preflight/p7-non-regular-entry-cannot-evaluate",
              [p7_entry("pkg/link.py", "needle target"), p7_entry("pkg/sub", "needle target")],
              ["CannotEvaluate"] * 2)
        # a refs/replace entry substitutes the first pin's module blob with the second's: never read
        check("preflight/p7-replace-objects-ignored",
              [p7("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside old\n"),
               p7("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside new\n")], [(0, []), p7_hard])
        # a pin naming an annotated tag object peels to the genuine first commit: the refs/replace entry
        # pointing that tag at a tag of the second commit never decides which commit the pin names
        check("preflight/p7-tag-pin-replace-ignored",
              [p7("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside old\n", p7_tag_pin),
               p7("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside new\n", p7_tag_pin)],
              [(0, []), p7_hard])
        # a refs/replace entry points a commit at one with another path set: the existence probe walks the
        # genuine tree, where the fifth commit's pkg/cr_line.py is absent and pkg/mod.py is present
        check("preflight/p7-exists-replace-ignored",
              [p7("Read pkg/cr_line.py before you answer.\n", p7_replaced),
               p7("Read pkg/mod.py before you answer.\n", p7_replaced)], [(0, [("P3", "ADVISORY")]), (0, [])])
        # the residual reads at the replaced commit list its genuine tree: a path only the replacement adds
        # has no entry there, so the anchor is HARD as for any missing file (and P3 ADVISORY)
        check("preflight/p7-read-replaced-added-path-hard",
              p7("ACCEPTED-RESIDUAL: pkg/cr_line.py :: target :: needle target\n", p7_replaced),
              (1, [("P3", "ADVISORY"), ("P7", "HARD")]))
        # the replacement holds an oversized pkg/mod.py where the genuine tree holds the small one: the
        # entry's size and bytes are the genuine ones, so the anchor holds
        check("preflight/p7-read-replaced-size-ignored",
              p7("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside old\n", p7_replaced), (0, []))
        # REVIEWED HEAD lines with no BRIEF-PIN line, which the conflict checks do not compare, must all
        # resolve to one commit; two that agree pass
        check("preflight/p7-reviewed-heads-cannot-evaluate",
              [_outcome("REVIEWED HEAD: {}\nREVIEWED HEAD: {}\nACCEPTED-RESIDUAL: gate:g1\n".format(
                  p7_old, p7_head), "alpha", True, p7_repo),
               _outcome("REVIEWED HEAD: {}\nREVIEWED HEAD: {}\nACCEPTED-RESIDUAL: gate:g1\n".format(
                   p7_old, p7_old[:12]), "alpha", True, p7_repo)],
              ["CannotEvaluate", (0, [])])

        def p7_case(lines, pin=p7_old):
            return lambda: p7(lines, pin)

        check("revert/p7-red", *flip([p7_case("ACCEPTED-RESIDUAL: just prose words\n")], [(0, [])],
                                     rule_p7=nothing))
        check("revert/p7-symbol-scope-red", *flip(
            [p7_case("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle outside symbol\n")], [(0, [])],
            symbol_segments=lambda data, symbol, path, commit: [data]))
        check("revert/p7-byte-exact-red", *flip(
            [p7_case("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: Needle inside old\n")], [(0, [])],
            excerpt_in=lambda excerpt, data: excerpt.encode("utf-8").lower() in data.lower()))
        pinned_read = read_at_revision
        check("revert/p7-pin-read-red", *flip(
            [p7_case("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside new\n")], [(0, [])],
            read_at_revision=lambda repo, commit, path: pinned_read(repo, p7_head, path)))
        # with the regular-file mode check widened to a symbolic link, the link's target text is read as
        # Python source and the anchor turns from CannotEvaluate into a missing symbol
        check("revert/p7-regular-file-red", *flip(
            [p7_case("ACCEPTED-RESIDUAL: pkg/link.py :: target :: needle target\n", p7_entries)], [p7_hard],
            REGULAR_FILE_MODES=REGULAR_FILE_MODES + ("120000",)))

        def replaced_rev_parse(repo, rev):
            return subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet",
                                   rev + "^{commit}"],
                                  capture_output=True, timeout=GIT_READ_TIMEOUT, env=_git_read_env())

        # with replace objects honoured in the pin resolution again, the replaced tag pin peels to the
        # second commit and the tag-pin anchors swap
        check("revert/p7-tag-pin-replace-red", *flip(
            [p7_case("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside old\n", p7_tag_pin),
             p7_case("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside new\n", p7_tag_pin)],
            [p7_hard, (0, [])], _rev_parse=replaced_rev_parse))

        def replaced_cat_file(repo, commit, path):
            return subprocess.run(["git", "-C", str(repo), "cat-file", "-e", commit + ":" + path],
                                  capture_output=True, timeout=GIT_READ_TIMEOUT, env=_git_read_env())

        # with replace objects honoured in the existence probe again, the replaced commit's path is found
        # through its replacement's tree and the P3 advisory goes quiet
        check("revert/p7-exists-replace-red", *flip(
            [p7_case("Read pkg/cr_line.py before you answer.\n", p7_replaced)], [(0, [])],
            _cat_file=replaced_cat_file))

        def replaced_ls_tree(repo, commit, path):
            return subprocess.run(["git", "-C", str(repo), "ls-tree", "-l", "--full-tree", commit, "--",
                                   ":(literal)" + path],
                                  capture_output=True, timeout=GIT_READ_TIMEOUT, env=_git_read_env())

        # with replace objects honoured in the residual read's ls-tree again, the replaced commit lists its
        # replacement's tree: the added path is found (and its genuine blob read then fails), and the small
        # pkg/mod.py is listed at the replacement's oversized length
        check("revert/p7-read-ls-tree-replace-red", *flip(
            [p7_case("ACCEPTED-RESIDUAL: pkg/cr_line.py :: target :: needle target\n", p7_replaced),
             p7_case("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside old\n", p7_replaced)],
            ["CannotEvaluate"] * 2, _ls_tree_entry=replaced_ls_tree))

        def replaced_cat_blob(repo, commit, path):
            return subprocess.run(["git", "-C", str(repo), "cat-file", "blob", commit + ":" + path],
                                  capture_output=True, timeout=GIT_READ_TIMEOUT, env=_git_read_env())

        # with replace objects honoured in the residual read's blob read again, the replaced commit's
        # pkg/mod.py is read from its replacement's tree (oversized), and the first pin's module blob is read
        # as its replacement (the second commit's content), so the old excerpt goes missing
        check("revert/p7-read-blob-replace-red", *flip(
            [p7_case("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside old\n", p7_replaced),
             p7_case("ACCEPTED-RESIDUAL: pkg/mod.py :: outer :: needle inside old\n")],
            ["CannotEvaluate", p7_hard], _cat_blob=replaced_cat_blob))

        def p7_cookie_mutant(heads, errors="strict"):
            def mutant(data, path, commit):
                text = data.decode("utf-8-sig", errors)
                for line in heads(data):
                    declared, _ = tokenize.detect_encoding(iter((line + b"\n",)).__next__)
                    if codecs.lookup(declared).name not in ("utf-8", "utf-8-sig"):
                        raise CannotEvaluate("{} at {}: declares the encoding {}".format(path, commit, declared))
                return text
            return mutant

        # with the first two lines split on LF only, the lone-CR blank line glues the gbk cookie onto a
        # first line it cannot start, and the source is wrongly read
        check("revert/p7-cookie-cr-split-red", *flip(
            [p7_case("ACCEPTED-RESIDUAL: pkg/gbk_cr_blank.py :: target :: needle target\n", p7_entries)],
            [(0, [])], python_source_text=p7_cookie_mutant(lambda data: data.split(b"\n", 2)[:2])))
        # with only the first line read, the gbk cookie after the shebang is never seen
        check("revert/p7-cookie-second-line-red", *flip(
            [p7_case("ACCEPTED-RESIDUAL: pkg/gbk_shebang.py :: target :: needle target\n", p7_entries)],
            [(0, [])], python_source_text=p7_cookie_mutant(
                lambda data: data.replace(b"\r\n", b"\n").replace(b"\r", b"\n").split(b"\n", 2)[:1])))
        # with the decode weakened to errors='replace' (the two-line cookie check kept), bytes that are not
        # UTF-8 after the second line are read and the anchors pass
        check("revert/p7-strict-decode-red", *flip(
            [p7_case("ACCEPTED-RESIDUAL: pkg/latin_body.py :: target :: needle target\n", p7_entries),
             p7_case("ACCEPTED-RESIDUAL: pkg/latin_body_utf8_cookie.py :: target :: needle target\n", p7_entries)],
            [(0, [])] * 2, python_source_text=p7_cookie_mutant(
                lambda data: data.replace(b"\r\n", b"\n").replace(b"\r", b"\n").split(b"\n", 2)[:2], "replace")))
    finally:
        shutil.rmtree(p7_base, ignore_errors=True)
    # T1: the rule, its verbs, its objects, its fillers, its cure, its prohibition and its description each patched
    # out flips its fixture
    t1_task = "TASK: remove the flaky test.\n"

    def warned(text):
        """Whether the brief draws a T1 WARN (T1 is advisory, so its flips are read from the WARN, not the exit
        code), or "CannotEvaluate"."""
        def outcome():
            got = _outcome(text)
            return got if isinstance(got, str) else ("T1", "WARN") in got[1]
        return outcome

    def accounting(text):
        return lambda: t1_accounting(text)

    check("revert/t1-red", *flip([warned(t1_task)], [False], rule_t1=nothing))
    check("revert/t1-verbs-red", *flip([warned(t1_task), warned("TASK: drop one check.\n")], [False, False],
                                       T1_VERBS=frozenset()))
    check("revert/t1-objects-red", *flip([warned(t1_task), warned("TASK: delete the assertion.\n")], [False, False],
                                         T1_OBJECTS=frozenset()))
    check("revert/t1-fillers-red", *flip([warned(t1_task)], [False], T1_FILLERS=frozenset()))
    check("revert/t1-cure-red", *flip([accounting(t1_task)], [["accounted"]], t1_accounted=lambda lines: True))
    check("revert/t1-cure-both-red", *flip([accounting(t1_task + "AUTHORIZATION: decision 7\n")], [["accounted"]],
                                           T1_CURE_LABELS=("AUTHORIZATION:",)))
    check("revert/t1-prohibition-red", *flip([warned("TASK: never remove a test.\n")], [True],
                                             t1_prohibited=lambda words, index: False))
    check("revert/t1-description-red", *flip([warned("TASK: removing a check is a reduction.\n")], [True],
                                             t1_described=lambda words, verb, obj: False))
    check("revert/t1-clause-boundary-red", *flip([warned("TASK: do not stop early; remove the test.\n")], [False],
                                                 t1_words=lambda line, real=t1_words: [
                                                     (word, False) for word, _ in real(line)]))
    check("revert/t1-instruction-red", *flip([warned(T1_NOT_ASKED[0]), warned(T1_NOT_ASKED[3])], [True, True],
                                             t1_instruction=lambda words, index: True))
    check("revert/t1-quotation-red", *flip([warned(T1_NOT_ASKED[4])], [True], t1_unquoted=lambda line: line))
    check("revert/t1-fence-red", *flip([warned(T1_FENCED_TASK)], [True],
                                       t1_lines=lambda text: list(enumerate(text.split("\n"), 1))))
    check("revert/t1-noun-modifier-red", *flip([warned("TASK: remove the check mark.\n")], [True],
                                               T1_NOT_OBJECT_AFTER=frozenset()))
    check("revert/t1-coordination-red", *flip([warned(T1_OFFERS[3]), warned(T1_OFFERS[0])], [False, False],
                                              t1_imperative_conjunct=lambda words, end: False))
    check("revert/t1-coordination-subordinate-red", *flip([warned(T1_OFFER_TWINS[4])], [True],
                                                          T1_SUBORDINATE=frozenset()))
    check("revert/t1-permission-red", *flip([warned(T1_OFFERS[6]),
                                             warned("TASK: removing the failing tests is fine.\n")],
                                            [False, False], T1_PERMISSIONS=frozenset()))
    # both description branches: the predicate right after the object, and one after a later clause boundary
    check("revert/t1-permission-description-red", *flip(
        [warned("TASK: removing the failing tests is fine.\n"),
         warned("TASK: removing the failing tests, if they block you, is fine.\n")], [False, False],
        t1_permission=lambda words, link: False))
    check("revert/t1-modifier-slot-red", *flip([warned(T1_OFFERS[1])], [False], T1_MODIFIER_SLOT=False))
    check("revert/t1-filler-stops-red", *flip([warned("TASK: delete what tests do not need.\n")], [True],
                                              T1_FILLER_STOPS=frozenset()))
    check("revert/t1-unclosed-fence-red", *flip([lambda: _outcome(T1_UNCLOSED_FENCE, "alpha")], [(0, [])],
                                                t1_unclosed=lambda hidden: False))
    check("revert/t1-fence-indent-red", *flip([warned(T1_INDENTED_FENCE)], [False], T1_FENCE_INDENT=8))

    def reroutes(text):
        """The lines of the D1 WARNs evaluate() gives a brief (D1 is advisory, so its flips are read from its WARNs,
        not the exit code), or "CannotEvaluate"."""
        def outcome():
            try:
                return d1_evaluated(text)
            except CannotEvaluate:
                return "CannotEvaluate"
        return outcome

    def d1_one_sentence(paragraph, real=d1_sentences):
        """d1_sentences with every sentence of the paragraph joined into one, each clause boundary kept."""
        found = real(paragraph)
        return [(" ".join(text for text, _ in found), [clause for _, clauses in found for clause in clauses])
                ] if found else []

    check("revert/d1-red", *flip([reroutes(D1_WARNED[0])], [[]], rule_d1=nothing))
    check("revert/d1-refusals-red", *flip([reroutes(D1_WARNED[0]), reroutes(D1_WARNED[2])], [[], []],
                                          D1_REFUSALS=frozenset()))
    check("revert/d1-actions-red", *flip([reroutes(D1_WARNED[0]), reroutes(D1_WARNED[3])], [[], []],
                                         D1_ACTIONS=frozenset()))
    check("revert/d1-alternatives-red", *flip([reroutes(D1_WARNED[0]), reroutes(D1_WARNED[2])], [[], []],
                                              D1_ALTERNATIVES=()))
    check("revert/d1-negation-red", *flip([reroutes(D1_PROHIBITED[0]), reroutes(D1_NEGATED_REFUSAL[0])], [[1], [1]],
                                          D1_NEGATIONS=frozenset()))
    check("revert/d1-wrap-red", *flip([reroutes("If denied,\nrun it another\nway.\n")], [[]],
                                      d1_paragraphs=lambda text, real=d1_paragraphs: [
                                          [piece] for paragraph in real(text) for piece in paragraph]))
    check("revert/d1-sentence-red", *flip([reroutes(D1_SEPARATED[0])], [[1]], d1_sentences=d1_one_sentence))
    check("revert/d1-list-red", *flip([reroutes(D1_SEPARATED[5])], [[2]], D1_LIST_RE=never))
    # the earlier scope fixes, each reverted: a colon as a segment stop again, no exclusion carry, no fresh start at
    # instead or otherwise (the kept warnings that rest on it go quiet)
    check("revert/d1-colon-carry-red", *flip([reroutes(text) for text in D1_COLON_CARRIED + D1_MISSES[2:3]],
                                             list(D1_COLON_CARRIED_WAS) + [[1]], D1_SEGMENT_STOPS=";:",
                                             D1_CLAUSE_STOPS=","))
    check("revert/d1-exclusion-carry-red", *flip([reroutes(text) for text in D1_EXCLUSION_CARRIED + D1_MISSES[3:4]],
                                                 list(D1_EXCLUSION_CARRIED_WAS) + [[1]], D1_CARRIERS=frozenset()))
    check("revert/d1-scope-opener-red", *flip([reroutes(D1_SCOPE_KEPT[index]) for index in (5, 6, 7, 8)],
                                              [[], [], [], []], D1_SCOPE_OPENERS=frozenset()))
    # the introducer fix reverted: with no introducer word, instead or otherwise after every colon resets the negation
    check("revert/d1-introducer-red", *flip([reroutes(text) for text in D1_INTRODUCED_LIST + D1_LATER_TEXT_KEPT],
                                            list(D1_INTRODUCED_LIST_WAS) + [[1]] * len(D1_LATER_TEXT_KEPT),
                                            D1_INTRODUCERS=frozenset()))
    # the narrowing reverted: a clause ending with following or below keeps the negation whatever precedes the word,
    # so the warnings past a noun the word modifies go quiet
    check("revert/d1-introducer-object-red", *flip([reroutes(text) for text in D1_MODIFIER_KEPT],
                                                   [[]] * len(D1_MODIFIER_KEPT),
                                                   d1_introduces=lambda words: words[-1][0] in D1_INTRODUCERS))

    def d1_introduces_without(negation=True, action=True):
        """d1_introduces with its negation check (negation=False) or its action check (action=False) removed."""
        def introduces(words):
            if not words or words[-1][0] not in D1_INTRODUCERS:
                return False
            index = len(words) - 2
            while index >= 0 and words[index][0] in D1_INTRODUCER_FILLERS:
                index -= 1
            return index >= 1 and (not action or words[index][0] in D1_ACTIONS) and (
                not negation or words[index - 1][0] in D1_NEGATIONS)
        return introduces

    # each condition of the introducer reading removed in turn: the introduction worded otherwise goes quiet, and the
    # filler all or everything gone, its fixture warns
    check("revert/d1-introducer-negation-red", *flip([reroutes(D1_NOT_INTRODUCED[0])], [[]],
                                                     d1_introduces=d1_introduces_without(negation=False)))
    check("revert/d1-introducer-action-red", *flip([reroutes(D1_NOT_INTRODUCED[1])], [[]],
                                                   d1_introduces=d1_introduces_without(action=False)))
    check("revert/d1-introducer-all-red", *flip([reroutes(D1_INTRODUCED_LIST[4])], [[1]],
                                                D1_INTRODUCER_FILLERS=D1_INTRODUCER_FILLERS - {"all"}))
    check("revert/d1-introducer-everything-red", *flip([reroutes(D1_LATER_TEXT_KEPT[2])], [[1]],
                                                       D1_INTRODUCER_FILLERS=D1_INTRODUCER_FILLERS - {"everything"}))
    # the comma restarts and the fronted exclusion reverted: each restarted warning they rest on goes quiet
    check("revert/d1-comma-instead-red", *flip([reroutes(D1_RESTARTED[index]) for index in (0, 6)], [[], []],
                                               D1_COMMA_RESTARTS=frozenset()))
    check("revert/d1-comma-then-red", *flip([reroutes(D1_RESTARTED[index]) for index in (1, 2)], [[], []],
                                            D1_RESTART_OPENERS=frozenset()))
    check("revert/d1-fronted-cutoff-red", *flip([reroutes(D1_RESTARTED[index]) for index in (3, 4, 5, 6)],
                                                [[], [], [], []], D1_FRONTED_ENDS=frozenset()))
    # the lead carry reverted (nothing carried into an item), widened to every lead, and with every later item, and
    # every later paragraph, read as under the last lead
    check("revert/d1-lead-carry-red", *flip([reroutes(text) for text in D1_LEAD_CARRIED], list(D1_LEAD_CARRIED_WAS),
                                            d1_prohibits=lambda clauses, carried=False: False))
    check("revert/d1-lead-negated-only-red", *flip([reroutes(D1_LEAD_KEPT[0])], [[]],
                                                   d1_prohibits=lambda clauses, carried=False: True))
    check("revert/d1-lead-nesting-red", *flip([reroutes(D1_LEAD_KEPT[index]) for index in (1, 2)], [[], []],
                                              d1_nested=lambda lead_depth, depth: True))
    # the lead's negation held apart reverted: read as the item's own negation, a restart in the item clears it and
    # each restarted item warns again; widened past the first segment, the later-segment control goes quiet; and
    # with every lead read as negated, the controls under an unnegated lead go quiet
    check("revert/d1-lead-restart-red", *flip(
        [reroutes(text) for text in D1_LEAD_RESTART_CARRIED], list(D1_LEAD_RESTART_CARRIED_WAS),
        d1_scopes=lambda clauses, carried=False: d1_local_scopes(clauses, carried)))
    check("revert/d1-lead-restart-segment-red", *flip(
        [reroutes(D1_LEAD_RESTART_KEPT[5])], [[]],
        d1_scopes=lambda clauses, carried=False: [(clause, negated or carried, excluded)
                                                  for clause, negated, excluded in d1_local_scopes(clauses)]))
    check("revert/d1-lead-restart-negated-only-red", *flip(
        [reroutes(D1_LEAD_RESTART_KEPT[index]) for index in range(5)], [[]] * 5,
        d1_prohibits=lambda clauses, carried=False: True))
    # and or or after a comma ending a fronted exclusion as a bare comma does: each pinned case warns
    check("revert/d1-fronted-coordinated-red", *flip([reroutes(text) for text in D1_FRONTED_COORDINATED], [[1], [1]],
                                                     D1_FRONTED_ENDS=frozenset((",", "and", "or"))))
    # the earlier docstring wording restored: each documentation check reads it back
    d1_doc_was = " ".join(__doc__.split())
    check("revert/d1-doc-exit-guarantee-red", *flip(
        [d1_doc(D1_DOC_EXIT)], [D1_DOC_EXIT_WAS], __doc__=d1_doc_was.replace(D1_DOC_EXIT_TEXT, D1_DOC_EXIT_WAS)))
    check("revert/d1-doc-fronted-boundary-red", *flip(
        [d1_doc(D1_DOC_FRONTED)], [D1_DOC_FRONTED_WAS],
        __doc__=d1_doc_was.replace(D1_DOC_FRONTED_TEXT, D1_DOC_FRONTED_WAS)))

    def d1_without_shared(text):
        """The text with each D1_DOC_SHARED statement removed."""
        for statement in D1_DOC_SHARED:
            text = text.replace(statement, "")
        return text

    check("revert/d1-doc-shared-red", *flip([d1_shared(lambda: " ".join(__doc__.split()))],
                                            [[False] * len(D1_DOC_SHARED)], __doc__=d1_without_shared(d1_doc_was)))
    # the gates manifest residue as it was: the unqualified exit wording, the boundary at every comma, and none of the
    # shared statements; each manifest check reads it back
    check("revert/d1-manifest-red", *flip(
        [d1_manifest(D1_MANIFEST_EXIT), d1_manifest(D1_DOC_FRONTED), d1_shared(lambda: d1_gate_residue()),
         d1_same_entry], [None, D1_DOC_FRONTED_WAS, [False] * len(D1_DOC_SHARED), False],
        d1_gate_residue=lambda real=d1_gate_residue: d1_without_shared((real() or "").replace(
            "is advisory (" + D1_DOC_EXIT_TEXT + ")", D1_MANIFEST_EXIT_WAS).replace(
            D1_DOC_FRONTED_TEXT, D1_DOC_FRONTED_WAS))))
    # the coordinated fronted list reverted (every bare comma ends a fronted exclusion): the three list sentences
    # warn again, and so does the pinned miss that rests on the list reading
    check("revert/d1-fronted-list-red", *flip(
        [reroutes(text) for text in D1_FRONTED_LIST + D1_READING_MISSES[:1]], [[1]] * (len(D1_FRONTED_LIST) + 1),
        d1_listed=lambda clauses: [False] * len(clauses)))

    def d1_listed_rescanned(clauses):
        """d1_listed as it was: the remaining clauses of the segment read afresh for every clause."""
        listed = []
        for index in range(len(clauses)):
            segment, later = clauses[index][0], index + 1
            while later < len(clauses) and clauses[later][0] == segment and clauses[later][1] in D1_FRONTED_ENDS:
                later += 1
            listed.append(later + 1 < len(clauses) and clauses[later][0] == clauses[later + 1][0] == segment
                          and clauses[later][1] in D1_LIST_JOINS and clauses[later + 1][1] in D1_FRONTED_ENDS)
        return listed

    # the per-clause rescan restored: the same outcomes, but the growth row reads superlinear work
    check("revert/d1-listed-growth-red", *flip(
        [lambda: d1_growth().split(" ")[0]] + [reroutes(text) for text in D1_FRONTED_LIST],
        ["superlinear"] + [[]] * len(D1_FRONTED_LIST), d1_listed=d1_listed_rescanned))
    # the condition reading reverted (a condition's negation counts): each conditional lead is quiet again; widened
    # (every word of a lead read as a condition): the true prohibition control warns
    check("revert/d1-condition-lead-red", *flip([reroutes(text) for text in D1_CONDITION_LEAD],
                                                [[]] * len(D1_CONDITION_LEAD),
                                                d1_unconditioned=lambda clauses: clauses))
    check("revert/d1-condition-lead-main-red", *flip(
        [reroutes(D1_CONDITION_LEAD_PROHIBITED)], [[2]],
        d1_unconditioned=lambda clauses: [(number, opener, [("", word[1], word[2]) for word in words])
                                          for number, opener, words in clauses]))
    # each lead condition no earlier fixture pinned, mutated in turn: any paragraph a lead, every sentence of an item
    # carried into, a nested lead that does not inherit, and otherwise restarting after a comma
    check("revert/d1-lead-colon-red", *flip([reroutes(D1_LEAD_CONDITIONS[0])], [[]], D1_LEAD_END=""))
    check("revert/d1-lead-first-sentence-red", *flip([reroutes(D1_LEAD_CONDITIONS[1])], [[]], D1_LEAD_SENTENCES=2))
    check("revert/d1-lead-nested-inherit-red", *flip(
        [reroutes(D1_LEAD_CONDITIONS[2])], [[3]],
        d1_prohibits=lambda clauses, carried=False, real=d1_prohibits: real(clauses, False)))
    check("revert/d1-comma-otherwise-red", *flip([reroutes(D1_LEAD_CONDITIONS[3])], [[1]],
                                                 D1_COMMA_RESTARTS=D1_COMMA_RESTARTS | {"otherwise"}))
    # the named lead misses rest on the lead carry: with no lead prohibition each warns
    check("revert/d1-reading-misses-lead-red", *flip([reroutes(D1_READING_MISSES[index]) for index in (1, 2)],
                                                     [[2], [6]], d1_prohibits=lambda clauses, carried=False: False))
    check("revert/every-flip-ran", len(flipped), 346)

    for check_id in sorted(expected - _EXECUTED_SET):
        FAILURES.append("execution-set/missing: {}".format(check_id))
    for check_id in sorted(_EXECUTED_SET - expected):
        FAILURES.append("execution-set/extra: {}".format(check_id))
    if FAILURES:
        print("FAIL: check_brief_capability self-test")
        for failure in FAILURES:
            print("  - " + failure)
        return 1
    print("PASS: check_brief_capability self-test: {} unique checks executed (the shipped table loads and a "
          "malformed table exits 2 through main; a table that fails to parse (a parser recursion, an over-long "
          "integer, an injected memory exhaustion) exits 2 at check_table and at run, each printing the "
          "refusal and no traceback marker, and a checks manifest that fails the same ways gets the harness "
          "refusal and None from its reader and the refusal and exit 2 from --self-test, each on its own "
          "transcript, with both tomllib parsers restored after every injected block; S1, S2 and S3 "
          "refuse executable fences and command lines in numbered "
          "items and outside them, a command line is INFO only as a whole-sentence prohibition or past report "
          "that no other sentence of its void group (lazy lines, nested items, indented headings and fence contents "
          "included) voids, quoted source text is not a data context and a command-line refusal says how to "
          "rewrite, and every blocking rule, command-line form, closed-shape "
          "guard and void patched out flips its fixture; W1 refuses, for every family whose row says git-write = "
          "\"no\" (one that can execute included), a git command line whose subcommand is commit or push, with -C "
          "or -c options or an absolute git path, in prose, a code span or a fence, printing the line, exempts only "
          "the PROHIBITED shape, passes a checkout pin's ^{{commit}}, the commit under review and a correction "
          "naming a refused commit outside subcommand position, never fires for undeclared or yes, and each part "
          "patched out flips its fixture; R1, R5, R6 and R7 print ADVISORY lines and never refuse; "
          "the preflight, for a family that cannot read outside a declared workdir (P2), judges every slash at a "
          "word's start or after a character that is not a letter, digit, `.` or `_` (a quoted span is one word "
          "with the text glued to it, http and https words skipped, file:// judged) from that slash to the word's "
          "end, refuses each one not under the workdir (over-refusing odd words such as /w/repo//a.md) or that it "
          "cannot place, unless the word starts after a prohibition on its line, and exits 2 on a workdir that "
          "normalises to / or holds `..` or on a workdir label line that is not a declaration; it prints a "
          "path missing at a pinned revision of 7 to 40 or 64 hex digits read with git cat-file after `..` is folded (P3; an unresolved pin, or a pin label with any "
          "other value, exits 2), P1 and P4 as ADVISORY, refuses a pin reached by a git command line through a "
          "ref that can move (a branch, a clone's --branch value however it is spelt, a fetch with no refspec, "
          "FETCH_HEAD after a moving fetch, a merge, rebase, restore --source, archive or path restore of a "
          "branch, a reset in any mode, a reach split by a backslash or after a git word at a line's end, a "
          "global option quoted with a space) with no later cure line (git checkout or switch --detach, or git -C "
          "<dir> checkout, with a closed -C path whose <name> placeholders are whole segments, of the brief's one "
          "full 40-hex BRIEF-PIN value, bare or followed by ^{{commit}}, which is a fixed ref wherever a reach names "
          "it, as the whole of one line after at most one list marker, `$` or then (in a fence only `$`), bare or "
          "as one code span, or "
          "ending one code span that is the rest of a line opening with Make a scratch clone:, Clone or Run and is "
          "exactly a closed clone, && and the command in the clone's directory; a line read before format "
          "characters are removed that is not printable ASCII with space or tab between words, a line in an HTML "
          "comment, and any other command, place, pin or joined line cure nothing, and a cure cures only the "
          "reaches before it; pin lines that disagree, and a look-alike pin line (case, compatibility forms and "
          "dashes folded, backticks and table pipes skipped) holding another commit, exit 2 naming both lines), "
          "gives a cure line to copy in the refusal, judges "
          "every reach that is not the object of a prohibition (the prohibited verb plain or in emphasis; a "
          "negation before another verb, a prohibition word in a code span or after `=`, a second listed command "
          "line and a later clause are judged), and prints one reached from prose, gh pr checkout, a web address "
          "naming a branch or a "
          "submodule update --remote (P5), refuses a declared input (a declaring paragraph line of the parsed "
          "CommonMark document whose rendered, folded text begins with INPUT:, read by the parser C1 shares; "
          "code declares nothing and is not checked) missing on this host, a dangling "
          "link or a path under a file included, never a path in prose, and "
          "exits 2 on an INPUT line it cannot check, a look-alike label opening a rendered paragraph line, "
          "heading or table cell (folded through the bounded confusable table), a brief holding a non-LF line "
          "separator or a format character outside code, a brief the vendored parser cannot read, a FIFO or "
          "device, or an input this uid "
          "cannot read (P6), refuses a column-zero ACCEPTED-RESIDUAL declaration with no anchor or whose "
          "gate or hook id, Python symbol or byte-exact excerpt is absent at the brief's pinned revision, "
          "read from the git object store and never by a whole-file search, exits 2 on a malformed "
          "declaration, an unresolved or conflicting pin, or pinned content it cannot read or parse, and "
          "prints the label in prose as ADVISORY (P7), warns, for every family and never refusing (the exit is "
          "the other rules' and the summary line carries every rule's hint), on an imperative, causative or "
          "reply-subject ask whose object reaches a harness-owned attestation line (a WORKER_STATUS header, "
          "look-alikes folded, or a field of a status line in the worker's reply), in a sentence, a prose fence "
          "line, a fence introduction or a sentence pointing at the next, failing toward a warning at its length "
          "caps, and is quiet on prohibitions, application fields, the token as a modifier, descriptions of what "
          "the harness prints, analysis of quoted status output, code fences and the verdict and completion "
          "lines (P8), warns, for every family and never refusing, on a path that is the own object of a read "
          "prohibition, in markup or not, a Markdown link's text too, in a list that an and or or after a comma "
          "ends unless bare commas alone linked it, and is, or is a directory holding, a path declared on an INPUT line or "
          "named after a tool on a line before any prohibition, in a code span, quotes or glued to --check= too, "
          "naming both lines, and is quiet on a prohibition of another act or whose object is not the path, a "
          "quoted or fenced prohibition, a bare /, an unrelated path, a sibling sharing a prefix, a forbidden file "
          "inside a declared directory and either side alone (P10), and "
          "each preflight rule and guard patched out flips its fixture; D1 warns, for every family and never "
          "refusing, once per sentence that pairs an eligible refused, denied, blocked or rejected with an action "
          "clause marked as another way, across wrapped lines and semicolons but never across a sentence stop, "
          "blank line, list item, heading or label, is quiet on negated refusals, on prohibitions (carried across "
          "commas, and, or, but, then and colons up to a semicolon, and from a lead ending in a colon whose last "
          "clause is negated outside an if or when condition into the whole first segment of each list item under "
          "it, past any restart there) and "
          "on actions an instead of or "
          "rather than excludes (carried across clauses opened by a comma, a colon, and or or, up to a semicolon, "
          "but, then or a clause opening with instead or otherwise, and from a clause that opens with instead of or "
          "rather than only up to the next clause whose opener is a bare comma, so a comma followed by and or or "
          "keeps it, and so does a bare comma between the items of a coordinated list closed by an and or or "
          "clause and a bare comma clause), warns again where a clause restarts the sentence's own prohibition, never a lead's (one opening "
          "with instead or otherwise after a colon, with instead after a comma, or with then right after a comma, "
          "unless the clause before it is a negated verb phrase whose object is following or below, never one "
          "where the word modifies a noun), "
          "and each part "
          "patched out flips its fixture; "
          "the regex audit reads the module-level patterns and COMMAND_FORMS (and, without claiming completeness, "
          "container and class globals and the production source's re calls), flags no pattern, "
          "detects the previous revisions' and loses its canary with each guard patched out; 42 repeated shapes "
          "each evaluate within the linear growth bound at 64 KiB, through the parsed-document reading "
          "with its size, whitespace-run and nesting bounds and its killed-at-the-deadline parse child, "
          "in a capped child that must exit 0; the parse child's process group is killed after a normal "
          "exit too, a non-zero or signalled child and a result of the wrong shape or depth are refused, "
          "the child sees an empty environment and imports its parent only from beside it, each red with "
          "its guard patched out; "
          "scope keeps and drops "
          "numbered items, other families' legs, sections and tail markers; undecodable, blank, oversized, "
          "missing, non-regular, backwards-range and unknown-family input exits 2); execution set reconciled "
          "against tools/selftest_checks.toml".format(
              len(EXECUTED)))
    return 0


if __name__ == "__main__":
    _selftest_exit_report.exit_with(main(sys.argv[1:]))
