#!/usr/bin/env python3
"""Stop hook: block a turn whose timestamp claims or "Session elapsed" footer disagree with the clock.

THREAT MODEL. An ACCIDENTAL-DRIFT discipline guard: it catches the model composing times instead of reading
the clock and presenting them in its NORMAL status format. It is NOT an adversarial boundary: an evasion that
needs deliberately unusual presentation (an unusual zone, a code span, a quote line, a schedule word placed
before the time) is a disclosed residual, not a defect. It fails OPEN on malformed input.

Motivated by an assistant composing console stamps and "Session elapsed HH:MM" footers from its own sense of
time instead of reading the clock, drifting up to 4h40m ahead (timestamp-from-clock;
claims-rest-on-observation). Companion of clock-inject.py, which feeds the real clock into context; this hook
is the check.

TIMESTAMP CLAIM. Anywhere in assistant prose, bracketed or not:
    YYYY-MM-DD[T or space]HH:MM(:SS(.f{1,9})?)? ZONE
ZONE is required: Z (attached or after one space); a numeric offset +HH, +HHMM, or +HH:MM, or with -,
attached or after one space; or, after one space, UTC, GMT, or a letter abbreviation of 2 to 6 capitals.
Z, UTC, and GMT are UTC; an offset is applied as written; a letter abbreviation counts when it is the
process local zone's abbreviation at that wall time (both DST readings are tried; if both match, the earlier
instant is taken), else when it is EST or EDT and is the abbreviation that LOCAL_ZONE (America/Toronto, the
zone of clock-inject.py's CLOCK and CONSOLE PREFIX lines) in the system zone database gives that wall time,
whatever the process zone (TZ), never a fixed offset: both folds of a repeated hour are tried (the earlier
instant is taken), and a wall time in the skipped hour has none. The process zone's reading comes first, so
a process zone whose own abbreviation at that wall time is EST or EDT (TZ=EST-10, say) keeps its reading and
LOCAL_ZONE is not consulted: there the CONSOLE PREFIX stamp is read in the process zone, not in Toronto
(test_process_zone_reading_keeps_precedence). When zoneinfo or that zone entry is missing, or any error
comes from building or using it (a corrupt, truncated or unreadable zone file), LOCAL_ZONE
counts for nothing and only the process zone does, exactly as without it. A time with no zone, or with an
abbreviation that counts for neither, is not a claim in prose (it is ignored). The zone grammar and the
scheduling keyword list are duplicated verbatim in future-stamp-write.py (python3 -I forbids a sibling
import); a self-test asserts they are identical.
EXEMPTIONS, the complete list (each scope is detailed below): (a) EXEMPT TEXT (fenced code, blockquote lines,
inline code spans) for every rule; (b) the scheduling keyword exemption of EXEMPT TEXT, for AHEAD only and
only for a claim that is NOT a status stamp; (c) BEHIND is checked only for the bracketed HEADER stamp
(rule 2), so an unbracketed first status stamp, later status stamps and mid-line claims are never checked for
BEHIND; (d) a claim that cannot be converted fails open (rule 2); (e) only the LAST elapsed footer is
checked, and only with a known lease start (rule 3); (f) the message selection, block cap, lock and fail-open
allows of WHICH MESSAGES and RESIDUAL COVERAGE. There is no other. NOT ADOPTED from the alternate copy (a
separate release copy of these hooks), because each let through a stamp or footer that this hook blocked
before: its scheduling-table column exemption, its `due:`, `scheduled` and `certificate rotation` suffix
exemption for a line-leading stamp, its past-event
header (launched, released, deployed, occurred) exemption from BEHIND, and its footer-prose (total, across,
workers, timeout, limit) exemption; nor its twelve extra scheduling keywords (revisit, "retry after", window,
"embargo lifts", follow-up, "returns on", "starts at", run_at, rerun, "check back", "moved to", resets),
which widen (b): "the window opens T", a mid-line future time this hook blocks, would pass. NOT ADOPTED from
the session copy (an open maintainer decision): its
block, as UNVERIFIABLE, of a line-leading status stamp whose letter zone abbreviation it cannot convert (a
wrong Toronto label such as EDT in November included); here such a stamp fails open as (d) says.

EXEMPT TEXT. Lines inside a matched fenced code block (``` or ~~~, closed by a fence of the same character
at least as long; an UNCLOSED fence is not code, so its lines are checked), blockquote lines (starting `>`
after optional whitespace), and inline code spans (a backtick run closed by the next run of the same length
on the same line; an unclosed run opens nothing). For the AHEAD rule only, a NON-leading claim is also exempt
when a scheduling keyword CLOSELY precedes it: the keyword ends at most SCHED_GAP_TOKENS (3) word tokens
before the claim (a word token holds a letter or digit, so `:`, `[`, or `**` do not count), as in "next run
at T", "due T", "deadline: T", "scheduled for T", "until T", "not before T", "by T", "valid through T".
Keywords (case-insensitive, whole words; see below): due, deadline, expir, until, next, scheduled, not before,
not-before, eta, planned, "target date", "target:", `by ` with its trailing space, and (the
validity words) through and valid. Each matches as a WHOLE word, optionally plural ("validated",
"throughput", "duet", or "etag" exempt nothing), except the stem `expir`, which also covers expires, expiry,
and expiration. A keyword never exempts a line-leading status stamp, a keyword AFTER a
claim does not exempt it, and a keyword further back does not.

RULES, against the message's reference time REF:
  1. AHEAD: every timestamp claim outside exempt text must be no more than 1 minute after REF, except the
     message's HEADER stamp (see 2), which CLAIMS the current time and must not be after REF at all: a stamp
     read from the clock and truncated to its precision never is, so one rounded up or composed ahead is
     refused while it is still later than REF (one whose minute REF has already reached, after a long
     generation, passes), and the block reason then says "truncate to the minute; never round up". A HEADER
     stamp whose letter abbreviation cannot be matched to the local zone is not checked (see 2), but a Stop
     that passes with no violation says so in a non-blocking "not checked" note instead of passing silently
     (an allow that carries a cap, fail-open, or busy warning shows that warning instead, one line per Stop).
  2. BEHIND: a STATUS STAMP is a claim that is the first token of its line (after optional whitespace, `*` or
     `_` emphasis, `[`, and one list bullet `-`, `+`, `*`, or `N.`/`N)` followed by whitespace), outside code
     and blockquotes. The message's HEADER stamp, its FIRST status stamp, CLAIMS the current time only when it
     is in the bracketed console form (a `[` immediately before the stamp, as in `[2026-09-23 13:45:02 EDT]`);
     such a header must be no more than 10 minutes before REF (30 minutes for the final message, which can be
     long in generation). An unbracketed first status stamp is a historical date, never checked for BEHIND
     ("2020-01-01T00:00Z service launched" is truthful history). Later status stamps
     (a bulleted history list under the header) are not checked for BEHIND. Every status stamp is checked for
     AHEAD whatever keywords its line carries. Quoted history mid-line is never checked for BEHIND. A claim
     that cannot be converted (an invalid date such as 2020-02-30, or a letter abbreviation that is not the local
     zone at that wall time) cannot be evaluated and FAILS OPEN, status stamp or not; a HEADER stamp
     on a valid date with such an abbreviation is named in the "not checked" note of rule 1.
  3. ELAPSED FOOTER: the LAST elapsed footer in the message that lies outside fenced code, blockquote lines,
     and inline code spans is checked, wherever it sits (a completion marker, a `---`, or a quote line after
     it does not displace it). Two forms are footers, and the last occurrence of EITHER form wins: "Session
     elapsed HH:MM", case-insensitive, with up to eight spaces, tabs, `*`, `_`, `:`, `-`, or en or em dash
     characters between the words and before the number; and the parenthetical "(session: Xh Ym)", also
     "(session: Xh)" or "(session: Ym)", case-insensitive, 1 to 4 digits per number, optional spaces or tabs
     after the colon, between the parts, and before the `)`, and nothing else inside the parentheses. Its
     tolerance is ASYMMETRIC like the stamps' (fabrication runs ahead): it must be no more than 2 minutes
     AHEAD of (REF - lease start), and no more than 10 minutes BEHIND it (30 minutes for the final message,
     the same long-generation allowance as its status stamp); with no known lease start it is not checked.
     Earlier occurrences (a corrected value earlier on the same line, a worker footer quoted above) are
     ignored.
Every check is per claim in its own try, in integer microseconds (no datetime bound can overflow); a failure
on one claim or entry is skipped and never discards violations already found. Each line is scanned once
(the status prefix and keyword positions are computed once per line; a literal is converted once per
message), so the check is linear in the message.

REF. For a transcript entry, its own recorded `timestamp` (UTC; a naive value is read as UTC); an entry
without a parseable timestamp is skipped, never compared against now. For the payload's
last_assistant_message: the timestamp of the last collected transcript assistant entry when its text matches
(that entry is then not checked twice), else now.

WHICH MESSAGES. The transcript is read backwards; assistant entries (not isMeta, not isSidechain) are
collected until the most recent genuine user message or the RECOVERY BOUNDARY, whichever is later, plus the
last_assistant_message. Recovery boundary: a private per-session state file records OFFSET, the byte offset
just past the last COMPLETE transcript record evaluated (a trailing record with no newline yet that does not
parse is unfinished, and OFFSET never passes it, so it is evaluated once complete), with a SHA-256 of up to
256 bytes before OFFSET. The next Stop (with stop_hook_active or not) evaluates only records starting at or
after OFFSET. Only a Stop that holds the state lock in a usable private state directory writes the file
(see BLOCK CAP); such a Stop writes it when it finds a violation (a block, or a capped or fail-open
allow), and on a pass when the loaded state records an OFFSET past 0, a pending entry, a nonzero counter
or a reset or unknown marker, or could not be read (the pass repairs it), when the state is absent under an
explicit stop_hook_active true, and, when none of those holds, on an observed new turn (the counter-only
seed: counter 0 and OFFSET 0; see BLOCK CAP). A seed state (OFFSET 0, no pending entry, counter 0, no
marker) does not count: a clean pass over it that is not an observed new turn (an explicit true, for
example) writes nothing, so OFFSET stays 0. LATE-ARRIVAL EXCEPTION: at a block, when the blocked final message is NOT yet in the transcript,
its SHA-256 is recorded as pending (at most MAX_PENDING, 8, the OLDEST hash evicted when a ninth is
stored); a later record with that text is skipped ONCE (the pending entry is consumed) because it arrived
after OFFSET only through transcript lag. Only a Stop that actually BLOCKS records an entry: a capped or
fail-open ALLOW stores none, nor does a block that turns into a fail-open allow because its save did not
raise the stored counter (the warning names the violation; the arrival is checked like any other record
when a later Stop of the SAME turn reads it, still under the cap, and is never checked when a new genuine
user message follows it before a Stop reads it). The block's save RESERVES its raised counter but stores
no entry; main() then writes the block decision to stdout while the evaluation still holds the state lock
(a Stop with no transcript_path, or one that could not take the lock, holds none, and it saves no state and
so stores no entry), and the entry is
COMMITTED only when that write succeeded locally (print and flush raised nothing), so a refusal whose
write failed stores none and its arrival is checked like the allows' above. A successful local write is
not proof that the host received the line. While that write BLOCKS (a stdout whose reader has stalled),
the lock stays held, so every other Stop of the same transcript is allowed UNCHECKED with the busy warning
(see evaluate()). RESIDUAL: a hook killed between that write and the commit
stores no entry for a refusal it did write, so that arrival is checked once more (refused again within
the cap, the strict direction). So the entries never outnumber the refusals written to stdout.
Consumption is by
COUNT, not position: each pending entry
excuses exactly ONE matching record, the entries are consumed by the EARLIEST matching records of the
scan in order, and every matching record beyond the count of entries is checked. A final read from the
transcript within the count consumes an entry and is excused as that entry's late arrival. A SUPPLIED
current final is checked like any other final (the platform states this text is the message ending the
turn NOW, so a re-submission is never passed over), and it spends an entry, unexcused, only when it also
matches the last collected transcript record and the entries outnumber the earlier matching records of
the scan; supplied before its arrival it spends none, and a refusal of it records a further entry for
the arrival still owed. No entry a scan consumed is saved back, so a repeat beyond
the recorded refusals is never excused, the final record included. Pending entries are dropped at any new genuine user message and
when the transcript is reset (shorter than OFFSET, or the bytes before OFFSET changed), which also discards
OFFSET and is RECORDED in the state (see BLOCK CAP). A blocked final message already in the transcript creates no exception. The boundary is never
inferred from message text. State dir: $XDG_RUNTIME_DIR/clock-truth when XDG_RUNTIME_DIR is absolute, else
/dev/shm/clock-truth-<euid>, created 0700 and used only when it is a real directory owned by this user with
no group or other permission bits; each transcript has its own SUBDIRECTORY there, named by the
SHA-256 of transcript_path plus `.d`, created 0700 and opened no-follow relative to the state dir, held to the
same private-directory test, and holding the one state file `state`, opened no-follow and
written via an exclusive temp file and an atomic rename. ABSENT state (a usable dir with no file for this
transcript) means the whole turn is evaluated. UNAVAILABLE state (the dir or the transcript's subdirectory
cannot be created or is not private; the file cannot be opened, is not a regular own-uid file, cannot be
read, or is malformed) and
UNPERSISTABLE state (the boundary could not be written at a block) mean the boundary is unknown: only the
FINAL message (last_assistant_message, else the last collected transcript assistant entry) is checked, never
older messages, because re-checking already-reported messages would re-block every Stop and wedge the actor.
(At an unpersistable save the older messages were already checked; their violations can no longer block,
but they are still counted in the final message's refusal (`+N more`) or in the warning of the allow
(`N UNRESOLVED`), each line naming only its first violation (the final message's, when it has one), so a
violation detected there is never dropped in silence. A transcript read that fails part-way is not
covered: no boundary can be persisted, and the older violations that read found are dropped with no
warning, a known gap.)
A pass by a Stop that holds the state lock rewrites an unreadable or malformed state file so it recovers;
this hook never repairs a state directory or subdirectory that is not private, and with no usable one it
writes nothing. State I/O never crashes.
STOP_HOOK_ACTIVE (the corrective loop after a block): violations only in messages older than the final one
never block; a bad FINAL message still blocks, and then older violations are reported with it. So a corrected
final message always passes.
BLOCK CAP (defence in depth against a loop the model cannot satisfy, for example a hook defect): when this
Stop would block and its stop_hook_active field is true OR ABSENT (an absent field is not read as a
new turn, so the cap binds on a host that omits the field; in an earlier version the cap ran only under an explicit true,
so such a host could be refused at every stop), the consecutive block cycles of this hook immediately
preceding it are the LARGER of two counts. (i) The hook's own recovery-state counter: the state
file (see WHICH MESSAGES) also records `blocks`, set to 1 by a block that starts a count, incremented
by each further block, kept at a capped allow AND at a pass that is not an observed new turn,
set to the cap at a fail-open allow and at such a pass whose counter was
unreadable (so the rest of that corrective loop stays capped), and reset to 0 ONLY by an observable new-turn
signal: a Stop whose stop_hook_active field is explicitly false (trusted as the platform's statement of a
new turn, so the cap does not hold against a host that sends false on a Stop that continues a refusal), or a
new genuine user message read past the boundary by a persisting Stop with a readable counter and no explicit
true (this hook registers only Stop, so the transcript is its UserPromptSubmit analogue; only past
a stored boundary that HELD, since a reset scan re-reads OLD user messages from the start, and a block on
such a new turn whose boundary save FAILS is unrecorded and fails open, since an unmoved boundary would
re-arm the signal at every Stop; only from a READABLE scan, an unreadable one keeping an unmoved
boundary too, and only while the state records NO earlier reset scan, since a resetting Stop saves its
re-scanned boundary, often 0, which the next Stop verifies trivially, so a truncation followed by a restore
would otherwise replay the OLD user message as new one Stop later; and only while the state
carries NO UNKNOWN-history marker (an earlier version allowed a new turn past a held non-trivial marker boundary,
but a repair cannot see a truncation that preceded the state fault, so its boundary can sit on truncated
content, and a staged restore of the old records, one per Stop, holds every boundary along the way; a
held boundary is never proof of new user content once the history is unknown). An allowed stop
alone never resets it. While stop_hook_active is true the counter NEVER decreases, whatever the transcript shows
and whatever the final message is: a transcript reset or rewrite, or a user-role entry
read as a genuine user message, resets the boundary and the late-arrival exception but never the counter,
and a clean pass inside the loop keeps it (in an earlier version a clean pass reset it, so alternating with ANOTHER Stop
hook that rejected the clean message, 1, 0, 1, 0, let this hook block every other Stop without limit); a
clean pass on an observed new turn saves the state even when none existed, so a corrective loop that ANOTHER
Stop hook starts after it finds an established count, not an absent state, and this hook's refusals inside
that loop are capped as usual; that seed records counter 0 with the boundary it loaded (offset 0, no
pending entry), never the scanned end, so the next Stop reads and checks the same messages, from offset 0, as
it would with no saved state, and only the counter differs (an established 0, not an absent state). That
difference can still refuse a message every earlier Stop passed: a clean explicit-true pass over the seed
writes nothing (see WHICH MESSAGES), so OFFSET stays 0 and a later Stop with no new genuine user message in
the transcript (the field omitted, or explicitly false, which restarts the count but still reads from OFFSET 0)
re-reads the seeding Stop's final message as an earlier message and refuses it past the 10-minute
tolerance, whereas with no state that explicit-true pass saves the scanned end with the counter at
BLOCK_CAP and the unknown marker below, and the later Stop never re-reads it (in this sequence a refusal
where no state passes; test_clean_true_pass_over_seed_keeps_offset_0; until an explicit false, a later
Stop in that no-state sequence that finds a violation gets a capped allow, allowed with the cap warning); where
the host omits the field, a NEW user-role entry read as a genuine user message can still restart the count,
and an externally deleted state file reads as an established 0 and erases the recorded reset history (the
count protections above need the explicit true, and even under it an earlier version read such a deletion as
CLEARED reset history; it is now recorded as the unknown marker below), each a disclosed residual, but a
transcript reset or rewrite
never restarts it, on the Stop that reads the reset or on any later Stop (a reset scan is not a
new-turn signal; the reset is RECORDED in the state, and from then on only an explicit false, never
transcript content, re-enables the transcript-derived new-turn signal; in an earlier version a truncation that saved a zero
boundary let the next Stop read the restored old user message as new, so a truncate-restore alternation
blocked at every Stop). Where the host omits the field, a recorded reset therefore suppresses every
transcript-derived new turn, a genuinely NEW user message included, until an explicit false: once the count
reaches the cap, the hook stays in CAPPED-ALLOW mode for the rest of that transcript (each violating Stop
is allowed with the cap warning, the fail-open direction), a disclosed residual of recording the reset.
An UNREADABLE state hides any recorded reset, so the history is UNKNOWN, never read as cleared
(read as False, it let the save-time repair re-arm restored old transcript bytes one Stop later, so a
failed state read followed by a restore restarted the count without new user input). Unknown
history is recorded as its own UNKNOWN marker in the state, a separate field so a state fault stays
distinguishable from an observed truncation, and an ABSENT state under an explicit true, already an unknown
count, is unknown HISTORY too, where an earlier version read the deletion as CLEARED history and erased a
recorded reset; a CLEAN Stop that discovers an absent state under an explicit true persists the marker too,
on the readable and the unreadable transcript branches alike, so the discovery survives to the
next Stop, and a clean Stop whose state READ failed persists it the same way, on both transcript branches
(in an earlier version, with the transcript unreadable and the field omitted or explicitly true, neither save
predicate held, so the one Stop that observed the fault wrote nothing and a later genuine user turn
restarted the count); on the READABLE transcript branch a Stop whose state read failed also re-reads the
state under the still-held lock BEFORE the messages are checked, and the pending reconciliation is ONE
invariant: the (boundary, pending list) pair advances only together, computed from ONE
transcript snapshot, a single rescan from the RECOVERED boundary that replaces the from-0 scan wholesale,
so a stored hash is consumed only by a record that lies after the stored boundary within that same
snapshot (a genuine user message there still invalidates them all), the pending entries are consumed by
COUNT at the earliest matching records of the scan in order, the final included, supplied or
transcript-read alike (a last_assistant_message matching the arrived record is re-checked and spends its
entry unexcused; a transcript-read final within the count is excused; every matching record beyond the
count is checked, so a repeat beyond the recorded refusals is never excused), and an arrival
appended between reads is either consumed AND covered by the saved boundary or neither (an earlier fix
reconciled against a SECOND scan while the FIRST scan and its boundary were kept, so a record BEFORE the
recovered boundary could consume a hash and a mid-fault arrival was consumed yet re-reported; the
follow-up fix before it merged the recovered hashes back after the consumption scan and resurrected
consumed or invalidated entries), all under the MAX_PENDING (8) eviction every save applies, the oldest
hash evicted when a ninth is stored. When the reconciliation cannot be performed the stored pair that
read back is kept EXACTLY as it was, never saved as an empty list: an unreadable or RESET rescan keeps
the stored (boundary, pending) pair untouched for the next readable Stop to resolve, at the disclosed
cost that such a faulting Stop records no NEW late hash of its own (its blocked final can be re-reported
once: at its late arrival, or, already in the transcript, when the next readable Stop re-reads it past
the held unmoved boundary); a state still unreadable at that re-read keeps the empty loaded list, so
EVERY stored pending entry can be lost and each late-arriving already-reported message those entries
excused can be re-reported once, the disclosed readable-branch residual (see RESIDUAL COVERAGE). The
marker FAILS CLOSED, exactly like the recorded reset: while either stands, no
transcript-derived user message is a new turn, at ANY offset, and ONLY an explicit-false Stop clears them
(an earlier version cleared the marker at a genuinely new user message past a held NON-trivial boundary, reasoning
that bytes past a boundary that held were appended after the repair; but the repair cannot see a truncation
that preceded the state fault, so its boundary can sit on truncated content, and a STAGED restore of the
old records, one record per Stop, holds every boundary along the way, so restored old content restarted the
count with no new user input and no fabricated records: a held boundary, trivial or not, is never proof
that user content is new once the history is unknown). The cost is disclosed: ONE transient state fault
CAN leave a host that omits the field in
capped-allow mode for the rest of that transcript, until an explicit false, the same residual a recorded
reset already carries (for such a host the trigger is the UNREADABLE read, the deletion trigger needing
the explicit true that host never sends, and a faulting Stop whose persistence is unavailable stores no
marker); a LATER deletion or prune of the state ends the capped-allow mode early, the next Stop without
an explicit true reading the absent state as an established 0, the disclosed deletion residual. A clean
explicit-false Stop SAVES whenever a reset or an unknown marker stands,
clearing it even at offset 0 and counter 0, where it previously wrote nothing and the flag stuck, and
even when BOTH the state and the transcript are unreadable; there it re-reads the
state under the lock and keeps a stored boundary and pending list that read back (every Stop of that
both-unreadable branch whose state read failed re-reads the same way, the clean faulting Stop above
included), so a transient
state-read fault does not overwrite them with 0 and an empty list, while a state still unreadable at the
re-read is cleared to boundary 0, whose one-time recheck can re-report an already-reported old message
once, a disclosed residual; the clear is DURABLE only as far as persistence allows: a Stop that finds the
lock held writes nothing, a Stop that cannot persist at all (locking unavailable, or no usable private
state directory) writes nothing, and a failed or SHORT write (save_state writes every byte of
the serialized state or fails, keeping the previous state) leaves the stored flag standing, the
conservative direction. An explicit-false Stop that read a TRUNCATED transcript clears the recorded reset
like any other (the field is the platform's own new-turn statement), so restoring the old content after
it can restart the count, once per restored old user record under a STAGED restore (each restarting Stop
records normally, so each restart is bounded at the cap), a disclosed residual. A v2 state written by
a version that predates the reset field carries none, and one predating the unknown field none of that, each read as False,
never True, so history lost before the upgrade can let restored old user messages restart the count, once
per restored old user record under a staged restore (each such Stop records normally, so each restart is
bounded at the cap), a disclosed residual in deliberate tension with the unknown-history rule: a missing
field marks every pre-upgrade state, not a per-transcript fault, and
reading it as unknown would put each upgraded transcript into the suppressed
mode at once. So within one continuous run of Stops that carries no new-turn signal this
hook blocks at most BLOCK_CAP times, for any interleaving of
other hooks' feedback, transcript contents, and clean or violating messages (the argument is at the counter
code in _evaluate()). That bound assumes the Stops for one transcript are SERIALIZED (two concurrent
evaluations, one loading the counter and saving it back after the other raised it, re-armed it every time),
so the whole load, evaluate, and save runs under an EXCLUSIVE, NON-BLOCKING lock. The lock is an
fcntl.flock on the private state DIRECTORY itself, opened once per evaluation (no-follow, O_DIRECTORY) and
required to be an own-uid directory with no group or other permission bits, and EVERY state-file read and
write of that evaluation is made relative to that same directory descriptor, so the lock and the data are
bound to one directory inode that no single-file unlink can replace (an earlier version locked a separate `.lock` file,
and deleting only that file mid-evaluation let a second evaluation lock a new inode and interleave, re-arming
the counter; there is no `.lock` file now). A directory removed or renamed away and recreated mid-evaluation
takes the first evaluation's save with it (into the orphaned directory, or nowhere), while the next Stop finds
the new directory's state ABSENT, which under stop_hook_active fails open. A Stop that finds the lock held by
another evaluation FAILS OPEN: it is allowed with its claims unchecked and a one-line warning, and it reads
and writes no state, so the counter is unchanged. A Stop that cannot lock for another reason (the directory
cannot be opened or is not private, no fcntl, or a failed flock) writes NO state, as for an unpersistable
state: only its final message can block, and under stop_hook_active nothing blocks (each violation fails open
with a warning), so the counter is unchanged. The locked directory is the transcript's OWN state
subdirectory (see WHICH MESSAGES), not the whole state dir, so only Stops of the SAME transcript contend
(an earlier per-user directory lock was held for a whole evaluation, which scans up to 64 MiB of transcript,
so every other session's Stop that overlapped it passed unchecked); the directory-inode binding above holds
for the subdirectory unchanged. PRUNING: a Stop that creates its transcript's subdirectory then, after
releasing its own lock, removes stale subdirectories so their number stays bounded: it lists the names in the
state dir (one directory read, no per-entry call), sorts the subdirectory-shaped ones, and examines at most
4096 of them in that sorted order, starting just after a persisted CURSOR name and wrapping around (a
prune without the cursor examined the first 4096 entries in directory order on every prune, so an eligible subdirectory listed
beyond them was never examined; the cursor makes successive prunes advance through the whole set), and removes
at most 32 subdirectories, each only when its name has the subdirectory
shape, it opens no-follow as a private own-uid directory, a NON-BLOCKING exclusive flock on it succeeds (so
one an evaluation holds is never touched), and, checked with that lock held, it has not been written for 7
days; its entries are unlinked relative to its descriptor and it is removed only while its name still refers
to the locked inode. The cursor is the file `prune-cursor` in the state dir (opened no-follow relative to the
state dir's descriptor, a regular own-uid file holding one subdirectory name; anything else reads as no
cursor, so the scan starts at the first name; it is WRITTEN only through an exclusively created
regular temporary file renamed over it, never by opening the existing entry, so a FIFO or other special file
planted there cannot block the Stop): it records the last name examined when a prune stops short of
the whole sorted set (the 4096-name window or the 32-removal batch), and it is removed once a prune has
examined every name. So successive prunes advance through the whole sorted set: a prune examines its whole
window unless 32 removals end it first, and the next prune resumes where it stopped, so every eligible
subdirectory is eventually examined and removed (a prune that removes fewer than 32 examines 4096 names, or
every name when there are fewer); the subdirectories that remain are those of transcripts evaluated in the last 7 days, those an evaluation held
locked when they were examined, and eligible ones the cursor has not reached yet, each reached by a later
prune (a prune runs only when a Stop creates a new transcript's subdirectory, so a backlog drains only as new
transcripts arrive). Two concurrent prunes can each write the cursor, the later write winning; a name either
skips is examined when the cursor next wraps round to it. The listing itself is bounded: a prune reads at
most 16385 entries of the state dir (PRUNE_ENTRIES + 1, unrelated names included), and when there are more it
removes nothing and leaves the dir untouched, so offline cleanup is then required; it does not stop silently:
the Stop that ran it adds the PRUNE NOTE, one line naming the state dir and the 16384-entry limit, to its
notes, written as that Stop's systemMessage only when the Stop writes no block and no earlier warning or note
(a Stop writes at most one stdout line, and the prune runs last), and every later prune repeats it while the
dir stays over the limit; and it reads at most 65
entries of a stale subdirectory (PRUNE_CHILDREN + 1), skipping one with more, which is never partially
deleted. The eventual-removal guarantee above holds only within these limits.
On each Stop that is not an observed new turn (stop_hook_active true or absent) the save also
re-reads the stored counter and never
writes a lower value, and a block whose write would not raise the stored counter fails open. It is written
even when the transcript is unreadable (the boundary is then kept as loaded). (ii) The transcript count: walking back at
most 8 MiB and 512 records from the transcript tail, each record that is this hook's own block feedback is a
cycle. ONLY a user-role entry whose first
text starts with the host's "Stop hook feedback" prefix AND carries this hook's block-reason prefix is such a
marker; a `system` record, a tool result, or any other shape is never one, whatever text it quotes. Duplicate
markers, adjacent or separated only by metadata (isMeta or isSidechain entries, tool results, other record
types), count once: only a non-isMeta, non-isSidechain assistant entry separates two cycles. Assistant
entries, tool results, isMeta and isSidechain entries, and other record types are passed over, and any other
user entry (a genuine user message, a notification) ends the run. Cycles must also be TIGHT: more than 10
assistant entries (each text, thinking, or tool-use entry counts, an isMeta one included, the conservative
direction) between the transcript end and the newest marker, or between two markers, ends the run there, so
a long stretch of ordinary work after old blocks resets the count while a short corrective continuation (a
few tool calls) does not. The transcript count is ESTABLISHED only when its walk ends at a genuine user
entry, at the start of the file, or at the cap; an unreadable transcript, a counting gap, or the record or
byte bound leaves it unestablished. At 3 or more the Stop is ALLOWED instead, with a warning that says the cap
was hit, counts the unresolved claims, and names the first (see MESSAGES). The own counter is the REQUIRED brake: whenever the counter is
unusable under stop_hook_active (no usable private state dir, no transcript_path to key it, a state file that
cannot be read, or a block that cannot be written to it), and equally on a Stop whose field is ABSENT when
it has a transcript_path (a new genuine user message read by such a Stop is
consumed as a new turn only when it was read by a READABLE scan past a boundary that held, with no reset
recorded in the state, no unknown marker standing at any boundary, and the block
it lets through saves its moved boundary, so a block whose save fails
takes this same fail-open, never a restarted count that blocks at every Stop; with neither the field nor a
transcript_path the Stop blocks normally,
since nothing could key a counter to bound it, a disclosed residual), the hook could not establish whether
it is looping,
so the Stop FAILS OPEN at once with a one-line warning counting the unresolved claims and naming the
first (see MESSAGES), WHATEVER the
transcript count says (the transcript count alone is never the only brake). An ABSENT state file in a usable
private dir is an established count of 0 only OUTSIDE the corrective loop. Under stop_hook_active it is an
UNKNOWN count: this hook writes the file at every block it makes and never deletes it while it is
in use (it prunes only a subdirectory unwritten for 7 days, see PRUNING), so a file
missing mid-loop was removed by something else (a tmp cleaner deleting it between Stops, or its directory
removed or replaced after the evaluation opened it) or pruned after 7 idle days,
and the Stop FAILS OPEN at once as for an unusable counter,
never restarting the count at 0; that closes the earlier residual in which such a deletion, or a transcript
reset or a synthetic user-role entry resetting the counter, let every corrective Stop block. The absence test needs the explicit true: where the host
omits the field an absent state still reads as an established count of 0 (otherwise the first Stop of every
transcript would fail open), so there an externally deleted state file restarts the count, a disclosed
residual. Each warning is delivered to the user as a top-level {"systemMessage": ...} on stdout (the
hooks reference's common JSON output field), ONE line (see MESSAGES); its detail
(the true UTC, elapsed, and the first violation in full) goes to ONE different diagnostic line on stderr, which
on exit 0 reaches only the host's debug log, so stderr is diagnostic logging, not a user-visible channel.

Elapsed resolution (same as clock-inject.py). Lease file = env AIQT_LEASE_FILE when set to a non-empty value
(a legacy spelling is accepted as a fallback, see _cfg); otherwise there is NO lease, elapsed is unknown, and
the footer is not checked. No lease is derived from the project directory or the cwd. Start (the lease code
is shared verbatim with clock-inject.py; a self-test
in each asserts the copies are identical): a lease FIELD line is `Name: value`, `**Name:** value`, or either
after a `-` or `*` list bullet, with optional surrounding whitespace. ONLY the FIRST Active-session field is
read. (a) A value <label>-YYYYMMDDTHHMMSSZ, where <label> is 1 to 32 characters of [A-Za-z0-9] (for example
`sess-` or `S88-`), gives that time (an impossible time is unknown, no fallback). (b) `none` (any case) or an
empty value is an INACTIVE lease: unknown, and neither Session-start-UTC nor the transcript is consulted. (c)
Any other value is an active id carrying no time (for example `sess-2026-09-23-opus55-r1`): the start is the
FIRST Session-start-UTC field (`YYYY-MM-DDTHH:MM:SSZ` or `YYYYMMDDTHHMMSSZ`) of the lease's header section,
the file up to the first markdown heading after the Active-session field. (d) Else the EARLIEST parseable
top-level `timestamp` among the complete records in the first 256 KiB of the payload's transcript_path (read
non-blocking, regular files only). (e) Else unknown. No Active-session field is unknown with no fallback. See
clock-inject.py for the full statement.

File reads. The lease and transcript are opened non-blocking and must be regular files (a FIFO or device is
treated as unreadable). The lease read is capped at 1 MiB. The transcript is read backwards in 64 KiB chunks,
at most 64 MiB, each record at most 4 MiB (a longer record is skipped unparsed); every scan is linear.

Contract: pass = no stdout, exit 0 (a pass that left a header stamp unchecked, rule 1, writes the "not checked"
note as top-level {"systemMessage": ...}, and a pass whose prune met the state-dir entry limit writes the
PRUNE NOTE the same way when it has no "not checked" note); block = top-level
{"decision": "block", "reason": ...} on stdout, exit 0 (the Claude Code hooks reference, Stop decision control, specifies top-level decision and reason for Stop);
capped or fail-open allow (see BLOCK CAP), or a busy Stop (see RESIDUAL COVERAGE) = top-level
{"systemMessage": ...} on stdout (the user-visible warning), exit 0. Every Stop writes at most ONE
stdout line, and a block or an allow with a warning then writes at most ONE stderr diagnostic line that
differs from the stdout text, as diagnostic logging only (on exit 0 the host sends stderr to its debug log);
see MESSAGES for the shapes and caps. Fail-OPEN silently on unparseable hook input or any internal error outside the per-claim
isolation, including an argument, stdin, or JSON error before the payload is evaluated: a DISCIPLINE guard,
not a security boundary. The payload is read as BYTES and parsed by json.loads, so its decoding does not
depend on the process locale. An error writing the output (a closed or full stdout) also fails open:
it is swallowed and the hook exits 0; if the stream cannot even be pointed at /dev/null, the hook ends
at once with os._exit(0), so no exit-time flush can fail it. Skipped entirely: a subordinate worker process,
detected as env AIQT_HOOKS_WORKER=1 (legacy spellings are also accepted, see _is_worker), and a payload
carrying agent_id (a subagent's stop). The worker skip writes one warning line to stderr (never to
stdout, so worker output is not distorted, and on exit 0 stderr reaches only the host's debug log, so the
skip is logged, not shown); that line is at most 100 characters. The one exception to exit 0 is an
interpreter older than Python 3.14 that can start the hook: the guard at the top of this file reads no input,
writes one line beginning `error: stamp-truth-stop.py requires Python 3.14 or newer` to stderr (a
best-effort write: the exit does not depend on it) and exits 1,
which the Stop event treats as a non-blocking error, so the stop goes ahead unchecked. These exits hold while
the hook's output (its diagnostic on stderr, and what it prints on stdout) can be written and flushed. A
failing output stream can change the exit status and can lose output, a decision included; a separate fix in
progress addresses this. It does not exit 2: on a
Stop exit 2 blocks the stop, and the guard runs before the BLOCK CAP, so this hook's own block cap would
never run (any limit the host itself applies is outside this hook). An older interpreter that cannot start
the hook never reaches the guard and fails with Python's own error first: one that predates the -I option
exits 2, which blocks the stop, and this hook's own block cap never runs; one that accepts -I but cannot
compile this file (Python 3.4 and 3.5 cannot: it uses f-strings) exits 1, a non-blocking error, so the stop
goes ahead unchecked, as with the guard; .preview/README.md (Installing a hook, step 4) describes those
cases.

MESSAGES. Every message is ONE physical line: no newline
and no carriage return. The block reason's CORE is never shortened and never dropped: BLOCK_PREFIX unchanged
(the recovery marker that block_cycles counts), then the FIRST violation in report order (the final message
first, in line order with its elapsed footer last, then earlier messages oldest first), whether it is a
timestamp, a status stamp, or an elapsed footer, as its literal WHOLE in a code span (never cut, no ellipsis;
a timestamp or status stamp VERBATIM; an elapsed-footer literal verbatim except that each internal whitespace
run is collapsed to one space, which keeps a padded footer to one short line), and its compact
offset (+Nm: N minutes AHEAD of the true value; +<1m: 30 s or less AHEAD, which only a header stamp can be,
never shown as "0 min"; -Nm: N minutes BEHIND), and for a footer also the true elapsed, as in
`Session elapsed 09:00` +333m, true 03:27; then "; +K more" (the other unresolved violations) whenever K > 0.
Then extras in this order, each added only while the whole line stays within a soft cap of MSG_CAP (200)
characters (an extra that does not fit is SKIPPED, never cut, and the later, shorter ones are still tried):
the remedy "; run `date`, `date -u`" (or "; run `date -u`" when only that fits); when a violation is a time
AHEAD of the clock, the future-fact hint "; a genuine future time: put it in a `code span` or after 'due'"
(or a shorter form), except that when the claim shown is a HEADER stamp AHEAD, "; truncate to the minute;
never round up" takes the hint's place (the header claims the current time, so no future-fact remedy applies
to it); when the true elapsed is known and an elapsed-footer violation is not the claim shown (it is behind
"+K more"), "; elapsed now HH:MM" (the true session elapsed, which `date` does not give, so the
footer can be corrected in the same cycle); and "; UTC now ...". A core longer than the soft cap
is sent whole, with no extras. Every systemMessage is one line: a capped or fail-open allow counts the
unresolved claims and names the first the same way, its literal whole; the busy note is fixed text; the "not
checked" note names the first unchecked header stamp, its literal whole, and counts any others; the PRUNE
NOTE names the state dir and the entry limit. stderr
gets at most ONE diagnostic line (the kind, the claim count, the true UTC, elapsed, and the first violation
in full, never cut), never a copy of the systemMessage. The true local time, the violations after the
first, and the full remedy text are not sent: the remedy's `date` reads the local time (convert a
local-zone stamp from it), the count says how many violations remain (a hidden footer's correction value is
the "elapsed now" extra when it fits), and the full remedy lives here. Every date-time with an explicit
zone in prose must not be ahead of when it was written; a [bracketed] stamp that starts the first status line
must also be recent, and never later than when it was written at all: truncate to the minute (or second),
never round up (an unbracketed leading date is history); the LAST elapsed footer outside code and quotes
must match the lease. A genuine FUTURE time mid-line (a deadline, an expiry, a planned run) is allowed only
when a schedule or validity word closely precedes it, ending at most three words before it (due,
deadline, expires, until, through, valid, next run at, scheduled for, not before, by, ...) or when it is in a
`code span`; a line-leading stamp is always
checked for being ahead. To quote the rejected value in a correction, put it in a `code span` or a `>` line,
or leave it out. Re-read the clock with `date` and `date -u` (never compose a time from memory or context),
then send a short corrected message with the correct stamp and, as its last footer, the correct elapsed
value. Messages before a block are not re-checked.

RESIDUAL COVERAGE. MISSES: a time without an explicit zone, a
12-hour or natural-language time, a compact sess- id, an epoch number, and a relative claim ("started 3
hours ago") are not checked; an unzoned local time is not a claim at all, so it is never compared as local
wall time or as UTC, and a fabricated unzoned local time passes (write the zone). A fabricated future time placed mid-line within three word tokens after a
scheduling keyword passes, including everyday prose such as "the next phase at T" or "fixed by Jeff at T"
(the line-leading status stamp is always checked); the validity words match as whole words like the others, so
only a whole word (or its plural) exempts: "validated" or "throughput" does not; "expir" alone is a stem. A fabricated stamp or footer inside a code fence, a `>`
quote line, or an inline code span passes. An unquoted worker footer pasted AFTER the real footer is the one
checked (quote worker output in a fence or a `>` line). A stale footer that lags true elapsed by up to the
BEHIND window (10 minutes, 30 for the final message) passes. FALSE POSITIVES: prose that happens to put the
words "session elapsed" before an HH:MM outside code, for example "the total session elapsed: 14:30 across
all workers", is read as the footer when it is the last such occurrence and blocks on a mismatch; remedy:
put it in a `code span` or a `>` line. Likewise any "(session: 30m)"-shaped parenthetical in prose (a
timeout, say) is read as the footer when it is the last footer-shaped occurrence; same remedy. A footer
written in any other shape (`(session 2h 5m)`, `(2h 5m session)`, `(session: 2h 5m, 1 compaction)`) is not
recognized and not checked. AHEAD applies to EVERY zoned claim
(that breadth is the drift catch), so a genuine FUTURE time mentioned mid-line without a scheduling
keyword closely before it (ending at most three words before it) blocks, for example "the eclipse occurs
2027-08-02T18:00Z" ("valid through 2027-..." passes, a keyword closely preceding it); remedy: precede it with a keyword ("expires 2027-...", "until 2027-...") or put it in a
`code span`. A correction that repeats the rejected future value in plain prose re-blocks; quote it in a
`code span` or a `>` line, or omit it. A genuinely scheduled time written as the FIRST token of a line blocks
(put a label such as "Next run:" before it). Only a BRACKETED first line-leading stamp claims the current
time: an unbracketed stale header ("2026-09-23 10:00 EDT starting phase 3") is read as history and is not
checked for BEHIND (a MISS; AHEAD still applies), while a BRACKETED historical stamp that is the message's
FIRST line-leading stamp (a bracketed history list with no header stamp above it) is read as the header and
blocks when older than the BEHIND tolerance (start the message with a current stamp, drop the brackets, or
move the time mid-line or into a blockquote); a stale header stamp placed below an earlier line-leading
history stamp is not checked for BEHIND. Under
stop_hook_active a fabricated stamp in an intermediate message of the corrective continuation (not the
final message) passes, as does any older message when the recovery state is unavailable or cannot be
written. Inline code-span detection is
per line and approximate (an unclosed backtick run hides later spans on that line, so their claims are
checked, failing toward checking). A letter abbreviation is trusted as local when it matches the process
zone's abbreviation, or is EST or EDT as LOCAL_ZONE gives it; a foreign zone sharing that abbreviation is not
distinguished, LOCAL_ZONE readings are only as right as the host's zone database, and a claim with a foreign
abbreviation or an invalid date is not checked anywhere, a line-leading status stamp included (it
fails open, so a fabricated `[2026-09-24 09:00 PDT]` header in an Eastern-zone process is a MISS, though a
pass then carries the non-blocking "not checked" note of rule 1; stamp in UTC or a numeric offset, or run
the hook under the TZ the stamps use). A header stamp read from ANOTHER clock that runs ahead of this host's
(a remote or container `date`) is refused while it is still later than REF, since the header gets no AHEAD
slack (a FALSE POSITIVE; put it in a `code span`); so is a correct header if the host ever dates a transcript
entry before a clock reading it contains, an ordering not yet checked against a live transcript.
Genuine-user detection is heuristic on entry shape and a fixed list of
notification prefixes. The recovery boundary lives in volatile per-user storage: it is lost on reboot (the
state is then absent and the whole current turn is evaluated once more). READABLE-BRANCH RESIDUAL:
on a Stop whose transcript is readable but whose state read failed, the stored pending
late-arrival hashes survive only through the re-read under the lock, reconciled against ONE rescan from
the recovered boundary (an unreadable or RESET rescan keeps the stored pair untouched instead, and such
a Stop records no NEW late hash of its own, so its blocked final can be re-reported once at its late
arrival); a state STILL unreadable at that re-read loses the pending ENTRIES, every one of them, so EACH
already-reported message they excused is re-reported once at its late arrival. Two OVERLAPPING Stops for one
transcript: the one that finds the lock held is allowed UNCHECKED with a warning (the fail-open
direction), so a violation in it passes. The window is one whole evaluation, which grows with the transcript
scanned: milliseconds on a short turn, but about 1.2 s on a 49 MiB turn and 1.6 s on a 63 MiB one, near the
64 MiB scan cap (measured on the development host). The lock is the transcript's own state
subdirectory, so only overlapping Stops of the SAME transcript contend (an earlier version locked the whole per-user
state directory, so a Stop of any other session of the same user overlapping that window was also allowed
unchecked). Per-transcript subdirectories are pruned only after 7 days unwritten (see PRUNING), so the state
of a transcript idle that long is gone: its next Stop finds it ABSENT (outside the corrective loop the whole
turn is evaluated; inside it the Stop fails open once). A state file that an earlier version of this hook left directly
in the state dir (a flat `<sha>` file, or the `.lock` file of the separate-lock-file version) is neither read nor removed by the per-transcript lock code
(volatile storage clears it at reboot), so a corrective loop running across the upgrade finds its state
ABSENT and fails open once. A same-uid process
that rewrites the state file directly while holding no lock, or swaps a state directory holding a lower count
into place, is outside the threat model (it can set the counter to any value anyway). Where flock is
unavailable (no fcntl, or a filesystem that refuses it), no state is ever written, so, as with an unpersistable state, only final messages are
checked and every violation on a Stop that is not an observed new turn (stop_hook_active true or absent)
is allowed with a warning. A record over 4 MiB and anything beyond
64 MiB back are not scanned. Only the host clock is authoritative, so a wrong host clock is enforced
faithfully. The elapsed check is only as right as the lease (a stale, wrong-clock, or another session's
lease yields a false block or a false pass; so does a stale Session-start-UTC value, trusted as written).
The transcript fallback measures from the transcript's FIRST entry, which for a resumed or continued
session, or a transcript older than the current lease, predates the lease: it OVERSTATES elapsed, so a
correct lease-relative footer can then read as BEHIND and block (remedy: record Session-start-UTC in the
lease, or a timed id); a transcript whose first 256 KiB holds no complete timestamped record leaves the
footer unchecked. Subagent output is not checked. BLOCK CAP: after 3
consecutive block cycles a still-wrong final message PASSES with only a warning (by design: an unsatisfiable
hook must not wedge the actor), and when the count cannot be established at all it PASSES at once with a
one-line warning (the fail-open direction: a possible loop is never risked for an unverifiable count). The
cap counts blocks per continuous run without a new-turn signal, not per violation: a corrected message that
passes here but is rejected by another Stop hook keeps the loop running, and a NEW violation later in that
same loop gets only the blocks the run has left, possibly none (then a capped allow with a warning), until a
Stop whose stop_hook_active field is explicitly false, or a new genuine user message read by a persisting
Stop from a readable scan past a boundary that held, with a readable counter, no reset recorded in the state,
no unknown-history marker standing, no explicit true, and a boundary save that succeeds, starts a new
count (a Stop whose field is
merely ABSENT does not; nor does one whose scan reset, failed to read, or follows a
recorded reset, an explicit false being the only signal that clears a recorded reset). The cap exists ONLY as defence in depth against a loop the model cannot
satisfy; it is not how a violation is normally resolved. The marker record shape (a user-role entry whose
text starts "Stop hook feedback" and carries this hook's block-reason prefix) is INFERRED from the host's
documented Stop feedback and has NOT been observed in a live transcript; if the host records Stop feedback in
any other shape (a `system` record, an isMeta-only record, a different prefix) the transcript count never
reaches the cap, and the cap then rests on the hook's own recovery-state counter alone. A feedback record beyond the 8 MiB or
512-record tail is not counted; an isMeta user entry between cycles does not end the run, while any other
user entry does; a corrective continuation longer than 10 assistant entries is not counted as a consecutive
cycle by the transcript count (the own recovery-state counter still counts it). The counter lives in the
same volatile per-user state as the boundary; with that state unusable (or absent under an explicit true),
a Stop that is not an observed new turn (stop_hook_active true or absent) is allowed
with a warning (fail open), so a violation in the corrective loop then goes
unenforced. Where the host omits the field an absent state reads as an established count of 0, which still
blocks below the cap. That includes a corrective loop this hook did not start (another Stop hook blocked) in a session
where this hook has never yet written its state for the transcript (the absence cannot be told
apart from a deletion, so it fails open rather than risk a loop). The capped
warning reaches
the user only through systemMessage, so its visibility depends on the host honouring that field; the stderr
diagnostic line is logging only (on exit 0 the host sends stderr to its debug log, not to the user).

Self-test: python3 -I -S -B stamp-truth-stop.py --self-test
Run beside its sibling hooks, the self-test also checks that the code shared verbatim with them is identical.
Run alone (a single-hook install), those sibling-parity checks are SKIPPED, not passed, each naming the absent
sibling; with env AIQT_HOOKS_REQUIRE_SIBLINGS=1 an absent sibling FAILS them instead (for a repository gate). A
sibling that is present but unreadable fails them either way.
"""

import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: stamp-truth-stop.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(1)

import bisect
import datetime
import hashlib
import json
import os
import re
import stat
import time

try:
    import fcntl
except ImportError:  # no flock on this platform: locking is unavailable, so every Stop fails open
    fcntl = None

UTC = datetime.timezone.utc
US = 1_000_000
MINUTE = 60 * US
AHEAD_US = 1 * MINUTE
BEHIND_US = 10 * MINUTE
FINAL_BEHIND_US = 30 * MINUTE
ELAPSED_AHEAD_US = 2 * MINUTE  # footer AHEAD tolerance; its BEHIND tolerance is the message's `behind`
LEASE_MAX_BYTES = 1 << 20
STATE_MAX_BYTES = 1 << 16
MAX_SCAN_BYTES = 64 << 20
MAX_RECORD_BYTES = 4 << 20
CHUNK = 1 << 16
TAIL_BYTES = 256
MAX_PENDING = 8
MAX_REPORTED = 20
BLOCK_PREFIX = "Clock-truth check (stamp-truth-stop hook) failed"
FEEDBACK_PREFIX = "Stop hook feedback"
MSG_CAP = 200  # soft cap: the block reason's extras are added only while its line stays within it; the core
# (prefix, the first claim whole, "; +K more") is never shortened to meet it (see MESSAGES)
# the block reason's remedy: re-read both clocks (`date` gives the local time for a local-zone stamp), or only
# the UTC one where that is all that fits (see MESSAGES)
REMEDY = ("; run `date`, `date -u`", "; run `date -u`")
# the block reason's hint when a violation is a time AHEAD of the clock: how a genuine future fact passes
HINT = ("; a genuine future time: put it in a `code span` or after 'due'", "; future time: `code span` or after 'due'")
# the block reason's hint in place of HINT when the claim shown is a header stamp AHEAD of the clock (see MESSAGES)
TRUNCATE = "; truncate to the minute; never round up"
BLOCK_CAP = 3  # consecutive prior block cycles after which a stop_hook_active Stop allows with a warning
CAP_SCAN_BYTES = 8 << 20
CAP_SCAN_RECORDS = 512
CAP_GAP_ASSISTANT = 10  # max assistant entries between counted cycles (and after the newest)
_EPOCH = datetime.datetime(1970, 1, 1)
_EPOCH_UTC = _EPOCH.replace(tzinfo=UTC)
_ONE_US = datetime.timedelta(microseconds=1)

# Duplicated verbatim in future-stamp-write.py; the self-test asserts the two copies are identical.
SCHED_KEYWORDS = ("due", "deadline", "expir", "until", "next", "scheduled", "not before", "not-before", "eta",
                  "planned", "target date", "target:", "by ", "through", "valid")
SCHED_GAP_TOKENS = 3
TIME_GRAMMAR = r"(?<!\d)(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.(\d{1,9}))?)?"
ZONE_GRAMMAR = r"(?:[ ]?(Z)|[ ]?([+-]\d{2}(?::?\d{2})?)|[ ](UTC|GMT|[A-Z]{2,6}))(?![A-Za-z0-9])"

# A keyword matches as a WHOLE word (an optional plural `s`, then no further letter or digit), so
# "validated", "throughput", "duet", or "etag" exempt nothing; only a listed STEM matches as a prefix ("expir"
# covers expires, expiry, expiration).
SCHED_STEMS = ("expir",)
_SCHED_RE = re.compile(r"(?<![a-z0-9])(?:" + "|".join(
    re.escape(k) + (r"[a-z]*" if k in SCHED_STEMS else r"(?:s(?![a-z0-9]))?(?![a-z0-9])" if k[-1].isalnum() else "")
    for k in SCHED_KEYWORDS) + ")", re.IGNORECASE)  # a keyword ending in a space or `:` already ends a word
_TOKEN_RE = re.compile(r"\S+")
_WORDCH_RE = re.compile(r"[A-Za-z0-9]")
_CLAIM_RE = re.compile(TIME_GRAMMAR + ZONE_GRAMMAR)
_BTICK_RE = re.compile(r"`+")
_SESS_RE = re.compile(r"[A-Za-z0-9]{1,32}-(\d{8}T\d{6}Z)")
_FOOT_RE = re.compile(r"(?<![A-Za-z0-9])session[ \t*_:\-\u2013\u2014]{1,8}elapsed[ \t*_:\-\u2013\u2014]{0,8}"
                      r"(\d{1,4}):([0-5]\d)(?!\d)", re.IGNORECASE)
# the parenthetical footer form: (session: Xh Ym), (session: Xh), or (session: Ym)
_SFOOT_RE = re.compile(r"\(session:[ \t]*(?:(\d{1,4})h(?:[ \t]*(\d{1,4})m)?|(\d{1,4})m)[ \t]*\)", re.IGNORECASE)
_FENCE_RE = re.compile(r"`{3,}|~{3,}")
_BULLET_RE = re.compile(r"(?:[-+*]|\d{1,9}[.)])(?=[ \t])")
_NOT_GENUINE_PREFIXES = ("<task-notification>", "<system-reminder>", "[SYSTEM NOTIFICATION",
                         "<local-command-", FEEDBACK_PREFIX, "<user-prompt-submit-hook>")


def _cfg(name, env=None):
    """AIQT_<name> primary; the legacy ORCH_<name> spelling is accepted as a fallback."""
    env = os.environ if env is None else env
    v = env.get("AIQT_" + name)
    return v if v is not None else env.get("ORCH_" + name)


def _is_worker(env=None):
    """True in a subordinate worker process: AIQT_HOOKS_WORKER=1. Kept identical across the three hooks
    (python3 -I forbids a sibling import)."""
    env = os.environ if env is None else env
    if env.get("AIQT_HOOKS_WORKER") == "1":
        return True
    return env.get("ORCH_WORKER") == "1" or "ORCH_VERIFY_OWNER" in env  # legacy spellings

def _sibling_or_skip(name, env=None):
    """Self-test helper, kept identical across the three hooks: the path of sibling hook `name` beside this file.
    A genuinely absent sibling (os.lstat raises FileNotFoundError, nothing broader) SKIPS the calling test with a
    message naming it, so a single-hook install self-tests clean; with env AIQT_HOOKS_REQUIRE_SIBLINGS=1 the
    absence FAILS the test instead, so a repository gate never skips parity silently. Any other error (an
    unreadable directory, say) propagates, and a sibling that exists but cannot be loaded fails when it is read,
    so only a genuine absence ever skips."""
    import unittest
    env = os.environ if env is None else env
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), name)
    try:
        os.lstat(path)
    except FileNotFoundError:
        if env.get("AIQT_HOOKS_REQUIRE_SIBLINGS") == "1":
            raise AssertionError(f"sibling hook {name} is absent ({path}) and AIQT_HOOKS_REQUIRE_SIBLINGS=1 "
                                 "requires it") from None
        raise unittest.SkipTest(f"sibling hook {name} is absent (a standalone install); set "
                                "AIQT_HOOKS_REQUIRE_SIBLINGS=1 to require it") from None
    return path


def _wall_clock_asserts(source, exempt=()):
    """Self-test helper, kept identical across the three hooks: [(function, line)] of every assertion in
    `source` whose operand is a TIME figure, so no test's verdict rests on a wall-clock bound, which depends on
    the host's speed. A time figure is a clock reading (time.time, perf_counter, monotonic, process_time,
    thread_time, clock_gettime, or an _ns variant; datetime.now, utcnow, or today), a result of a timing
    harness (run_timed, growth_in_child), a name assigned from one (a for target or unpacking included), or
    arithmetic, a comparison, a subscript, an attribute, min, max, abs, sum, int, float, round, or a method
    call on one; a quotient of two time figures is a dimensionless ratio and may be bounded. A tuple or list
    literal assigned to a tuple or list target is matched element by element, so only the names that receive
    a time figure are tainted, and a shape it cannot match (a starred element, a length mismatch) taints
    nothing, the not-flagging direction. A clock read through an alias
    counts too: a module alias (`import time as t`, `import datetime as d`), an imported one (`from time import
    X as Y`, or `*`; `from datetime import datetime as Y`), and an assigned one (a plain `name = time.X` or
    `name = X` of a clock or alias), each bound at module level or within the function. An assertion's operands
    are its leading positional arguments and every keyword argument but msg. Every assertion in the source is
    scanned, under its enclosing test_ function (else its innermost function); `exempt` names the hang-guard
    tests, whose bound on elapsed time is their point. Residual (disclosed): the taint is by name within one
    test_ function and its nested functions, so a time figure passed through a container mutation, a global, a
    call to another helper, or a harness this list does not name escapes the scan; so does one routed through
    an expression form the scan does not follow: an assignment expression (walrus) in an asserted operand, a
    dict literal, a container built by a comprehension or filled by a store into a subscript, or any other
    routing not listed above; so does the time figure in a starred or mismatched unpacking; a clock this list does not
    name (os.times, date.today, time.localtime or gmtime, a third-party clock, a file's mtime) escapes too, as
    does an alias bound any other way (an attribute, a tuple target, getattr, a module or class assigned to a
    name); a subprocess timeout is not an assertion and is not scanned."""
    import ast
    clocks = {"perf_counter", "perf_counter_ns", "monotonic", "monotonic_ns", "process_time", "process_time_ns",
              "thread_time", "thread_time_ns", "clock_gettime", "clock_gettime_ns", "run_timed", "growth_in_child"}
    stdclocks = {"time", "time_ns", "perf_counter", "perf_counter_ns", "monotonic", "monotonic_ns",
                 "process_time", "process_time_ns", "thread_time", "thread_time_ns", "clock_gettime",
                 "clock_gettime_ns"}
    dtclocks = ("now", "utcnow", "today")
    single = {"assertTrue", "assertFalse", "assertIsNone", "assertIsNotNone"}

    def dtclass(node, al):  # a reference to the datetime class: a class alias, or <datetime module>.datetime
        if isinstance(node, ast.Name):
            return node.id in al["dtclass"]
        return isinstance(node, ast.Attribute) and node.attr == "datetime" and \
            isinstance(node.value, ast.Name) and node.value.id in al["datetime"]

    def timed(node, names, al):
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name):
                if f.id in clocks or f.id in al["clock"]:
                    return True
                return f.id in ("min", "max", "abs", "sum", "int", "float", "round") and any(
                    timed(a, names, al) for a in node.args)
            if isinstance(f, ast.Attribute):
                if f.attr in ("time", "time_ns"):
                    return isinstance(f.value, ast.Name) and f.value.id in al["time"]
                if f.attr in dtclocks and dtclass(f.value, al):
                    return True
                return f.attr in clocks or timed(f.value, names, al)
            return False
        if isinstance(node, ast.Name):
            return node.id in names
        if isinstance(node, ast.BinOp):
            left, right = timed(node.left, names, al), timed(node.right, names, al)
            return left != right if isinstance(node.op, ast.Div) else left or right
        if isinstance(node, ast.Compare):
            return any(timed(x, names, al) for x in [node.left] + node.comparators)
        if isinstance(node, ast.BoolOp):
            return any(timed(x, names, al) for x in node.values)
        if isinstance(node, ast.UnaryOp):
            return timed(node.operand, names, al)
        if isinstance(node, (ast.Subscript, ast.Starred, ast.Attribute)):
            return timed(node.value, names, al)
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            return any(timed(e, names, al) for e in node.elts)
        if isinstance(node, ast.IfExp):
            return timed(node.body, names, al) or timed(node.orelse, names, al)
        return False

    def targets(node):
        if isinstance(node, ast.Name):
            yield node.id
        elif isinstance(node, (ast.Tuple, ast.List)):
            for e in node.elts:
                yield from targets(e)
        elif isinstance(node, ast.Starred):
            yield from targets(node.value)

    def split(target, value):  # an assignment's (target, value) pairs, a tuple or list literal matched in step
        if isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (ast.Tuple, ast.List)):
            if len(target.elts) == len(value.elts) and not any(
                    isinstance(e, ast.Starred) for e in target.elts + value.elts):
                for t, v in zip(target.elts, value.elts):
                    yield from split(t, v)
            return  # otherwise a shape it cannot match: nothing is tainted, the not-flagging direction
        yield target, value

    def aliases(node, al):  # the (kind, name) aliases node binds; kind: time, datetime (modules), dtclass, clock
        if isinstance(node, ast.Import):
            return [(a.name, a.asname or a.name) for a in node.names if a.name in ("time", "datetime")]
        if isinstance(node, ast.ImportFrom) and node.module == "time" and not node.level:
            bound = []
            for a in node.names:
                if a.name == "*":
                    bound += [("clock", c) for c in stdclocks]
                elif a.name in stdclocks:
                    bound.append(("clock", a.asname or a.name))
            return bound
        if isinstance(node, ast.ImportFrom) and node.module == "datetime" and not node.level:
            return [("dtclass", a.asname or "datetime") for a in node.names if a.name in ("datetime", "*")]
        if isinstance(node, ast.Assign) and (
                isinstance(node.value, ast.Name) and (node.value.id in clocks or node.value.id in al["clock"]) or
                isinstance(node.value, ast.Attribute) and node.value.attr in stdclocks and
                isinstance(node.value.value, ast.Name) and node.value.value.id in al["time"] or
                isinstance(node.value, ast.Attribute) and node.value.attr in dtclocks and
                dtclass(node.value.value, al)):
            return [("clock", t.id) for t in node.targets if isinstance(t, ast.Name)]
        return []

    tree, parent, cache = ast.parse(source), {}, {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parent[child] = node

    def scope(node):  # the enclosing test_ function, else the innermost function (None at module level)
        inner, up = None, parent.get(node)
        while up is not None:
            if isinstance(up, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if up.name.startswith("test_"):
                    return up
                inner = inner or up
            up = parent.get(up)
        return inner

    def bind(nodes, al):  # add the aliases nodes bind to al, to a fixed point; True if any was new
        grew, changed = False, True
        while changed:
            changed = False
            for node in nodes:
                for kind, name in aliases(node, al):
                    if name not in al[kind]:
                        al[kind].add(name)
                        grew = changed = True
        return grew

    binders = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom, ast.Assign))]
    top = {"time": {"time"}, "datetime": {"datetime"}, "dtclass": {"datetime"}, "clock": set()}
    bind([node for node in binders if scope(node) is None], top)

    def tainted(fn):  # (names, al): the time figures and aliases fn (nested functions included) binds
        if fn not in cache:
            names, al = set(), {kind: set(bound) for kind, bound in top.items()}
            nodes = list(ast.walk(fn))
            changed = True
            while changed:
                changed = bind(nodes, al)
                for node in nodes:
                    if isinstance(node, ast.Assign):
                        pairs = [pair for t in node.targets for pair in split(t, node.value)]
                    elif isinstance(node, (ast.AugAssign, ast.AnnAssign, ast.NamedExpr)) and \
                            node.value is not None:
                        pairs = [(node.target, node.value)]
                    elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
                        pairs = [(node.target, node.iter)]
                    elif isinstance(node, ast.withitem) and node.optional_vars is not None:
                        pairs = [(node.optional_vars, node.context_expr)]
                    else:
                        continue
                    for target, value in pairs:
                        new = set(targets(target)) - names if timed(value, names, al) else set()
                        if new:
                            names |= new
                            changed = True
            cache[fn] = names, al
        return cache[fn]

    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            operands = [node.test]
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and \
                node.func.attr.startswith("assert"):
            operands = node.args[:1] if node.func.attr in single else node.args[:2]
            operands = operands + [k.value for k in node.keywords if k.arg != "msg"]
        else:
            continue
        fn = scope(node)
        name = fn.name if fn is not None else "<module>"
        names, al = tainted(fn) if fn is not None else (set(), top)
        if name not in exempt and any(timed(x, names, al) for x in operands):
            found.append((name, node.lineno))
    return sorted(found, key=lambda item: item[1])


def _wall_clock_alias_fixtures():
    """Self-test data, kept identical across the three hooks: (bad, flagged, good) for _wall_clock_asserts.
    `bad` bounds a time figure read through each alias form, through keyword operands, and from each added
    clock (datetime.now, utcnow, today; clock_gettime), and every function it names in `flagged` must be
    flagged; `good` uses the same alias forms and clocks only for a hang-guard timeout, an assertion on a count,
    a msg keyword, a ratio, a datetime constructor, or a name that is an alias only in another function, and
    nothing in it may be flagged."""
    bad = ("import time as tm\nfrom time import perf_counter as clock\ntick = tm.monotonic_ns\n"
           "import datetime as dt\n"
           "def test_i(self):\n    t = clock()\n    self.assertLess(clock() - t, 0.5)\n"
           "def test_j(self):\n    my_time = time.time\n    t0 = my_time()\n    self.assertLess(my_time() - t0, 1)\n"
           "def test_k(self):\n    t0 = tm.time()\n    self.assertLessEqual(tm.time() - t0, 1)\n"
           "def test_l(self):\n    self.assertLess(tick() - start, 10)\n"
           "def test_m(self):\n    from time import process_time as cpu\n    c0 = cpu()\n"
           "    assert cpu() - c0 < 2\n"
           "def test_n(self):\n    c1 = clock\n    c2 = c1\n    self.assertGreater(1.0, c2() - base)\n"
           "def test_o(self):\n    from time import time\n    self.assertTrue(time() - t0 < 1)\n"
           "def test_p(self):\n    from time import *\n    self.assertLess(time_ns() - t0, 5)\n"
           "def test_q(self):\n    t = time.monotonic()\n    self.assertLess(a=time.monotonic()-t, b=0.5)\n"
           "def test_r(self):\n    self.assertTrue(expr=time.perf_counter() - t0 < 1, msg='slow')\n"
           "def test_s(self):\n    now = tm.perf_counter\n    elapsed = now() - t0\n"
           "    self.assertLessEqual(first=elapsed, second=2)\n"
           "def test_t(self):\n    pc = perf_counter\n    self.assertLess(pc() - t, 1)\n"
           "def test_ba(self):\n    t0 = datetime.datetime.now()\n"
           "    self.assertLess((datetime.datetime.now() - t0).total_seconds(), 2.0)\n"
           "def test_bb(self):\n    from datetime import datetime as DT\n    t0 = DT.utcnow()\n"
           "    self.assertLess((DT.utcnow() - t0).total_seconds(), 2)\n"
           "def test_bc(self):\n    stamp = dt.datetime.now\n    t0 = stamp()\n"
           "    self.assertLess((stamp() - t0).seconds, 2)\n"
           "def test_bd(self):\n    t0 = time.clock_gettime(time.CLOCK_MONOTONIC)\n"
           "    self.assertLess(time.clock_gettime(time.CLOCK_MONOTONIC) - t0, 1)\n"
           "def test_be(self):\n    from time import clock_gettime_ns as cg\n    t0 = cg(1)\n"
           "    assert cg(1) - t0 < 10\n"
           "def test_bf(self):\n    from datetime import *\n    self.assertLess((datetime.today() - t0).seconds, 5)\n"
           "def test_bj(self):\n    elapsed, n = clock() - t0, 3\n    self.assertLess(elapsed, 1)\n"
           "def test_bk(self):\n    t0 = time.monotonic()\n    e = int((time.monotonic() - t0) * 1000)\n"
           "    self.assertLess(e, 500)\n")
    flagged = ["test_i", "test_j", "test_k", "test_l", "test_m", "test_n", "test_o", "test_p", "test_q", "test_r",
               "test_s", "test_t", "test_ba", "test_bb", "test_bc", "test_bd", "test_be", "test_bf", "test_bj",
               "test_bk"]
    good = ("import time as tm\nfrom time import perf_counter as clock\ntick = tm.monotonic\n"
            "import datetime as dt\n"
            "def test_u(self):\n    deadline = clock() + HANG_TIMEOUT\n    out = run(timeout=deadline - clock())\n"
            "    proc.wait(timeout=tick() + 1)\n    self.assertEqual(len(out), 3)\n"
            "def test_v(self):\n    my_time = tm.time\n    proc.wait(timeout=my_time() + 30)\n"
            "    self.assertEqual(proc.returncode, 0, msg=my_time())\n"
            "def test_w(self):\n    from time import process_time as cpu\n    limit = cpu() + 5\n"
            "    calls = count_calls(limit)\n    self.assertEqual(first=calls, second=2, msg=cpu() - limit)\n"
            "def test_x(self):\n    from time import time\n    subprocess.run(cmd, timeout=time() + 5)\n"
            "    self.assertEqual(n_lines, 4)\n"
            "def test_y(self):\n    my_time = len\n    self.assertEqual(my_time([1, 2]), 2)\n"
            "def test_z(self):\n    a, b = clock(), clock()\n    self.assertLess(b / max(a, 1e-3), LIMIT)\n"
            "def test_bg(self):\n    stamp = dt.datetime.now(dt.timezone.utc)\n"
            "    self.assertEqual(len(render(stamp)), 17)\n    self.assertEqual(dt.time(12, 0).hour, 12)\n"
            "    self.assertEqual(datetime.date(2026, 9, 24).day, 24)\n"
            "def test_bh(self):\n    t0 = time.clock_gettime(time.CLOCK_MONOTONIC)\n"
            "    lines = run(timeout=HANG_TIMEOUT - (time.clock_gettime(time.CLOCK_MONOTONIC) - t0))\n"
            "    self.assertEqual(lines.count, 2)\n"
            "def test_bi(self):\n    started, count = clock(), 3\n    self.assertEqual(count, 3)\n"
            "    [(t1, n), m] = [(tick(), 4), 5]\n    self.assertEqual(n + m, 9)\n"
            "    first, *rest = clock(), 1, 2\n    self.assertEqual(rest, [1, 2])\n")
    return bad, flagged, good


# ---- lease / elapsed (kept identical to clock-inject.py; python3 -I forbids a sibling import) ----

def read_regular(path, limit):
    """Bytes (at most `limit`) of a REGULAR file, or None. Opened non-blocking so a FIFO cannot stall us."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOCTTY", 0) | getattr(os, "O_CLOEXEC", 0))
    except (OSError, TypeError, ValueError):
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        chunks, got = [], 0
        while got < limit:
            b = os.read(fd, min(1 << 16, limit - got))
            if not b:
                break
            chunks.append(b)
            got += len(b)
        return b"".join(chunks)
    except OSError:
        return None
    finally:
        os.close(fd)


def lease_file():
    """Return the configured lease file path (env AIQT_LEASE_FILE, see _cfg), or None when none is set."""
    env = _cfg("LEASE_FILE")
    if env:
        return env
    return None


_LEASE_FIELD_RE = re.compile(r"[ \t]*(?:[-*][ \t]+)?(\*\*)?(Active-session|Session-start-UTC):(?(1)\*\*)(.*)")
_START_VALUE_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z|\d{8}T\d{6}Z")
_HEADING_RE = re.compile(r"[ \t]{0,3}#{1,6}(?:[ \t]|$)")
TRANSCRIPT_PREFIX_BYTES = 256 << 10


def _utc_field(value):
    """Aware UTC datetime for a lease time value, YYYYMMDDTHHMMSSZ or YYYY-MM-DDTHH:MM:SSZ, else None."""
    if not isinstance(value, str) or not _START_VALUE_RE.fullmatch(value):
        return None
    try:
        return datetime.datetime.strptime(value.replace("-", "").replace(":", ""), "%Y%m%dT%H%M%SZ").replace(
            tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def transcript_start(path):
    """Earliest parseable top-level `timestamp` (UTC; a naive value is read as UTC) among the complete JSONL
    records in the first TRANSCRIPT_PREFIX_BYTES of a REGULAR transcript file, else None. Same read posture as
    the lease (non-blocking open, regular files only, bounded read). A record the bound may have cut is not
    parsed, and only a record holding the bytes `"timestamp"` is parsed at all."""
    if not isinstance(path, str) or not path:
        return None
    data = read_regular(path, TRANSCRIPT_PREFIX_BYTES)
    if not data:
        return None
    recs = data.split(b"\n")
    if len(data) >= TRANSCRIPT_PREFIX_BYTES:
        recs.pop()  # the last piece may be cut by the bound
    best = None
    for rec in recs:
        if b'"timestamp"' not in rec:
            continue
        try:
            entry = json.loads(rec)
            ts = entry.get("timestamp") if isinstance(entry, dict) else None
            if not isinstance(ts, str):
                continue
            dt = datetime.datetime.fromisoformat(ts.replace("Z", "+00:00"))
            dt = dt.replace(tzinfo=datetime.timezone.utc) if dt.tzinfo is None else dt.astimezone(
                datetime.timezone.utc)
        except (ValueError, TypeError, OverflowError, RecursionError):
            continue
        if best is None or dt < best:
            best = dt
    return best


def lease_start(path, transcript=None):
    """UTC session start, or None. Only the FIRST Active-session field (`Active-session:`, `**Active-session:**`,
    or either after a `-` or `*` bullet) is read. Precedence: (a) its id's time when the value is
    <label>-YYYYMMDDTHHMMSSZ; (b) when the id carries no time, the FIRST Session-start-UTC field (same forms)
    of the lease's header section (the file up to the first heading after the Active-session field); (c)
    else the earliest timestamp of `transcript`, when given; (d) else None. An inactive lease (`none`, any
    case, or an empty value), a well-formed id with an impossible time, no Active-session field, or an
    unreadable lease is None with no fallback."""
    if not path:
        return None
    data = read_regular(path, LEASE_MAX_BYTES)
    if data is None:
        return None
    active, start = False, None  # start: the text of the first Session-start-UTC value seen
    for line in data.decode("utf-8", "replace").splitlines():
        if active and _HEADING_RE.match(line):
            break  # the header section ends at the first heading after the Active-session field
        m = _LEASE_FIELD_RE.match(line)
        if not m:
            continue
        value = m.group(3).strip()
        if m.group(2) == "Session-start-UTC":
            if start is None:
                start = value
                if active:
                    break
            continue
        if active:
            continue  # only the FIRST Active-session field is read
        if not value or value.lower() == "none":
            return None  # inactive: no elapsed, and no fallback
        sess = _SESS_RE.fullmatch(value)
        if sess:
            return _utc_field(sess.group(1))
        active = True  # an active id that carries no time
        if start is not None:
            break
    if not active:
        return None
    got = _utc_field(start)
    return got if got is not None else transcript_start(transcript)


def fmt_elapsed_us(us):
    if us < 0:
        return None
    secs = us // US
    return f"{secs // 3600:02d}:{(secs % 3600) // 60:02d}"


# ---- time arithmetic (integer microseconds since the epoch) ----

def to_us(dt):
    """Epoch microseconds for an aware datetime (exact integer arithmetic, no overflow)."""
    return (dt - _EPOCH_UTC) // _ONE_US


def fmt_us(us):
    try:
        return (_EPOCH_UTC + datetime.timedelta(microseconds=us)).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (OverflowError, ValueError):
        return f"epoch{us // US:+d}s"


def _naive_us(y, mo, d, hh, mi, ss, us):
    return (datetime.datetime(y, mo, d, hh, mi, ss, us) - _EPOCH) // _ONE_US


def _local_us(y, mo, d, hh, mi, ss, abbr):
    """Epoch microseconds for a local wall time whose zone abbreviation is `abbr`, or None."""
    found = []
    for isdst in (0, 1):  # an explicit isdst makes mktime deterministic (no dependence on earlier calls)
        try:
            ts = time.mktime((y, mo, d, hh, mi, ss, 0, 0, isdst))
            lt = time.localtime(ts)
        except (OverflowError, ValueError, OSError):
            continue
        if (lt.tm_year, lt.tm_mon, lt.tm_mday, lt.tm_hour, lt.tm_min, lt.tm_sec) == (y, mo, d, hh, mi, ss) \
                and lt.tm_zone == abbr:
            found.append(int(ts))
    return min(found) * US if found else None


LOCAL_ZONE = "America/Toronto"  # the zone of clock-inject.py's CLOCK and CONSOLE PREFIX lines
LOCAL_ZONE_ABBRS = ("EST", "EDT")


def _zone():
    """LOCAL_ZONE from the system zone database, or None when zoneinfo or that entry is missing or cannot be
    loaded (a corrupt, truncated or unreadable zone file can raise any error, struct.error for a half-truncated
    one, not only ZoneInfoNotFoundError)."""
    try:
        import zoneinfo
        return zoneinfo.ZoneInfo(LOCAL_ZONE)
    except Exception:
        return None


def _zone_readings(y, mo, d, hh, mi, ss):
    """(abbreviation, epoch microseconds) for each fold of a LOCAL_ZONE wall time that the zone database maps
    back to the same wall time: two in the repeated hour, none in the skipped hour, else one. An invalid or
    unrepresentable wall time, and any error from the zone itself, give none, so LOCAL_ZONE acceptance is off
    and only the process zone counts, exactly as without LOCAL_ZONE."""
    zone = _zone()
    if zone is None:
        return []
    found = []
    try:
        for fold in (0, 1):
            wall = datetime.datetime(y, mo, d, hh, mi, ss, fold=fold, tzinfo=zone)
            back = wall.astimezone(UTC).astimezone(zone)
            if (back.year, back.month, back.day, back.hour, back.minute, back.second) == (y, mo, d, hh, mi, ss) \
                    and back.tzname() == wall.tzname():
                found.append((wall.tzname(), to_us(wall)))
    except Exception:
        return []
    return found


def _zone_us(y, mo, d, hh, mi, ss, abbr):
    """Epoch microseconds for a LOCAL_ZONE wall time whose abbreviation there is `abbr` (EST or EDT), or None."""
    if abbr not in LOCAL_ZONE_ABBRS:
        return None
    found = [us for name, us in _zone_readings(y, mo, d, hh, mi, ss) if name == abbr]
    return min(found) if found else None


def claim_us(m):
    """Epoch microseconds for a matched claim, or None (invalid fields, or an abbreviation that is neither the
    process zone's nor LOCAL_ZONE's EST or EDT then)."""
    try:
        y, mo, d, hh, mi = (int(m.group(i)) for i in range(1, 6))
        ss = int(m.group(6) or 0)
        us = int(((m.group(7) or "") + "000000")[:6])
        z, off, abbr = m.group(8), m.group(9), m.group(10)
        if z or abbr in ("UTC", "GMT"):
            return _naive_us(y, mo, d, hh, mi, ss, us)
        if off:
            digits = off[1:].replace(":", "")
            hours, mins = int(digits[:2]), int(digits[2:] or 0)
            if hours > 18 or mins > 59:
                return None
            base, delta = _naive_us(y, mo, d, hh, mi, ss, us), (hours * 3600 + mins * 60) * US
            return base - delta if off[0] == "+" else base + delta
        loc = _local_us(y, mo, d, hh, mi, ss, abbr)
        if loc is None:
            loc = _zone_us(y, mo, d, hh, mi, ss, abbr)
        return None if loc is None else loc + us
    except (ValueError, OverflowError, OSError, TypeError):
        return None


# ---- the contract ----

def _code_lines(lines):
    """Indexes of lines inside a MATCHED fenced code block (fence lines included); an unclosed fence is text."""
    code, open_i, fch, flen = set(), None, "", 0
    for i, ln in enumerate(lines):
        s = ln.strip(" \t")
        if open_i is None:
            m = _FENCE_RE.match(s)
            if m and not (s[0] == "`" and "`" in s[m.end():]):
                open_i, fch, flen = i, s[0], m.end()
        elif s and len(s) >= flen and s == fch * len(s):
            code.update(range(open_i, i + 1))
            open_i = None
    return code


def sched_exempter(line):
    """A predicate pos -> True when a scheduling keyword ends at most SCHED_GAP_TOKENS word tokens before
    position `pos` of `line` (a word token holds a letter or digit; punctuation-only tokens such as `:` or `[`,
    and the token containing `pos`, are not counted). Linear: keyword ends and tokens are found once per line.
    Duplicated verbatim in the sibling hook; the self-test asserts the two copies are identical."""
    ends = [k.end() for k in _SCHED_RE.finditer(line)]
    if not ends:
        return lambda pos: False
    toks = [(t.start(), t.end()) for t in _TOKEN_RE.finditer(line) if _WORDCH_RE.search(t.group())]
    starts, tends = [s for s, _ in toks], [e for _, e in toks]

    def exempt(pos):
        k = bisect.bisect_right(ends, pos) - 1
        if k < 0:
            return False
        between = bisect.bisect_right(tends, pos) - bisect.bisect_left(starts, ends[k])
        return between <= SCHED_GAP_TOKENS
    return exempt


def _lead_end(line):
    """Index where the permitted status-stamp prefix of `line` ends: whitespace, one bullet, then `*`, `_`,
    `[`, and whitespace. A claim starting exactly there is a line-leading status stamp."""
    i, n = 0, len(line)
    while i < n and line[i] in " \t":
        i += 1
    b = _BULLET_RE.match(line, i)
    if b:
        i = b.end()
    while i < n and line[i] in " \t*_[":
        i += 1
    return i


def _code_spans(line):
    """Sorted [start, end) inline code spans on one line: a backtick run closed by the next run of the same
    length (runs of other lengths inside are content); an unclosed run opens nothing. Linear."""
    spans, open_len, open_start = [], 0, 0
    for r in _BTICK_RE.finditer(line):
        n = r.end() - r.start()
        if not open_len:
            open_len, open_start = n, r.start()
        elif n == open_len:
            spans.append((open_start, r.end()))
            open_len = 0
    return spans


def _in_spans(spans, pos):
    k = bisect.bisect_right(spans, (pos, float("inf"))) - 1
    return k >= 0 and pos < spans[k][1]


def _minutes(off_us):
    mins = round(off_us / MINUTE)
    if off_us > 0 and mins == 0:
        # a header stamp 30 s or less ahead (round() takes an exact half to even, so 30 s gives 0 too): never
        # shown as "0 min BEHIND"
        return "<1 min AHEAD"
    return f"{abs(mins)} min {'AHEAD' if mins > 0 else 'BEHIND'}"


def _check_claim(m, status, sched, ref, behind, where, cache=None, header=None):
    """A violation string for one claim, or None. `status`: the claim is a line-leading status stamp.
    `sched`: a scheduling keyword ends at most SCHED_GAP_TOKENS word tokens before it (sched_exempter; never
    set for a status stamp). `header`: the claim
    is the message's HEADER stamp, its first line-leading stamp, the only one checked for BEHIND (None means
    the same as `status`). `cache` maps a literal to its converted value so a repeated literal is converted
    once."""
    header = status if header is None else header
    literal = m.group(0)
    if cache is not None and literal in cache:
        got = cache[literal]
    else:
        got = claim_us(m)
        if cache is not None:
            cache[literal] = got
    if got is None:
        # a claim that cannot be converted (an invalid date such as 2020-02-30, or a letter abbreviation
        # that is not the local zone at that wall time) cannot be evaluated, so it FAILS OPEN, status stamp or not
        return None
    diff = got - ref
    # the bracketed header CLAIMS the current time, so it gets no AHEAD slack: a stamp read from the clock and
    # truncated to its precision is never later than when the message was written; one rounded up or composed
    # ahead is refused only while it is still later than `ref`, so one whose minute `ref` has already reached
    # (a long generation) passes (other prose times keep AHEAD_US)
    if diff > (0 if header else AHEAD_US) and (status or not sched):
        return f"timestamp {literal} in {where}: {_minutes(diff)} of when it was written ({fmt_us(ref)})"
    if status and header and -diff > behind:
        return f"status stamp {literal} in {where}: {_minutes(diff)} of when it was written ({fmt_us(ref)})"
    return None


def _footer_minutes(m):
    """Claimed elapsed minutes of a footer match of either form (_FOOT_RE or _SFOOT_RE)."""
    if m.re is _FOOT_RE:
        return int(m.group(1)) * 60 + int(m.group(2))
    return int(m.group(1) or 0) * 60 + int(m.group(2) or m.group(3) or 0)


def _foreign_zone(m):
    """Whether a claim that could not be converted names a letter zone other than UTC or GMT on a valid date, so
    its zone could not be matched to this process's local zone at that wall time."""
    abbr = m.group(10)
    if not abbr or abbr in ("UTC", "GMT"):
        return False
    try:
        datetime.datetime(*(int(m.group(i)) for i in range(1, 6)), int(m.group(6) or 0))
    except (ValueError, OverflowError, TypeError):
        return False
    return True


def check_message(text, ref, start, where, behind, unchecked=None, heads=None):
    """Violation strings for one assistant message written at `ref` (epoch us); `start` is epoch us or None.
    `unchecked` (a list), when given, receives the literal of a HEADER stamp that was not checked because its
    letter zone could not be matched to the local zone; `heads` (a set), when given, receives the violation
    string of a HEADER stamp AHEAD of `ref`. The only exemptions are those of the module docstring's
    EXEMPTIONS list; no table column, suffix, past-event or footer-prose exemption applies."""
    bad, seen, cache = [], set(), {}
    lines = text.splitlines()
    code = _code_lines(lines)
    foot, foot_at = None, (-1, -1)  # the last elapsed footer (either form) outside code and quotes
    header_seen = False  # the first line-leading stamp (the header) is the only one checked for BEHIND
    for i, line in enumerate(lines):
        if i in code or line.lstrip().startswith(">"):
            continue
        spans = _code_spans(line) if "`" in line else []
        lead = exempt = None
        for m in _CLAIM_RE.finditer(line):
            try:
                if spans and _in_spans(spans, m.start()):
                    continue
                if lead is None:
                    lead = _lead_end(line)
                status = m.start() == lead
                # only a header in the bracketed console form CLAIMS the current time; an unbracketed
                # leading date (a history line such as "2020-01-01T00:00Z service launched") is never BEHIND
                header = status and not header_seen and line[m.start() - 1:m.start()] == "["
                header_seen = header_seen or status
                sched = False
                if not status:
                    if exempt is None:
                        exempt = sched_exempter(line)
                    sched = exempt(m.start())
                v = _check_claim(m, status, sched, ref, behind, where, cache, header)
                if header and unchecked is not None and cache.get(m.group(0), 0) is None and _foreign_zone(m):
                    unchecked.append(m.group(0))
                if header and v and heads is not None and _is_ahead(v):
                    heads.add(v)
            except Exception:
                continue  # isolate one claim
            if v and v not in seen:
                seen.add(v)
                bad.append(v)
        for rx in (_FOOT_RE, _SFOOT_RE):
            for m in rx.finditer(line):
                if not (spans and _in_spans(spans, m.start())) and (i, m.start()) > foot_at:
                    foot, foot_at = m, (i, m.start())
    if start is not None and foot is not None:
        true_el = ref - start
        try:
            off = _footer_minutes(foot) * MINUTE - true_el
            if true_el >= 0 and (off > ELAPSED_AHEAD_US or -off > behind):
                # each internal whitespace run collapsed to one space (documented in MESSAGES), so a
                # padded footer stays one short line
                bad.append(f"\"{' '.join(foot.group(0).split())}\" (last elapsed footer in {where}): true elapsed "
                           f"when written was {fmt_elapsed_us(true_el)} ({_minutes(off)})")
        except Exception:
            pass
    return bad


# ---- transcript ----

def _reverse_records(fd, size, floor=0):
    """Yield (start_offset, record) last-first for non-empty records starting at or after `floor`. Linear:
    pieces of a record are kept as a list and joined once; a record over MAX_RECORD_BYTES is not accumulated
    and yields None in place of its bytes."""
    pos, lower = size, max(floor, size - MAX_SCAN_BYTES, 0)
    tail, tail_len, over = [], 0, False
    while pos > lower:
        n = min(CHUNK, pos - lower)
        pos -= n
        chunk = os.pread(fd, n, pos)
        if len(chunk) != n:
            raise OSError("short read")
        j = n
        while True:
            k = chunk.rfind(b"\n", 0, j)
            piece = chunk[k + 1:j]
            if not over:
                tail.append(piece)
                tail_len += len(piece)
                if tail_len > MAX_RECORD_BYTES:
                    over, tail = True, []
            if k < 0:
                break
            if over:
                yield pos + k + 1, None
            elif tail_len:
                yield pos + k + 1, b"".join(reversed(tail))
            tail, tail_len, over, j = [], 0, False, k
    if pos == lower and (lower == 0 or lower == floor):
        if over:
            yield pos, None
        elif tail_len:
            yield pos, b"".join(reversed(tail))


def _entry_texts(content):
    if isinstance(content, str):
        return [content]
    out = []
    if isinstance(content, list):
        for blk in content:
            if isinstance(blk, dict) and blk.get("type") == "text" and isinstance(blk.get("text"), str):
                out.append(blk["text"])
    return out


def _content(entry):
    msg = entry.get("message")
    return msg.get("content") if isinstance(msg, dict) else None


def _has_tool_result(content):
    return isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result"
                                             for b in content)


def _is_genuine_user(entry):
    if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isSidechain"):
        return False
    content = _content(entry)
    if _has_tool_result(content):
        return False
    texts = _entry_texts(content)
    if not texts:
        return False
    return not texts[0].lstrip().startswith(_NOT_GENUINE_PREFIXES)


def _parse_ts(value):
    """Epoch us from a transcript timestamp; a naive value is UTC (the transcript format); else None."""
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return (dt - _EPOCH) // _ONE_US
        return (dt.replace(tzinfo=None) - _EPOCH) // _ONE_US - dt.utcoffset() // _ONE_US
    except (ValueError, OverflowError, TypeError):
        return None


def _tail_sha(fd, offset):
    """SHA-256 of up to TAIL_BYTES of the transcript just before `offset` (None at offset 0)."""
    if offset <= 0:
        return None
    n = min(TAIL_BYTES, offset)
    b = os.pread(fd, n, offset - n)
    if len(b) != n:
        raise OSError("short read")
    return hashlib.sha256(b).hexdigest()


def turn_messages(path, floor=0, floor_tail=None):
    """This turn's assistant text after byte offset `floor`, as a dict:
    msgs: [(text, written_at_us_or_None)] oldest first, after the later of the last genuine user message and
          `floor`;
    size: the transcript size, or None when it is unreadable or not a regular file;
    end:  the offset just past the last COMPLETE record (an unfinished trailing record, one with no newline
          yet that does not parse, is never passed, so it is read again once complete);
    tail: the SHA-256 of the bytes just before `end`;
    reset: True when `floor` was unusable (beyond the end, or the bytes before it changed), so the whole turn
          was read from the start;
    user: True when a genuine user message was met after the floor."""
    out = {"msgs": [], "size": None, "end": 0, "tail": None, "reset": False, "user": False}
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOCTTY", 0) | getattr(os, "O_CLOEXEC", 0))
    except (OSError, TypeError, ValueError):
        return out
    msgs = []
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return out
        size = st.st_size
        if floor and (floor > size or floor_tail is None or _tail_sha(fd, floor) != floor_tail):
            floor, out["reset"] = 0, True
        terminated = size == 0 or os.pread(fd, 1, size - 1) == b"\n"
        end, first = (size if terminated else floor), True
        for off, raw in _reverse_records(fd, size, floor):
            trailing, first = first and not terminated, False
            try:
                entry = json.loads(raw) if raw is not None else None
            except Exception:
                entry = None  # malformed or unfinished; isolated
            if trailing and isinstance(entry, dict):
                end = size  # a parseable record lacking only its newline is complete
            elif trailing:
                end = off  # unfinished: stop the boundary before it
            if not isinstance(entry, dict):
                continue
            try:
                if _is_genuine_user(entry):
                    out["user"] = True
                    break
                if entry.get("type") == "assistant" and not entry.get("isSidechain") and not entry.get("isMeta"):
                    texts = _entry_texts(_content(entry))
                    if texts:
                        msgs.append(("\n".join(texts), _parse_ts(entry.get("timestamp"))))
            except Exception:
                continue  # isolate a malformed entry
        out["size"], out["end"], out["tail"] = size, end, _tail_sha(fd, end)
    except OSError:
        out["size"] = None  # keep whatever was collected; no boundary can be trusted
    finally:
        os.close(fd)
    msgs.reverse()
    out["msgs"] = msgs
    return out


def _is_block_marker(entry):
    """True when a transcript record is this hook's own block feedback: ONLY a user-role entry whose first text
    starts with the host's Stop-feedback prefix (FEEDBACK_PREFIX) and carries BLOCK_PREFIX. Any other record
    type (a `system` record included) is never a marker, whatever it quotes: the fail-safe direction, since a
    missed marker only lets blocking continue. The shape is inferred from the host's documented Stop feedback,
    not observed live (see BLOCK CAP)."""
    if entry.get("type") != "user" or _has_tool_result(_content(entry)):
        return False
    msg = entry.get("message")
    if isinstance(msg, dict) and msg.get("role", "user") != "user":
        return False
    texts = _entry_texts(_content(entry))
    return bool(texts) and texts[0].lstrip().startswith(FEEDBACK_PREFIX) and any(BLOCK_PREFIX in t for t in texts)


def prior_block_cycles(path, cap=BLOCK_CAP):
    """How many consecutive block cycles of this hook immediately precede now, counted backwards from the end
    of the transcript and stopping at `cap`. Memory-free: no state, only this hook's own block-reason marker
    in the transcript tail (at most CAP_SCAN_BYTES and CAP_SCAN_RECORDS records). A cycle is one marker
    record (see _is_block_marker: user-role Stop feedback only, never a `system` record); duplicate markers
    count once unless a non-isMeta, non-isSidechain assistant entry separates them (an isMeta assistant entry
    does not separate cycles, as in turn_messages); assistant entries, tool results, isMeta and isSidechain
    entries, and other record types are passed over; any other user entry (a genuine user message, a
    notification) ends the run. Cycles are consecutive only when TIGHT: more than CAP_GAP_ASSISTANT assistant
    entries (an isMeta one included, the conservative direction) between the end of the transcript and the
    newest marker, or between two markers, ends the run there, so a long stretch of ordinary work after old
    blocks resets the count (a corrective continuation that runs a few tools still counts). Every rule errs
    toward UNDER-counting, which fails safe (blocking continues). 0 when the transcript is unreadable."""
    return block_cycles(path, cap)[0]


def block_cycles(path, cap=BLOCK_CAP):
    """(count, established) for prior_block_cycles. `established` is False when the count could not be
    established: the transcript is unreadable or not a regular file, the walk ended at a counting
    gap (more than CAP_GAP_ASSISTANT assistant entries) or at the record or byte bound before reaching `cap`, a
    genuine user entry, or the start of the file."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOCTTY", 0) | getattr(os, "O_CLOEXEC", 0))
    except (OSError, TypeError, ValueError):
        return 0, False
    count, grouped, gap, established = 0, False, 0, False
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return 0, False
        lower = max(0, st.st_size - CAP_SCAN_BYTES)
        established = lower == 0  # a walk that runs out reached the start of the file only when unbounded
        for k, (_off, raw) in enumerate(_reverse_records(fd, st.st_size, lower)):
            if count >= cap:
                established = True
                break
            if k >= CAP_SCAN_RECORDS:
                established = False
                break
            try:
                entry = json.loads(raw) if raw is not None else None
            except Exception:
                entry = None
            if not isinstance(entry, dict) or entry.get("isSidechain"):
                continue
            if entry.get("type") == "assistant":
                if not entry.get("isMeta"):
                    grouped = False  # only a real assistant turn separates two cycles
                gap += 1  # an isMeta entry still counts toward the gap: the under-counting direction
                if gap > CAP_GAP_ASSISTANT:
                    established = False  # a counting gap (the count is then not established)
                    break  # a long stretch without a block: the run of consecutive cycles ends here
            elif _is_block_marker(entry):
                if not grouped:
                    count, grouped = count + 1, True
                gap = 0
            elif (entry.get("type") == "user" and not entry.get("isMeta")
                  and not _has_tool_result(_content(entry))):
                established = True
                break  # a genuine user message or a notification: not a consecutive block cycle
    except OSError:
        established = False
    finally:
        os.close(fd)
    return min(count, cap), established or count >= cap


# ---- recovery-boundary state ----

def _sha(text):
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


def default_state_dir():
    x = os.environ.get("XDG_RUNTIME_DIR")
    if x and os.path.isabs(x):
        return os.path.join(x, "clock-truth")
    return f"/dev/shm/clock-truth-{os.geteuid()}"


STATE_FILE = "state"  # the state file's name inside its per-transcript subdirectory
PRUNE_AGE_NS = 7 * 86400 * 10 ** 9  # a per-transcript subdirectory unwritten this long may be pruned
PRUNE_SCAN = 4096  # at most this many subdirectory names are examined per prune
PRUNE_ENTRIES = 16384  # root enumeration cap, unrelated names included: a larger root is left untouched
PRUNE_CHILDREN = 64  # entries per stale subdirectory: a larger one is skipped, never partially deleted
PRUNE_BATCH = 32  # at most this many subdirectories are removed per prune
PRUNE_CURSOR = "prune-cursor"  # the file in the state root naming where the next prune resumes


def state_subdir(tp):
    """The name of the per-transcript state SUBDIRECTORY for transcript path `tp`, inside the private
    state root: the SHA-256 of the path plus `.d` (the suffix keeps it apart from the flat `<sha>` state files
    that earlier versions left directly in the root, which are neither read nor removed)."""
    return _sha(tp) + ".d"


def _is_state_subdir(name):
    return name.endswith(".d") and _is_hash(name[:-2])


def _check_private(fd):
    """Raise OSError (closing `fd`) unless the OPENED object is a directory owned by this user with no group or
    other permission bits."""
    try:
        st = os.fstat(fd)
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid() or st.st_mode & 0o077:
            raise OSError("state dir is not private")
    except BaseException:
        os.close(fd)
        raise
    return fd


def _open_private_dir(path, create=True, dir_fd=None):
    """A descriptor for `path` as a private (0700-or-stricter, own-uid, real) directory, or raise OSError. It is
    created 0700 when missing (unless `create` is False), opened no-follow with O_DIRECTORY, and checked on the
    OPENED object, so every later read and write made relative to the descriptor stays in the
    directory that was checked. With `dir_fd` the name is created and opened RELATIVE to that
    descriptor (the per-transcript subdirectory inside the private root)."""
    if create:
        try:
            os.mkdir(path, 0o700, dir_fd=dir_fd)
        except FileExistsError:
            pass
    return _check_private(os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NONBLOCK
                                  | getattr(os, "O_CLOEXEC", 0), dir_fd=dir_fd))


def _open_state_dir(sdir, tp, create=True):
    """A descriptor for the private per-transcript subdirectory of `tp` inside the private state root
    `sdir`, created (both, 0700, no-follow) when missing unless `create` is False, or raise OSError (a missing
    subdirectory with `create` False raises FileNotFoundError)."""
    root = _open_private_dir(sdir)
    try:
        return _open_private_dir(state_subdir(tp), create, root)
    finally:
        os.close(root)


def _is_hash(h):
    return isinstance(h, str) and len(h) == 64 and all(c in "0123456789abcdef" for c in h)


def load_state(sdir, tp, extra=None, dfd=None):
    """(offset, tail hash or None, [pending late-arrival hashes], ok). ok is True with (0, None, []) when the
    state is genuinely ABSENT (a usable private dir holding no file for this transcript); ok is False with
    (0, None, []) when the state is UNAVAILABLE: the dir cannot be created or is not private, or the file
    cannot be opened, is not a regular own-uid file, cannot be read, or is malformed. When `extra` (a dict) is
    given and ok is True, extra["blocks"] receives the consecutive-block counter (0 when absent), a
    READ state also sets extra["reset"], the recorded reset-scan flag, and extra["unknown"], the
    recorded unknown-history marker (each False in a state written before that field existed), and an absent state
    also sets extra["absent"] (under stop_hook_active the caller reads
    absence as an unknown count, not 0). With `dfd` (the evaluation's locked state-dir descriptor) the file is
    opened RELATIVE to it, never through `sdir`; without it the dir is opened and checked for this call.
    `dfd` is the transcript's own state SUBDIRECTORY (see state_subdir), holding the file STATE_FILE; without
    it, a missing subdirectory is an ABSENT state (it is not created by a read)."""
    unavailable = (0, None, [], False)
    own = dfd is None

    def absent():
        if extra is not None:
            extra["blocks"], extra["absent"] = 0, True  # the caller decides what absence means
        return 0, None, [], True
    try:
        if own:
            dfd = _open_state_dir(sdir, tp, create=False)
    except FileNotFoundError:
        return absent()
    except (OSError, TypeError, ValueError):
        return unavailable
    try:
        try:
            fd = os.open(STATE_FILE, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0),
                         dir_fd=dfd)
        except FileNotFoundError:
            return absent()
        except (OSError, TypeError, ValueError):
            return unavailable
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid():
                return unavailable
            obj = json.loads(os.read(fd, STATE_MAX_BYTES))
            off, tail, pending = obj.get("offset"), obj.get("tail"), obj.get("pending")
            blocks = obj.get("blocks", 0)  # absent in a state that predates the counter: no blocks counted
            reset = obj.get("reset", False)  # absent in a state that predates the reset flag: no reset recorded
            unknown = obj.get("unknown", False)  # absent before the unknown marker existed: no unknown history recorded
            # an exact int version only: a JSON 2.0 is a float equal to 2, and true a bool (an int subclass)
            if type(obj.get("v")) is not int or obj.get("v") != 2 or type(off) is not int or off < 0 \
                    or not isinstance(pending, list) \
                    or not (tail is None or _is_hash(tail)) or (off > 0) != (tail is not None) \
                    or not all(_is_hash(h) for h in pending) or type(blocks) is not int or blocks < 0 \
                    or type(reset) is not bool or type(unknown) is not bool:
                return unavailable
            if extra is not None:
                extra["blocks"], extra["reset"], extra["unknown"] = blocks, reset, unknown
            return off, tail, pending[-MAX_PENDING:], True
        except (OSError, ValueError, AttributeError):
            return unavailable
        finally:
            os.close(fd)
    finally:
        if own:
            os.close(dfd)


def save_state(sdir, tp, offset, tail, pending, blocks=0, dfd=None, reset=False, unknown=False):
    """Record the boundary, pending late-arrival hashes, the consecutive-block counter, `reset`: a
    scan of this transcript RESET (its stored boundary did not hold), recorded until an explicit-false Stop
    clears it, and `unknown`: the reset history at this write was UNKNOWN (the state unreadable,
    or absent under an explicit true), recorded until an explicit false clears it (it fails
    closed, exactly like the reset flag). Returns True only
    when the COMPLETE serialized state was written (the write loops until every byte is written,
    and zero progress is a failure) and atomically renamed into place; the atomic rename is the COMMIT
    point: any failure BEFORE it keeps the previous state file byte-identical and returns False,
    and a failure after it leaves the committed state standing and still returns True (never raises either
    way). Cleanup is BEST EFFORT, handled apart from that outcome: the temp file of a failed write is
    unlinked, but a failed unlink only leaves it behind, never shadowing the state file, which only the
    rename names; and a failed close of an OWNED directory descriptor (a direct call without `dfd`) is
    suppressed, never raised and never a rollback (before, it escaped a successful rename as an OSError
    with the state already replaced). With `dfd` the temp file, the rename, and any cleanup are all RELATIVE to that
    descriptor (os.replace with src_dir_fd and dst_dir_fd), so the write lands in the directory the caller
    locked; without it the dir is opened and checked for this call. `dfd` is the transcript's own
    state SUBDIRECTORY; without it the subdirectory is created when missing."""
    tmp, own = None, dfd is None
    try:
        if own:
            dfd = _open_state_dir(sdir, tp)
    except Exception:
        return False
    try:
        tmp = f"{STATE_FILE}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK
                     | getattr(os, "O_CLOEXEC", 0), 0o600, dir_fd=dfd)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):  # never write a non-regular file
                raise OSError("state temporary is not a regular file")
            data = memoryview(json.dumps({"v": 2, "offset": offset, "tail": tail,
                                          "pending": list(pending)[-MAX_PENDING:], "blocks": blocks,
                                          "reset": bool(reset), "unknown": bool(unknown)}).encode())
            while data:  # a SHORT write is not persistence; write every byte, or fail below
                n = os.write(fd, data)
                if not isinstance(n, int) or n <= 0:  # zero progress would loop forever: a failure
                    raise OSError("state write made no progress")
                data = data[n:]
        finally:
            os.close(fd)
        os.replace(tmp, STATE_FILE, src_dir_fd=dfd, dst_dir_fd=dfd)
        tmp = None
        return True
    except Exception:
        return False
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp, dir_fd=dfd)
            except OSError:
                pass  # best effort: a leftover temp file never shadows the state file (see the contract)
        if own:
            try:
                os.close(dfd)  # apart from the outcome: the rename above is the commit point
            except OSError:
                pass


def lock_state(sdir, tp, info=None):
    """Take the EXCLUSIVE, NON-BLOCKING evaluation lock, an fcntl.flock on a private state DIRECTORY
    itself, opened once (no-follow, O_DIRECTORY) and checked on the opened object to be an own-uid directory
    with no group or other permission bits. The locked directory is the transcript's OWN state
    subdirectory (state_subdir(tp), created 0700 and opened no-follow RELATIVE to the private root), so only
    Stops of the SAME transcript contend. Returns (dfd, status): "held" (dfd holds the lock until it is
    closed; every state read and write of the evaluation is made relative to it); "busy" (another evaluation
    holds the lock; dfd is None); "unavailable" (the dir is usable but flock is missing on this platform or
    failed: dfd is open for READS only, and the caller must write nothing); or "nodir" (the root or the
    subdirectory cannot be created or opened, or is not private: no state can be read or written; dfd is
    None). When `info` (a dict) is given, info["created"] is True when this call created the subdirectory.
    The caller closes a returned dfd. Never raises. (An earlier version locked a separate `.lock` file, whose deletion
    let a second evaluation lock a new inode: a directory cannot be replaced by a single-file unlink.)"""
    try:
        root = _open_private_dir(sdir)
        try:
            name = state_subdir(tp)
            try:
                os.mkdir(name, 0o700, dir_fd=root)
                if info is not None:
                    info["created"] = True
            except FileExistsError:
                pass
            dfd = _open_private_dir(name, False, root)
        finally:
            os.close(root)
    except (OSError, TypeError, ValueError):
        return None, "nodir"
    if fcntl is None:
        return dfd, "unavailable"
    try:
        fcntl.flock(dfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return dfd, "held"
    except BlockingIOError:
        os.close(dfd)
        return None, "busy"
    except Exception:
        return dfd, "unavailable"


def _read_prune_cursor(root):
    """The subdirectory name stored in PRUNE_CURSOR (opened no-follow relative to the state root's
    descriptor `root`; it must be a regular own-uid file holding one state_subdir-shaped name), else None."""
    try:
        fd = os.open(PRUNE_CURSOR, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0),
                     dir_fd=root)
    except (OSError, TypeError, ValueError):
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid():
            return None
        name = os.read(fd, 128).decode("ascii").strip()
        return name if _is_state_subdir(name) else None
    except (OSError, ValueError):
        return None
    finally:
        os.close(fd)


def _write_prune_cursor(root, name):
    """Record `name` in PRUNE_CURSOR (relative to `root`), or remove the cursor when `name` is None.
    The existing PRUNE_CURSOR is NEVER opened for writing (a FIFO planted there blocked an earlier version's
    write-only open forever, hanging the Stop). The name is written to an EXCLUSIVELY created regular temporary
    file in the same directory (O_CREAT|O_EXCL|O_NOFOLLOW|O_NONBLOCK, checked regular on the opened object) and
    atomically renamed over PRUNE_CURSOR (os.replace relative to `root`), which replaces whatever entry was
    there without opening it; the temporary file is removed on any failure. A failed write only makes a later
    prune start from the first name. Never raises."""
    tmp = None
    try:
        if name is None:
            os.unlink(PRUNE_CURSOR, dir_fd=root)
            return
        tmp = f"{PRUNE_CURSOR}.{os.getpid()}.{os.urandom(4).hex()}.tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK
                     | getattr(os, "O_CLOEXEC", 0), 0o600, dir_fd=root)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise OSError("prune cursor temporary is not a regular file")
            os.write(fd, name.encode("ascii"))
        finally:
            os.close(fd)
        os.replace(tmp, PRUNE_CURSOR, src_dir_fd=root, dst_dir_fd=root)
        tmp = None
    except Exception:
        pass
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp, dir_fd=root)
            except Exception:
                pass


def _prune_full_note(sdir):
    """The one-line note of a prune that stopped because the state root holds more than PRUNE_ENTRIES entries."""
    return _one_line(f"stamp-truth-stop: state dir {sdir} holds more than {PRUNE_ENTRIES} entries, so no stale "
                     "state was pruned; remove old *.d subdirectories there offline")


def prune_state(sdir, keep=None, now_ns=None, notes=None):
    """Remove per-transcript state subdirectories left by transcripts no longer in use, so their
    number stays bounded. Lists the private root `sdir` (opened no-follow, never created), sorts its
    state_subdir-shaped names (less `keep`), and examines at most PRUNE_SCAN of them, starting just after the
    persisted cursor name (PRUNE_CURSOR) and wrapping around, so successive prunes advance through the
    whole sorted set (an earlier version examined the first PRUNE_SCAN entries in directory order every time, starving any
    listed beyond them). It removes at most PRUNE_BATCH subdirectories, each only when ALL of these hold: it
    opens no-follow as a private own-uid directory; a NON-BLOCKING exclusive flock on it SUCCEEDS (a
    subdirectory an evaluation holds is never touched); and, checked after the lock is taken, it has not been
    written for PRUNE_AGE_NS (its mtime, which every save's atomic rename updates). Its regular entries are
    unlinked relative to its descriptor, and it is removed by name only while that name still refers to the
    locked inode. The cursor then records the last name examined, or is removed when every name was examined.
    Enumeration is bounded: at most PRUNE_ENTRIES + 1 root entries are listed (a larger root is left untouched,
    removing nothing, so offline cleanup is then required, and when `notes` (a list) is given the one-line
    _prune_full_note is appended to it, so the stop is not silent) and at most PRUNE_CHILDREN + 1 entries of a
    stale subdirectory (a larger one is skipped, never partially deleted, with no note); the cursor's
    eventual-removal guarantee holds only within these limits. Returns the number removed. Never raises."""
    removed = 0
    if fcntl is None:
        return 0
    try:
        root = _open_private_dir(sdir, create=False)
    except Exception:
        return 0
    try:
        now_ns = time.time_ns() if now_ns is None else now_ns
        with os.scandir(root) as it:
            names = []
            for index, entry in enumerate(it):
                if index >= PRUNE_ENTRIES:
                    # an oversized private root is left untouched, for offline cleanup, and says so
                    if notes is not None:
                        notes.append(_prune_full_note(sdir))
                    return 0
                if entry.name != keep and _is_state_subdir(entry.name):
                    names.append(entry.name)
            names.sort()
        cursor = _read_prune_cursor(root)
        start = bisect.bisect_right(names, cursor) if cursor is not None else 0
        window = (names[start:] + names[:start])[:PRUNE_SCAN]  # sorted order from the cursor, wrapping around
        last = None  # the last name examined
        for name in window:
            if removed >= PRUNE_BATCH:
                break
            last = name
            try:
                cfd = _open_private_dir(name, False, root)
            except Exception:
                continue
            try:
                try:
                    fcntl.flock(cfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except Exception:
                    continue  # held by an evaluation (or unlockable): never removed
                st = os.fstat(cfd)
                if now_ns - st.st_mtime_ns < PRUNE_AGE_NS:
                    continue
                with os.scandir(cfd) as it:
                    children = []
                    for index, child in enumerate(it):
                        if index >= PRUNE_CHILDREN:
                            break
                        children.append(child.name)
                    else:
                        index = -1
                if index >= PRUNE_CHILDREN:
                    continue  # an oversized subdirectory is never partially deleted; it is skipped
                for child in children:
                    try:
                        os.unlink(child, dir_fd=cfd)
                    except OSError:
                        pass
                cur = os.stat(name, dir_fd=root, follow_symlinks=False)
                if (cur.st_dev, cur.st_ino) == (st.st_dev, st.st_ino):
                    os.rmdir(name, dir_fd=root)
                    removed += 1
            except Exception:
                continue
            finally:
                os.close(cfd)
        # resume after the last name examined, or start afresh once every name has been examined
        whole = len(names) <= PRUNE_SCAN and last == (window[-1] if window else None)
        _write_prune_cursor(root, None if whole else last)
    except Exception:
        pass
    finally:
        os.close(root)
    return removed


def evaluate(payload, now, start, sdir=None, notes=None, report=None, diag=None, emit=None):
    """Return a block reason string, or None to pass (see _evaluate). `emit`, if given, writes a block reason
    and returns True only when that write succeeded locally (main() passes the stdout writer): it is called
    with the reason still under the lock, and the late-arrival pending entry of that block is committed
    only after it returns True, so a refusal whose write failed stores no entry; a successful local write
    is not proof that the host received it, and a process killed between the write and the commit stores
    none (the disclosed residual, see LATE-ARRIVAL EXCEPTION). Without `emit` (a caller that delivers the
    reason itself) the entry is stored with the block's own save. The WHOLE load, evaluate, and
    save runs under an exclusive non-blocking lock (lock_state: on a state directory itself, with
    every state read and write relative to the locked directory descriptor, namely the transcript's own
    state subdirectory), so two concurrent Stops can never interleave a load of the recovery state with
    another's save. A Stop that finds the lock HELD by another
    evaluation FAILS OPEN: it is allowed unchecked with a one-line warning appended to `notes`, and it reads and
    writes no state, so the counter is unchanged. A Stop that cannot lock for any other reason (locking
    unavailable, or no usable private state dir) is evaluated but WRITES NO STATE, exactly as for an
    unpersistable state: only its final message can block, and on a Stop that is not an observed new turn
    (stop_hook_active true or absent) nothing can block (a
    block there must record its raised counter, and none is recorded, so every violation fails open with a
    warning), so the counter is unchanged and no loop can form. With no transcript_path there is nothing to key
    a state file and no state is ever read or written. A Stop that CREATED its transcript's
    subdirectory then prunes stale ones (prune_state), after its own lock is released. `report` (a list), if
    given, receives the full violation list behind a block or an allow with a warning; `diag` (a list) receives
    the one stderr diagnostic line (see MESSAGES)."""
    tp = payload.get("transcript_path")
    tp = tp if isinstance(tp, str) and tp else None
    sdir = sdir or default_state_dir()
    owed = None if emit is None else []  # receives the commit of a block's pending entry, run after emit
    if not tp:
        return _deliver(_evaluate(payload, now, start, notes, None, False, report, diag, owed), emit, owed)
    info = {}
    dfd, status = lock_state(sdir, tp, info)
    if status == "busy":
        if notes is not None:
            notes.append("stamp-truth-stop: another evaluation holds the state lock: UNCHECKED, block counter "
                         "unchanged")
        if diag is not None:
            diag.append(f"stamp-truth-stop diag: busy, Stop allowed unchecked, UTC now "
                        f"{now.strftime('%Y-%m-%dT%H:%M:%SZ')}")
        return None
    try:
        # the reason is written while the lock is still held, so the commit after it writes the same state;
        # a write that blocks keeps the lock, and every other Stop of this transcript meanwhile takes the
        # busy path above, allowed unchecked
        return _deliver(_evaluate(payload, now, start, notes, dfd, status == "held", report, diag, owed), emit,
                        owed)
    finally:
        if dfd is not None:
            os.close(dfd)
        if info.get("created"):
            prune_state(sdir, state_subdir(tp), notes=notes)


def _deliver(reason, emit, owed):
    """Write a block `reason` through `emit` (when given) and commit the block's pending entry (`owed`) only
    when that write reported success; return `reason`."""
    if reason and emit is not None and emit(reason) is True:
        for commit in owed:
            commit()
    return reason


def _evaluate(payload, now, start, notes, dfd, persist, report=None, diag=None, owed=None):
    """Return a block reason string, or None to pass. `now` and `start` are aware datetimes (start may be None).
    When the block cap turns a block into an allow, the warning is appended to `notes` (a list) if given.
    Called by evaluate() with the lock held. `dfd` is the locked state-dir descriptor (the
    transcript's own state subdirectory) and
    every state read and write is made relative to it (None: no usable private state dir, so the state is
    UNAVAILABLE); `persist` False (the lock could not be taken: locking unavailable, or no usable private state
    dir) means no state is written by this call. `report` and `diag`: see evaluate(). `owed` (a list, or None
    to store the entry with the block's save): a block's late-arrival pending entry is NOT saved with the
    block; a callable that commits it is appended instead, for evaluate() to run once the reason has been
    written."""
    bad, seen, over = [], set(), [0]  # a bounded report list; `seen` dedupes in O(1); `over` counts the rest
    # whether a violation past MAX_REPORTED (never the claim shown) is an elapsed footer or a time AHEAD,
    # so the elapsed and future-fact extras do not depend on the report truncation
    over_footer, over_ahead = [False], [False]

    def add(vs):
        for v in vs:
            if v in seen:
                continue
            seen.add(v)
            if len(bad) < MAX_REPORTED:
                bad.append(v)
            else:
                over[0] += 1
                over_footer[0] = over_footer[0] or _is_footer(v)
                over_ahead[0] = over_ahead[0] or _is_ahead(v)

    now_us = to_us(now)
    start_us = to_us(start) if start is not None else None
    lam = payload.get("last_assistant_message")
    lam = lam if isinstance(lam, str) and lam.strip() else None
    tp = payload.get("transcript_path")
    tp = tp if isinstance(tp, str) and tp else None
    extra = {}  # receives the consecutive-block counter when the state is readable
    if not tp:
        offset, tail, pending, state_ok = 0, None, [], True
    elif dfd is None:
        offset, tail, pending, state_ok = 0, None, [], False  # no usable private state dir: UNAVAILABLE
    else:
        offset, tail, pending, state_ok = load_state(None, tp, extra, dfd)
    blocks = extra.get("blocks")  # None: the counter is unavailable (no transcript_path, or unusable state)
    reset_seen = bool(extra.get("reset"))  # a reset scan recorded by an earlier Stop still stands
    unknown_seen = bool(extra.get("unknown"))  # unknown history recorded by an earlier Stop's repair
    active = payload.get("stop_hook_active") is True
    new_turn = payload.get("stop_hook_active") is False  # an ABSENT field is NOT a new turn
    # an UNREADABLE state hides any recorded reset, so the history is UNKNOWN, never read as
    # cleared (reading it as False let the save-time repair write the counter at the cap with the flag
    # CLEAR, so restored OLD transcript bytes re-armed the new-turn signal one Stop later and the count
    # restarted without new user input); a transcript-derived message is never a new turn on such a Stop
    # regardless: state_ok False means `extra` is empty, so `blocks` is None and `fresh` below can only
    # come from an explicit false. Unknown history is recorded as its own UNKNOWN marker
    # (new_unknown below), a separate field so a state fault stays distinguishable from an observed
    # truncation, and an ABSENT state under an explicit true is unknown history too: the count is unknown
    # there, and reading its reset history as cleared let an external deletion under the
    # explicit true erase a recorded reset. The marker FAILS CLOSED exactly like the recorded
    # reset, cleared ONLY by an explicit false (an earlier version cleared it at a new user message past a held
    # non-trivial boundary, but the repair cannot see a truncation that preceded the state fault, so a
    # staged restore of the old records, one per Stop, held every boundary the repairs saved and replayed
    # old content as new turns; the disclosed cost is capped-allow after one state fault on a host that
    # omits the field, until an explicit false)
    absent_unknown = active and bool(extra.get("absent"))  # a deletion met under an explicit true
    reset_unknown = not state_ok or absent_unknown
    if active and extra.get("absent"):
        # this hook writes the state at the block that starts a corrective loop, so an ABSENT state under
        # stop_hook_active (deleted between Stops, or its directory removed mid-call) is an UNKNOWN count, never 0
        blocks = None
    # a recorded reset is state too (in an earlier version a READABLE clean explicit-false Stop at
    # offset 0, counter 0 and the flag set skipped the save, so the one signal that clears the flag left
    # it standing and every later transcript-derived new turn stayed suppressed); so is the
    # unknown marker, for the same reason
    had_state = bool(offset or pending or blocks or reset_seen or unknown_seen)
    t = turn_messages(tp, offset, tail) if tp else {"msgs": [], "size": None}
    msgs = t["msgs"]
    # the count restarts ONLY at an observable new-turn signal: a Stop whose stop_hook_active field
    # is explicitly false (the platform's statement that this stop does not continue a stop-hook refusal,
    # trusted even over an unknown stored counter), or a NEW genuine user message past the boundary on a
    # persisting Stop whose field is not explicitly true (this hook registers only Stop, so the transcript is
    # its UserPromptSubmit analogue; trusted only with a readable counter, a READABLE scan (an
    # unreadable scan, size None, cannot move its boundary, so a block that kept the loaded boundary would
    # re-arm the signal at every Stop), a scan whose stored boundary HELD, and NO reset recorded in the
    # state (an earlier reset exclusion bound only the resetting Stop, which saved its re-scanned
    # boundary, often 0; the next Stop verified that trivial boundary and read the RESTORED old user message
    # as new, so a truncation alternating with a restore blocked at every Stop without reaching the cap; the
    # reset is now carried in the state until an explicit false, the one independently trustworthy new-turn
    # signal, clears it), and consumed by a block only when the moved boundary is SAVED, since a boundary
    # that never moves would re-arm the signal at every Stop: a reset scan re-reads OLD user
    # messages from the start and is never a new turn, and a block on a user-message new turn whose save
    # fails is unrecorded and fails open below; `persist` alone says only that the lock is held, never that
    # the boundary moved).
    # In an earlier version any Stop
    # without the field restarted the count, so on a host that omits the field the cap never bound and an
    # unsatisfiable violation was refused at every stop. An allowed stop alone never resets. Under an explicit
    # true the counter is PRESERVED whatever the transcript shows (earlier, a transcript rewrite that resets
    # the boundary, or a user-role entry read as a genuine user message, reset it and let a loop block without
    # limit; where the host omits the field, a NEW user-role entry read as a genuine user message can still
    # restart the count, a disclosed residual; a rewrite or reset alone no longer restarts it
    # there, nor does any later Stop while the recorded reset stands; an
    # unknown marker, see new_unknown below, suppresses the transcript-derived signal the same way while
    # it stands, at ANY offset (an earlier version suppressed it only at a trivial offset-0 boundary, but a staged
    # restore of the old records, one per Stop, holds every boundary the repairs saved, so a held boundary
    # is no proof of new content once the history is unknown); only the explicit false clears it)
    fresh = new_turn or (persist and not active and blocks is not None and not t.get("reset")
                         and not reset_seen and not unknown_seen
                         and t.get("size") is not None and bool(t.get("user")))
    if fresh:
        blocks = 0
    if t.get("reset") or t.get("user"):
        pending = []  # a reset transcript or a new genuine user message invalidates the late-arrival exception
    remaining = list(pending)
    # the pending reconciliation is ONE invariant now:
    # the (boundary, pending list) pair advances only TOGETHER, computed from ONE transcript snapshot,
    # and a hash is consumed only by a record that lies after the stored boundary within that same
    # snapshot. On a Stop whose state read failed but whose transcript is readable, the state is re-read
    # under the still-held lock and ONE rescan from the recovered boundary replaces the from-0 scan
    # wholesale (boundary, messages, flags), so the consumption below (both final-message paths and the
    # per-message loop) sees exactly the records past the stored boundary, and the boundary saved later
    # is that same snapshot. Before this change, the recovered hashes were reconciled against a SECOND
    # scan while the FIRST scan and its boundary were kept, so a record BEFORE the recovered boundary
    # could consume a pending hash, and an arrival appended between the two scans was consumed
    # yet left past the saved boundary and re-reported at the next Stop. When the
    # reconciliation cannot be performed, the stored pair that read back is kept EXACTLY as it was,
    # never saved as an empty list: an unreadable or RESET rescan holds the stored (boundary, pending)
    # pair untouched for the next readable Stop to resolve (held below), at the disclosed cost
    # that such a Stop records no NEW late hash of its own; a state still unreadable at the re-read
    # keeps the empty loaded list, the disclosed readable-branch residual (see RESIDUAL COVERAGE): every
    # stored pending entry can then be lost, so each late-arriving already-reported message those
    # entries excused can be re-reported once. save_state still applies the MAX_PENDING eviction to
    # whatever is kept.
    held = None  # a failed reconciliation keeps this stored (boundary, tail, pending) pair verbatim
    if tp and not state_ok and dfd is not None and t["size"] is not None:
        cur = {}
        off2, tl2, pend2, ok2 = load_state(None, tp, cur, dfd)
        if ok2 and not cur.get("absent"):
            t2 = turn_messages(tp, off2, tl2)
            if t2["size"] is not None and not t2["reset"]:
                # the ONE snapshot: records past the stored boundary only, with that boundary adopted
                t, msgs = t2, t2["msgs"]
                offset, tail, pending = off2, tl2, pend2
                if t2["user"]:
                    pending = []  # a new genuine user message invalidates the exception, exactly as above
                remaining = list(pending)
            else:
                held = (off2, tl2, pend2)  # unreadable or reset rescan: the stored pair is kept as-is
    lam_in_transcript = lam is not None and any(text.strip() == lam.strip() for text, _ in msgs)
    # the FINAL message: last_assistant_message, else the last collected transcript assistant entry
    final, final_ref = lam, now_us
    if lam is not None and msgs and msgs[-1][0].strip() == lam.strip():
        if msgs[-1][1] is not None:
            final_ref = msgs[-1][1]
        msgs = msgs[:-1]  # checked below as the final message
        h = _sha(final.strip())
        if remaining.count(h) > sum(text.strip() == final.strip() for text, _ in msgs):
            # a pending entry excuses one TRANSCRIPT record, never the supplied final: the platform
            # states this text is the message ending the turn NOW, so re-submitting an already-refused
            # message word for word is checked like any other final (before, the entry exempted the
            # supplied final itself, ending a corrective loop with nothing reported, and under
            # stop_hook_active an identical arrival earlier in the same scan was re-reported yet
            # discarded with the clean-final rule, so the pair passed in silence). Consumption COUNTS:
            # each pending entry excuses exactly one matching record, spent at the earliest matching
            # records of this scan in order (the per-message loop below consumes one entry at each of
            # the earliest matching earlier records), and the final consumes one only when the entries
            # OUTNUMBER those earlier matches; the entry it consumes is spent here, unexcused, and
            # never saved back (before, ONE matching earlier record stopped all consumption at the
            # final, so a duplicate entry of the same text was saved back unspent and later excused a
            # verbatim repeat in silence)
            remaining.remove(h)
    elif lam is None and msgs:
        (final, final_ref), msgs = msgs[-1], msgs[:-1]
        h = _sha(final.strip())
        if remaining.count(h) > sum(text.strip() == final.strip() for text, _ in msgs):
            # the already-reported final message arriving late: skipped once, consumed. Consumption
            # COUNTS here too: the entries are spent at the earliest matching records of this scan in
            # order (the per-message loop below consumes one entry at each of the earliest matching
            # earlier records), so this final is excused only while the entries OUTNUMBER the earlier
            # matches, and a repeat beyond the count is checked like any other final (before, the
            # entry was spent on this LAST record, so with the arrival and its repeat in one scan the
            # repeat was excused, and the earliest-match fix for that still stopped ALL consumption at
            # the final once ONE earlier record matched, so a duplicate entry of the same text was
            # saved back unspent and later excused a verbatim repeat in silence)
            remaining.remove(h)
            final = None
        elif final_ref is None:
            final = None  # no trustworthy written_at
    final_bad, earlier_bad, unchecked, heads = [], [], [], set()
    if final is not None:
        try:
            final_bad = check_message(final, final_ref, start_us, "your final message", FINAL_BEHIND_US,
                                      unchecked, heads)
        except Exception:
            pass
    # Older messages are checked only when the recovery state could be READ: with it unavailable the boundary
    # is unknown, and re-checking already-reported messages would re-block every Stop and wedge the actor.
    n = len(msgs) if state_ok else 0
    for i, (text, ref) in enumerate(msgs, 1):
        h = _sha(text.strip())
        if h in remaining:
            # consumption runs over every record of the ONE snapshot (after a recovery above,
            # msgs lies entirely past the stored boundary); the state_ok gate bounds only the re-CHECK
            remaining.remove(h)  # the already-reported message arriving late: skipped once, consumed
            continue
        if i > n or ref is None:
            continue  # unchecked (the boundary is unknown), or no trustworthy written_at
        try:
            earlier_bad.extend(check_message(text, ref, start_us, f"earlier message {i} of {n} this turn",
                                             BEHIND_US, unchecked, heads))
        except Exception:
            continue
    if active and not final_bad:
        earlier_bad = []  # the corrective loop: a correct final message is never re-blocked for older ones
    readable = bool(tp) and t["size"] is not None
    if not readable:
        earlier_bad = []  # no readable transcript size: no boundary can be persisted
    # BLOCK CAP: on a Stop that is not an observed new turn (stop_hook_active true OR
    # absent, so the cap binds on a host that omits the field) the prior consecutive blocks are the larger of
    # this hook's OWN counter in the recovery state and the transcript marker count; when neither can be
    # established the Stop FAILS OPEN with a one-line warning, and at BLOCK_CAP it is allowed with the cap
    # warning. A Stop with neither the field nor a transcript_path blocks normally (nothing could key a
    # counter to bound it, a disclosed residual)
    cap, tknown = None, False  # cap None: block normally; "cap" or "open": allow with a warning instead
    if (final_bad or earlier_bad) and not fresh and (active or tp):
        tcount, tknown = block_cycles(tp) if tp else (0, False)
        known = [c for c in (blocks, tcount if tknown else None) if c is not None]
        # the transcript count is never the only brake: without a usable own counter, fail open
        cap = "open" if blocks is None else "cap" if max(known) >= BLOCK_CAP else None
    will_block = bool(final_bad or earlier_bad) and cap is None
    # The counter this Stop records (while stop_hook_active holds it NEVER decreases; nor
    # does any other Stop that is not an observed new turn, an absent field included).
    #   block: loaded + 1. A block on a Stop that is not a new turn happens only with a loaded integer counter
    #          below the cap (an unknown one gives cap "open", a count at the cap gives "cap"; with neither
    #          the field nor a transcript_path nothing is keyed, loaded, or saved).
    #   a new-turn Stop (fresh: stop_hook_active explicitly false, or a new genuine user message read by a
    #          READABLE scan past a boundary that HELD, on a persisting Stop with a readable counter, no
    #          reset recorded in its state, no unknown marker standing at any boundary,
    #          and no explicit true): 0 then
    #          (+1 if it blocks); the
    #          only resets (a Stop whose field is merely ABSENT is NOT a new turn and keeps the
    #          counter, and an allowed stop alone never resets it; a block on a user-message new
    #          turn whose save FAILS becomes the unrecorded-block fail-open below, so an unmoved boundary
    #          never re-arms the signal into a second block).
    #   fail-open allow ("open"): BLOCK_CAP, so the rest of that corrective loop stays capped.
    #   capped allow ("cap"), or a PASS, on any other Stop: the loaded counter, unchanged (a clean
    #          pass inside the loop used to reset it to 0, so alternating with another Stop hook that rejected
    #          the clean message let this hook block every other Stop without limit); an UNKNOWN counter (the
    #          state unreadable, so none was loaded) is recorded as BLOCK_CAP, capped, never as 0.
    # CONCURRENCY. The argument below reads the file's successive values as a SEQUENCE of Stops, each
    # loading the counter and then saving what it computed from that load. That holds only if no two evaluations
    # for one transcript interleave between one's load and its save: the unlocked version assumed serialized Stops, and two
    # concurrent evaluations broke it (a clean Stop A loads 1 and pauses; a violating Stop B loads 1, saves 2,
    # and blocks; A saves 1; repeated, B blocked every time). The assumption is now DISCHARGED by the lock:
    # evaluate() runs this whole function (load, evaluate, save) under an exclusive flock, taken NON-BLOCKING.
    # SYNCHRONIZATION IDENTITY, per transcript: the lock is held on the inode of the
    # transcript's OWN private state SUBDIRECTORY (state_subdir(tp), inside the private state root, created
    # 0700 and opened no-follow relative to the root), through the descriptor `dfd` opened once per evaluation,
    # and EVERY state-file read (the load, and save()'s re-read) and write (the temp file and the atomic
    # os.replace, both relative to dfd) of this evaluation goes through that same descriptor, so the lock and
    # the data it guards are bound to ONE directory inode, and the Stops that contend for it are exactly the
    # Stops of that one transcript, the set this argument is about (an earlier per-USER directory lock made other
    # sessions' Stops contend too). An earlier version locked a
    # separate `.lock` file, and deleting only that file between A's final re-read and its save let B create and
    # lock a new inode, record 2, and block, after which A saved 1 (reproduced as eight blocks in one run, the
    # counter going 1, 2, 1 each time, with no actor writing state or bypassing flock). A single-file unlink
    # cannot replace a directory: deleting the state file while A holds the lock leaves B finding the lock HELD;
    # removing the subdirectory or the root (rm -r) makes A's save fail (nothing can be created in a removed
    # directory); and renaming the subdirectory or the root away and recreating it lands A's save in the
    # ORPHANED directory, harmlessly, while B, in the new directory, finds the state ABSENT: under an
    # explicit true an unknown count that fails open and records BLOCK_CAP and the unknown marker;
    # where the field is absent, an
    # ESTABLISHED 0 that can restart the count, and the recorded reset history with it, exactly as for any
    # external deletion (the disclosed deletion residual; see the BOUND below).
    # PRUNING: prune_state() removes a subdirectory only while IT holds that subdirectory's lock (a
    # non-blocking flock that fails whenever an evaluation holds it) and only when the subdirectory has gone
    # unwritten for PRUNE_AGE_NS, so a removal is an external deletion between Stops, the case the BOUND below covers
    # (the next load is ABSENT: under an explicit true an unknown count that fails open recording BLOCK_CAP
    # and the unknown marker; where the field is absent, an established 0 that restarts the
    # count, the disclosed deletion residual); a Stop that opened the subdirectory just before
    # the pruner removed it locks the removed inode, finds the state ABSENT, and cannot save (the rm -r case).
    # A Stop that finds the lock held reads and writes
    # nothing and allows; a Stop that cannot lock for another reason runs with `persist` False and writes
    # nothing, so unless it is an observed new turn it cannot block (a block needs a recorded raise, below;
    # an explicit-false Stop still blocks, starting a count it may fail to record). Neither can
    # move the counter or block inside the loop. So the Stops that write the state file are serialized, and each
    # one's load and save are adjacent in the sequence the argument reads. As defence in
    # depth against a writer that ignores the (advisory) lock, save() below also re-reads the stored counter on
    # every Stop that is not an observed new turn and never writes a value lower than it, and a block whose
    # write would not RAISE the stored counter is not counted as recorded (it fails open instead). RESIDUAL: a
    # same-uid process that
    # rewrites the state file directly while holding no lock (or that swaps a directory holding a LOWER valid
    # count back into place) is outside the threat model: it can set the counter to any value anyway, so the
    # lock gives no protection against it and claims none.
    # BOUND. Take one continuous run of Stops for one transcript_path (so one state file) in which
    # no Stop is an observed new turn: none carries an explicit stop_hook_active false, and none reads a new
    # genuine user message past a boundary that HELD as a persisting Stop with a readable counter and no
    # explicit true (a Stop whose field is ABSENT is inside the run, so the bound holds on a host
    # that omits the field; a Stop whose scan was RESET is inside the run too, whatever user message
    # the re-read from the start meets; so is every LATER Stop while the recorded reset stands, an
    # explicit false being the only signal that clears it, and so is a Stop whose scan was UNREADABLE, its
    # size None, and a Stop whose STATE was unreadable, its repair writing the UNKNOWN
    # marker at the boundary its own scan established, every later Stop staying inside the run while the
    # marker stands, at any boundary (only the explicit false clears it, see CORRUPTION
    # below); and a
    # user-message new-turn Stop whose boundary save FAILS separates
    # two runs without blocking, its block failing open as unrecorded below; a run of
    # explicit trues is the special case the bound first covered). The state file is written only by save_state(), called
    # through save() below with
    # `new_blocks` (or the higher stored value), and never deleted by this hook while in use
    # (prune_state() deletes only a subdirectory it has locked and that has gone unwritten for PRUNE_AGE_NS,
    # which this argument treats exactly as an external deletion); every write is an
    # atomic rename of a complete v2 file. Let
    # c be the counter a Stop LOADS (None when unreadable, or when ABSENT under an explicit true; an ABSENT
    # state where the field is absent loads an ESTABLISHED 0, the external-deletion case below)
    # and w what it writes. By the cases above,
    # within the run w >= c whenever c is an integer (block c + 1, cap or pass c, open BLOCK_CAP >= c since no
    # write ever exceeds BLOCK_CAP: a block writes c + 1 only when c < BLOCK_CAP), and w = BLOCK_CAP whenever
    # c is None. So, reading the file's successive values across the run, the counter is non-decreasing and
    # bounded by BLOCK_CAP. A Stop in the run that BLOCKS must have loaded an integer c < BLOCK_CAP
    # and SAVED c + 1 (a failed save turns it into a fail-open allow below), so each such block raises the
    # recorded counter by exactly 1; a non-decreasing integer in [0, BLOCK_CAP] can be raised by 1 at most
    # BLOCK_CAP times, so the run holds at most BLOCK_CAP blocks (at most BLOCK_CAP - 1 when the Stop that
    # started it was this hook's own block, which recorded 1). Nothing in this argument reads the transcript
    # or another hook's output: other hooks' feedback records, a transcript rewrite or reset (a
    # reset scan is never a new turn, and it is recorded, so no later re-read of the rewritten
    # content is one either; such Stops stay inside the run), and clean or violating messages
    # in any order change only the transcript count and the boundary, neither of which can lower the counter
    # or make a Stop block without the own counter below the cap; a user-role entry read as a NEW genuine
    # user message by a persisting Stop with a readable counter and no explicit true ENDS the run (where the
    # host omits the field, the disclosed synthetic-entry residual above), and when its boundary save fails
    # it ends the run without blocking (that block is unrecorded and fails open). CORRUPTION of the
    # state file (unreadable or malformed) makes the next load UNAVAILABLE, an unknown count, which fails
    # open (a violation) or records BLOCK_CAP or nothing (a pass), never a lower integer, and any repair
    # it writes records the UNKNOWN marker (an earlier version wrote the reset flag itself). While the
    # marker stands NO transcript-derived user message ends the run, at any boundary (an earlier version
    # ended it past a held non-trivial boundary, but the repair cannot see a truncation that preceded the
    # state fault, so a staged restore of the old records, one per Stop, held every boundary the repairs
    # saved and replayed old content as new turns); only an explicit false ends it, so one state fault
    # keeps the rest of the run on a host that omits the field in capped-allow, the disclosed
    # residual. An external
    # DELETION makes the next load ABSENT: under an explicit true that too is an unknown count, its
    # repair recording the unknown marker, but where the field is absent it reads as an
    # established 0 and restarts the count, the disclosed
    # deletion residual. The residual is a writer
    # OTHER than this hook replacing the file (or the directory) with a valid lower count (the same uid,
    # deliberately), or writing it while ignoring the lock: outside the threat model (see CONCURRENCY).
    if will_block:
        new_blocks = (blocks or 0) + 1
    elif fresh:
        new_blocks = 0  # an observed new turn with a pass (blocks was already reset to 0 above)
    elif cap == "open" or blocks is None:
        new_blocks = BLOCK_CAP
    else:
        new_blocks = blocks  # a capped allow or a pass that is no observed new turn: preserved
    # the reset history this Stop records: a reset scan, this one or a recorded earlier one, stands
    # until an explicit-false Stop, the platform's own new-turn statement, clears it; transcript content
    # never does (what follows a reset is exactly what cannot be trusted). UNKNOWN
    # history (the state unreadable at this Stop's load, or absent under an explicit true) is recorded as
    # its own marker, carried exactly like the flag and cleared ONLY by the explicit false (an earlier version also
    # cleared it at a transcript-derived new turn past a held non-trivial boundary, which a staged restore
    # of old records satisfied, so restored content restarted the count with no new user input)
    new_reset = not new_turn and (reset_seen or bool(t.get("reset")))
    new_unknown = not new_turn and (unknown_seen or reset_unknown)

    def save(off, tl, pend, late=()):
        """Write the state with `new_blocks` and `new_reset`; True only when it was written and, for a block,
        the write RAISED the stored counter. On a Stop that is not an observed new turn (an earlier
        version did this only under stop_hook_active) the stored counter is re-read first (the lock is held) and a
        lower value is never written over it (an observed new turn writes its reset, or its fresh count of 1,
        as loaded); a block whose write would not raise it (another writer got there first) returns False, so
        the block fails open as an unrecorded one, and its `late` pending entry is NOT written (that refusal
        is never delivered, so no arrival is owed; before, the entry was written and later excused the
        arrival in silence); the same re-read keeps a stored reset flag, never
        clearing it on a Stop that is not an observed new turn, and the stored unknown marker
        the same way, defence in depth beside the loaded `unknown_seen` that new_unknown already
        carries. The re-read and the write are both
        relative to the locked directory descriptor. With `owed` given, this write RESERVES the raised
        counter and stores no `late` entry: the entry is committed by commit_late() only after the block
        reason has been written (see evaluate())."""
        if not persist or dfd is None:
            return False
        nb, rs, un, raised = new_blocks, new_reset, new_unknown, True
        if not fresh:
            cur = {}
            ok = load_state(None, tp, cur, dfd)[3]
            stored = cur.get("blocks") if ok and not cur.get("absent") else None
            if stored is not None:
                nb, raised = max(new_blocks, stored), stored < new_blocks
                rs = new_reset or bool(cur.get("reset"))  # a recorded reset is never erased mid-run
                un = new_unknown or bool(cur.get("unknown"))  # nor is the unknown marker
        recorded = raised or not will_block
        late = list(late) if recorded else []
        if owed is None:
            return save_state(None, tp, off, tl, list(pend) + late, nb, dfd, rs, un) and recorded
        written = save_state(None, tp, off, tl, pend, nb, dfd, rs, un) and recorded
        if written and late:
            owed.append(lambda: commit_late(off, tl, nb, late))
        return written

    def commit_late(off, tl, nb, late):
        """Add the `late` entries of a block whose reason was written, still under the lock, to the state
        this Stop saved; True only when they were written. The state is re-read first and the entries are
        stored only when it still holds this Stop's boundary (offset and tail hash) and counter (a writer
        that ignored the lock changed them otherwise), so the commit never revives an older boundary or
        lowers a counter; a state whose boundary or counter changed, or that cannot be read, stores no
        entry, and the arrival is then checked. Only those fields are compared: a pending list or a reset
        or unknown flag that changed is kept as read, with the entries added."""
        cur = {}
        o2, t2, p2, ok2 = load_state(None, tp, cur, dfd)
        if not ok2 or cur.get("absent") or (o2, t2, cur.get("blocks")) != (off, tl, nb):
            return False
        return save_state(None, tp, off, tl, list(p2) + list(late), nb, dfd, bool(cur.get("reset")),
                          bool(cur.get("unknown")))

    saved = False  # whether this Stop's counter reached the recovery state
    kept = []  # older violations detected but no longer able to block (an unpersisted boundary): reported only
    if readable:
        # the reconciliation above adopted the ONE rescan snapshot (the boundary and the
        # hashes advance together), so these saves need no merge; when it could NOT be performed (held),
        # the stored pair is written back EXACTLY as it was, never an empty list, and this Stop records
        # no NEW late hash of its own (the pair may not advance alone), so a block here can see its
        # final re-reported once (at its late arrival, or, already in the transcript, when the next
        # readable Stop re-reads it past the held unmoved boundary), the disclosed cost of holding
        # the pair
        if final_bad or earlier_bad:
            # only an actual block records a pending entry: a capped or fail-open ALLOW stores none, so
            # the entries never outnumber the refusals written (before, such an allow stored one too,
            # and that entry later excused the message's arrival although no refusal of it was ever
            # delivered); the unexcused arrival is checked like any other record when a Stop of the same
            # turn reads it, still under the cap. save() keeps `late` only when this block's write raised
            # the stored counter, so a block that turns into a fail-open allow there stores none either,
            # and (from main()) commits it only after the block decision was written to stdout
            late = ([_sha(lam.strip())]
                    if will_block and lam is not None and not lam_in_transcript else [])
            saved = save(*held) if held is not None else save(t["end"], t["tail"], remaining, late)
            if not saved:
                # the boundary cannot be PERSISTED: only the final message may block, but the older
                # violations stay detected and are still REPORTED (kept): counted in the final message's
                # refusal or in the allow's warning, which names the first violation; dropping them let an
                # earlier-message-only violation pass with no warning at all
                kept, earlier_bad = earlier_bad, []
        elif had_state or not state_ok or absent_unknown or fresh:
            # advance, or repair an unreadable state, or persist the unknown marker a CLEAN Stop
            # discovered in an absent state under an explicit true; the counter is written too
            # (preserved under stop_hook_active, BLOCK_CAP when it was unknown), never reset to 0 inside
            # the corrective loop. A clean pass on an observed new turn (fresh) SEEDS the state even when
            # none existed, so a corrective loop that ANOTHER Stop hook starts afterwards finds an established
            # 0, not an absent state (an unknown count under an explicit true, which only allows with a
            # warning), and this hook's refusals inside it are capped. The seed records ONLY the counter: it
            # keeps the LOADED boundary (offset 0, no tail, no pending entry, since nothing was saved), so
            # the next Stop re-reads and checks the whole turn exactly as it would with no state, only its
            # counter being an established 0 instead of absent (an earlier version seeded the scanned end,
            # so a later Stop with the field omitted no longer re-checked this turn's final message against
            # the 10-minute earlier-message tolerance, and a stamp the no-state path blocked passed)
            if held is not None:
                save(*held)
            elif had_state or not state_ok or absent_unknown:
                save(t["end"], t["tail"], remaining)
            else:
                save(offset, tail, remaining)  # the counter-only seed of a clean new-turn pass
    # `new_turn` joins the final save condition: on a clean explicit-false Stop with BOTH the
    # state and the transcript unreadable, none of will_block, had_state (the failed read hid the
    # recorded reset) or cap == "open" held, so in an earlier version the one signal that clears the flags
    # wrote nothing and a recorded reset survived two transient faults, capping later genuine turns.
    # Unreadable-state discovery joins BOTH predicates, as reset_unknown (the unreadable read
    # itself, or the absent state met under an explicit true), so a CLEAN Stop that discovered either,
    # with the transcript unreadable and the field omitted or explicitly true, still persists the
    # unknown marker and the capped counter (before, only absent_unknown joined: a clean Stop whose
    # STATE read failed saved nothing, the fault was forgotten, and the next genuine user turn
    # restarted the count)
    elif tp and (blocks is not None or cap == "open" or reset_unknown) and (will_block or had_state
                                                                            or cap == "open" or new_turn
                                                                            or reset_unknown):
        # a Stop whose state read failed loaded 0, None and [] above (the explicit false, or
        # the clean faulting Stop persisting its discovery); re-read
        # under the still-held lock and keep a stored boundary and pending list that read back, so a
        # transient fault does not overwrite them with 0 and an empty list (the reset-to-0 rescan
        # re-reported an already-reported old message once); a state still unreadable here is cleared to
        # boundary 0, its one-time recheck a disclosed residual
        if not state_ok and dfd is not None:
            cur = {}
            off2, tl2, pend2, ok2 = load_state(None, tp, cur, dfd)
            if ok2 and not cur.get("absent"):
                offset, tail, pending = off2, tl2, pend2
        saved = save(offset, tail, pending)  # keep the boundary, record the counter
    if will_block and not new_turn and tp and not saved:
        # this block could not be recorded in the own counter, so the next Stop could not cap (on
        # any Stop that is not an observed new turn, an absent field included; on a user-message
        # new turn too, since its unsaved boundary would re-arm the reset and let every Stop block; only an
        # explicit-false Stop, the platform's own new-turn statement, still blocks with an unrecorded count;
        # with no transcript_path no counter exists at all and the block stands, the disclosed residual above)
        cap = "open"
    if kept and not final_bad and cap is None:
        # an explicit-false Stop whose only violations lie in older messages that can no longer block: an
        # allow, but a loud one that counts them and names the first, like the unrecorded block above
        cap = "open"
    add(final_bad)
    add(earlier_bad)
    add(kept)
    if not bad:
        if unchecked and notes is not None:
            # a header stamp in a zone the hook cannot read passes, but not silently (a non-blocking note)
            notes.append(_unchecked_note(unchecked))
        return None
    shown = bad + ([f"... and {over[0]} more distinct violation(s) not listed"] if over[0] else [])
    if report is not None:
        report.extend(shown)
    total = len(bad) + over[0]
    claim = _first_claim(bad)
    utc = now.strftime('%Y-%m-%dT%H:%M:%SZ')
    el = fmt_elapsed_us(now_us - start_us) if start_us is not None else None

    def diagnose(kind):
        if diag is not None:
            diag.append(_one_line(f"stamp-truth-stop diag: {kind}, {total} claim(s), UTC now {utc}, elapsed "
                                  f"{el or 'unknown'}; first: {bad[0]}"))

    if cap == "open":
        # the hook's own consecutive-block counter is unusable (no usable recovery state, or a block
        # that could not be recorded in it), so a loop cannot be ruled out: fail OPEN, loudly, whatever the
        # transcript count says
        if notes is not None:
            notes.append(_claim_line(f"stamp-truth-stop: block count unknown; ALLOWED, {total} UNRESOLVED", claim))
        diagnose("fail-open allow")
        return None
    if cap == "cap":
        # defence in depth against a corrective loop the model cannot satisfy (a hook defect, say): allow,
        # loudly, instead of blocking a fourth consecutive time
        if notes is not None:
            notes.append(_claim_line(f"stamp-truth-stop: block cap hit ({BLOCK_CAP}); ALLOWED, {total} UNRESOLVED",
                                     claim))
        diagnose("capped allow")
        return None
    diagnose("block")
    # ONE line; the never-shortened core (BLOCK_PREFIX, the first violation's literal whole in a code
    # span, its compact offset, the unresolved count), then the remedy, the future-fact hint, the true elapsed
    # and UTC now, each only while the line stays within the soft cap
    more = f"; +{total - 1} more" if total > 1 else ""
    ahead = over_ahead[0] or any(_is_ahead(v) for v in bad)
    # a wrong footer that is not the claim shown would otherwise get no correction value until a
    # later block; `date` gives the time, not the elapsed. A footer past MAX_REPORTED counts too
    first = next((i for i, v in enumerate(bad) if _first_claim([v]) is not None), None)
    hidden_footer = el is not None and (over_footer[0] or any(_is_footer(v) for i, v in enumerate(bad)
                                                              if i != first))
    # a header stamp AHEAD, when it is the claim shown, gets the truncation rule in the hint's place: it claims
    # the current time, so the future-fact hint does not apply to it
    hint = TRUNCATE if first is not None and bad[first] in heads else HINT if ahead else ""
    return _fit(_claim_line(BLOCK_PREFIX, claim) + more,
                [REMEDY, hint, f"; elapsed now {el}" if hidden_footer else "", f"; UTC now {utc}"],
                MSG_CAP)


def _unchecked_note(unchecked):
    """The one-line systemMessage of a pass that left header stamps unchecked: the count and the first literal
    whole, verbatim, in a code span."""
    more = f" (+{len(unchecked) - 1} more)" if len(unchecked) > 1 else ""
    return _one_line(f"stamp-truth-stop: header stamp `{unchecked[0]}`{more} not checked: its zone could not be "
                     "matched to this hook's local zone; stamp in UTC or a numeric offset, or run the hook under "
                     "the TZ you stamp in")


def _is_footer(v):
    """Whether the violation string `v` is an elapsed-footer violation."""
    return v.startswith('"') and '" (last elapsed footer in ' in v


def _is_ahead(v):
    """Whether the violation string `v` is a timestamp or status stamp AHEAD of the clock (not a footer)."""
    return not v.startswith('"') and " min AHEAD" in v


def _first_claim(bad):
    """(literal, compact offset) of the FIRST violation in the violation strings `bad`, in report order (the
    final message first, in line order with its elapsed footer last, then earlier messages oldest first),
    whether it is a timestamp, a status stamp, or an elapsed footer; the literal is copied verbatim from `bad`
    (a footer's was whitespace-collapsed by check_message). A footer's offset also names the true
    elapsed (`+333m, true 03:27`). None when no string has a known shape."""
    for v in bad:
        for kind in ("timestamp ", "status stamp "):
            if v.startswith(kind) and " in " in v:
                lit, rest = v[len(kind):].split(" in ", 1)
                off = rest.split(": ", 1)[1].split(" of when", 1)[0] if ": " in rest else ""
                return lit, _short_off(off)
        if _is_footer(v):
            lit, rest = v[1:].split('" (last elapsed footer in ', 1)
            true_el, _, off = rest.partition("true elapsed when written was ")[2].partition(" (")
            return lit, f"{_short_off(off.rstrip(')'))}, true {true_el}"
    return None


def _short_off(text):
    """The compact offset: "280 min AHEAD" -> "+280m", "35 min BEHIND" -> "-35m"; any other text unchanged."""
    n, _, way = text.partition(" min ")
    if (n.isdigit() or n == "<1") and way in ("AHEAD", "BEHIND"):
        return f"{'+' if way == 'AHEAD' else '-'}{n}m"
    return text


def _claim_line(head, claim):
    """`head`, then the claim as ": `literal` offset", the literal WHOLE and verbatim (never shortened,
    whatever the length), on one line. No claim: `head` alone."""
    if claim is None:
        return _one_line(head)
    lit, off = claim
    return _one_line(f"{head}: `{lit}` {off}")


def _one_line(text):
    """`text` on one physical line, never cut: each line break (newline, carriage return, or any other
    str.splitlines boundary) becomes one space."""
    return " ".join(str(text).splitlines())


def _fit(core, extras, cap):
    """One line: `core` kept WHOLE (even past `cap`), then each of `extras` in priority order when the line still
    stays within `cap` characters with it; an extra that does not fit is SKIPPED and the later, possibly shorter,
    ones are still tried. An extra given as a tuple adds the first of its alternatives that fits, if any."""
    line = _one_line(core)
    for x in extras:
        for alt in (x if isinstance(x, tuple) else (x,)):
            alt = _one_line(alt)
            if len(line) + len(alt) <= cap:
                line += alt
                break
    return line


def _emit_line(text, *stream):
    """Write one line to `stream` (default stdout) and flush it. An output error fails OPEN: it is
    swallowed, and the stream's descriptor is pointed at /dev/null so the interpreter's exit flush cannot fail
    either, so the hook still exits 0. If that rescue fails too, the process ends at once with os._exit(0)
    (no flush is retried), since any later write or exit flush could fail the hook."""
    # a line meant for another stream (stderr) is written there or dropped, NEVER sent to stdout, the hook's
    # protocol channel: sys.stderr is None when descriptor 2 was closed at startup, and a None default once
    # read that as stdout
    s = stream[0] if stream else sys.stdout
    if s is None:
        return False
    try:
        print(text, file=s, flush=True)
        return True
    except Exception:
        try:
            fd = os.open(os.devnull, os.O_WRONLY | os.O_NONBLOCK)  # no blocking open anywhere
            try:
                os.dup2(fd, s.fileno())
            finally:
                os.close(fd)
        except Exception:
            os._exit(0)
        return False


def main(argv):
    try:
        self_test = len(argv) > 1 and argv[1] == "--self-test"
    except Exception:
        return 0  # an unusable argv fails open: exit 0 at once, evaluating nothing
    if self_test:
        return _self_test()
    try:
        if _is_worker():
            # the skip is never silent (stderr only, so worker output is never distorted)
            _emit_line("stamp-truth-stop: skipped, worker marker present (AIQT_HOOKS_WORKER=1 or a legacy spelling)",
                       sys.stderr)
            return 0
        buf = getattr(sys.stdin, "buffer", None)  # bytes; a text stream (the self-test) has no buffer
        payload = json.loads(buf.read() if buf is not None else sys.stdin.read())
        if not isinstance(payload, dict) or payload.get("agent_id"):
            return 0
        tp = payload.get("transcript_path") if isinstance(payload.get("transcript_path"), str) else None
        now = datetime.datetime.now(UTC)
        notes, diag = [], []
        # a block decision is written by evaluate() through this writer, under the state lock, and the
        # block's late-arrival pending entry is committed only when _emit_line reports a successful local
        # write (a refusal that never reached stdout must not excuse its arrival later)
        reason = evaluate(payload, now, lease_start(lease_file(), tp), notes=notes, diag=diag,
                          emit=lambda r: _emit_line(json.dumps({"decision": "block", "reason": r})))
    except Exception:
        return 0  # fail-open silently
    # ONE stdout line per Stop, then at most ONE different diagnostic line on stderr (see MESSAGES)
    if reason:
        pass  # already written by evaluate() above
    elif notes:
        _emit_line(json.dumps({"systemMessage": notes[0]}))  # an allow with a warning: visible to the user
    if (reason or notes) and diag:
        _emit_line(diag[0], sys.stderr)
    return 0


def _self_test():
    import importlib.util
    import inspect
    import io
    import shutil
    import struct
    import subprocess
    import tempfile
    import threading
    import unittest
    import unittest.mock
    import zoneinfo

    def iso(dt):
        return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")

    def lstamp(dt):
        loc = dt.astimezone()
        return f"[{loc.strftime('%Y-%m-%d %H:%M:%S')} {loc.tzname()}]"

    def ustamp(dt):
        return f"[{dt.strftime('%Y-%m-%dT%H:%M:%SZ')}]"

    # a message names its claim as `literal` then the compact offset, +Nm AHEAD or -Nm BEHIND
    AHEAD_IN, BEHIND_IN = "` +", "` -"

    def run_main(payload_text, env=None, argv=("stamp-truth-stop.py",), out=io.StringIO):
        # `out` makes the stdout main() sees (None: a descriptor closed at startup); its text is returned when
        # it has any
        old_in, old_out, old_env = sys.stdin, sys.stdout, dict(os.environ)
        sys.stdin = io.StringIO(payload_text) if isinstance(payload_text, str) else payload_text
        sys.stdout = out()
        try:
            for k in ("AIQT_HOOKS_WORKER", "ORCH_WORKER", "ORCH_VERIFY_OWNER", "CLAUDE_PROJECT_DIR"):
                os.environ.pop(k, None)
            os.environ.update(env or {})
            rc = main(list(argv) if isinstance(argv, tuple) else argv)
            return rc, getattr(sys.stdout, "getvalue", lambda: None)()
        finally:
            sys.stdin, sys.stdout = old_in, old_out
            os.environ.clear()
            os.environ.update(old_env)

    CHILD_HEAD = ("import importlib.util as u,datetime,os,time;os.environ['TZ']='EST5EDT,M3.2.0,M11.1.0';time.tzset();"
                  "s=u.spec_from_file_location('m',%r);m=u.module_from_spec(s);s.loader.exec_module(m);"
                  "UTC=datetime.timezone.utc\n" % os.path.abspath(__file__))

    def in_subprocess(expr, timeout):
        """Run `expr` (with module m loaded) in a fresh interpreter; return stdout, raising on timeout."""
        return subprocess.run([sys.executable, "-I", "-B", "-c", CHILD_HEAD + "print(%s)" % expr],
                              capture_output=True, text=True, timeout=timeout).stdout.strip()

    # A timing verdict compares the same code with itself on the same host, never with a wall-clock figure (a
    # 2.0 s ceiling in a sibling hook's self-test failed at 2.53 s on a slower CI runner). A GROWTH check times,
    # in a child, one run at GROWTH * n against GROWTH runs at n, so the two samples do the same work when the
    # pass is linear and span about the same time, and a preemption or load spike lands on both alike (sizes
    # interleaved, best of N); a bound on reading is checked as WORK (the bytes read and the records parsed, see
    # work()), which takes no timing at all. A wall-clock sample is a coin toss on a loaded host (a ~1 ms
    # baseline read 2.677x on a loaded 16-core host, and sound 0.1 s samples still read 2.7x at load ~50), so
    # growth() samples CPU time (time.process_time), which a preemption never advances, and retries with a
    # larger repetition multiplier, the same for both sizes, until every sample of the round it returns is at
    # least FLOOR seconds of measured work; a floor met only during a separate calibration round could rest
    # on a stalled clock read while the measured samples stayed in the noise. A run the cap cannot lift
    # above the floor is refused (cannot measure above the floor), never returned as sub-noise samples.
    # Before any sample the child allocates and frees one 4 MiB block: glibc's mmap threshold starts at
    # 128 KiB and adapts only when an mmapped block is freed, so a child whose module import left it
    # unadapted (a bytecode-cache load allocates less than a source compile) serves every larger
    # assembly from freshly mmapped pages, and the zero-fill faults, charged to CPU time, read as a
    # measured 2.3x large-size penalty on CORRECT code (measured: ratio 2.2 to 2.4 with a stale
    # __pycache__ present, 0.85 to 0.92 without one, same code); the warmup puts a child in the
    # adapted state, where repeated large blocks reuse heap pages, on either import path. That
    # adaptation, and so the warmup, holds under the DEFAULT allocator policy only: an ambient
    # MALLOC_* variable or GLIBC_TUNABLES entry pins glibc's thresholds and disables the dynamic
    # adjustment the warmup relies on (measured: healthy code with an inherited
    # MALLOC_TOP_PAD_=131072 false-REDs at 2.0 to 3.1x on a loaded host), so every timed child
    # launches with child_env(), which neutralizes ambient allocator settings.
    HANG_TIMEOUT = 120  # seconds: a child's hang guard only, far above any child's own run (a few seconds)
    GROWTH = 8
    LINEAR_LIMIT = 2.0  # GROWTH growth: about 1 when linear, about GROWTH when quadratic
    GROWTH_SRC = ("import json, tempfile\n"
                  "_pad = bytearray(4 << 20)\n"
                  "del _pad\n"
                  "GROWTH = %d\n"
                  "FLOOR = 0.1\n"
                  "def growth(n, run, reps):\n"
                  "    def sample(size, mult):\n"
                  "        t0 = time.process_time()\n"
                  "        for _k in range(mult * (GROWTH * n // size)):\n"
                  "            run(size)\n"
                  "        return time.process_time() - t0\n"
                  "    mult = 1\n"
                  "    while True:\n"
                  "        times = ([], [])\n"
                  "        for _ in range(reps):\n"
                  "            for size, out in zip((n, GROWTH * n), times):\n"
                  "                out.append(sample(size, mult))\n"
                  "        fastest = min(min(times[0]), min(times[1]))\n"
                  "        if fastest >= FLOOR:\n"
                  "            return min(times[0]), min(times[1])\n"
                  "        if mult >= 1 << 20:\n"
                  "            raise RuntimeError('cannot measure above the floor: the fastest sample is '\n"
                  "                               '%%.6f s at the multiplier cap' %% fastest)\n"
                  "        mult = min(max(mult * 2, int(mult * FLOOR / max(fastest, 1e-9)) + 1), 1 << 20)\n") % GROWTH

    def child_env():
        """The environment for a timed child: the parent's, minus every MALLOC_* variable and GLIBC_TUNABLES.
        An inherited allocator override (MALLOC_TOP_PAD_, MALLOC_MMAP_THRESHOLD_, MALLOC_TRIM_THRESHOLD_,
        MALLOC_MMAP_MAX_, a GLIBC_TUNABLES glibc.malloc.* entry) pins glibc's thresholds and disables the
        dynamic adaptation the GROWTH_SRC warmup relies on, so a timed verdict would rest on the operator's
        ambient allocator policy (measured: healthy code false-REDs at 2.0 to 3.1x under load); a timed
        child runs under the default policy only."""
        return {k: v for k, v in os.environ.items() if not k.startswith("MALLOC_") and k != "GLIBC_TUNABLES"}

    def growth_in_child(run_src, n, reps=5):
        """Time GROWTH runs of run(n) and one of run(GROWTH * n), where the source `run_src` defines run, in a
        fresh interpreter under HANG_TIMEOUT (sizes interleaved, best of `reps` each); return (small, large) in
        CPU seconds (time.process_time), every returned sample at least FLOOR. A child that fails (an assert
        in run included, and a run too cheap to measure above the floor) raises AssertionError with its
        stderr."""
        code = CHILD_HEAD + GROWTH_SRC + run_src + "print(json.dumps(growth(%d, run, %d)))\n" % (n, reps)
        r = subprocess.run([sys.executable, "-I", "-B", "-c", code], capture_output=True, text=True,
                           timeout=HANG_TIMEOUT, env=child_env())
        if r.returncode != 0:
            raise AssertionError(f"growth child failed ({r.returncode}): {r.stderr}")
        return json.loads(r.stdout.strip().splitlines()[-1])

    COUNTED_SRC = ("import gc, json, sys, tempfile, tracemalloc\n"
                   "GROWTH = %d\n"
                   "def counted(fn):\n"
                   "    lines, alloc, last = [0], [0], [0]\n"
                   "    def tracer(frame, event, arg):\n"
                   "        if frame.f_code.co_filename != m.__file__:\n"
                   "            return None\n"
                   "        frame.f_trace_opcodes = True\n"
                   "        cur = tracemalloc.get_traced_memory()[0]\n"
                   "        if cur > last[0]:\n"
                   "            alloc[0] += cur - last[0]\n"
                   "        last[0] = cur\n"
                   "        if event == 'line':\n"
                   "            lines[0] += 1\n"
                   "        return tracer\n"
                   "    gc.disable()\n"
                   "    tracemalloc.start()\n"
                   "    last[0] = tracemalloc.get_traced_memory()[0]\n"
                   "    sys.settrace(tracer)\n"
                   "    try:\n"
                   "        fn()\n"
                   "    finally:\n"
                   "        sys.settrace(None)\n"
                   "        tracemalloc.stop()\n"
                   "        gc.enable()\n"
                   "    return lines[0], alloc[0]\n") % GROWTH

    def counted_in_child(setup_src, n):
        """Count, in a fresh interpreter, the WORK of one fn(n) and one fn(GROWTH * n), where `setup_src`
        defines fn: the line events run in this module's frames and the bytes newly allocated (tracemalloc,
        sampled at every opcode of those frames, so a join's result is counted before its inputs are freed).
        Returns (lines_small, alloc_small, lines_large, alloc_large); no clock is read, so load never moves
        the counts: line counts are exact, and allocated-byte counts are approximately stable (about 1
        percent of jitter with the child's random hash seed, far inside LINEAR_LIMIT). Counting sees
        Python-frame steps and allocations only; work inside one C call that allocates nothing is invisible
        to it (a C-level rescan of a growing buffer passes the counts), so every counted test keeps a CPU-clock growth check beside it. A child that
        fails raises AssertionError with its stderr."""
        code = CHILD_HEAD + COUNTED_SRC + setup_src + \
            "print(json.dumps(counted(lambda: fn(%d)) + counted(lambda: fn(GROWTH * %d))))\n" % (n, n)
        r = subprocess.run([sys.executable, "-I", "-B", "-c", code], capture_output=True, text=True,
                           timeout=HANG_TIMEOUT)
        if r.returncode != 0:
            raise AssertionError(f"counted child failed ({r.returncode}): {r.stderr}")
        return json.loads(r.stdout.strip().splitlines()[-1])

    def work(fn, *args):
        """Call fn(*args) under a test-only count of its reading work; return (result, bytes os.pread returned,
        the size of every text json.loads parsed). The hook itself is unchanged: both are restored after."""
        read, parsed, pread, loads = [0], [], os.pread, json.loads

        def counting_pread(fd, n, off):
            data = pread(fd, n, off)
            read[0] += len(data)
            return data

        def counting_loads(text, *a, **k):
            parsed.append(len(text))
            return loads(text, *a, **k)
        os.pread, json.loads = counting_pread, counting_loads
        try:
            return fn(*args), read[0], parsed
        finally:
            os.pread, json.loads = pread, loads

    MIN = datetime.timedelta(minutes=1)

    class T(unittest.TestCase):
        def setUp(self):
            # Pin the zone (test hermeticity): a POSIX TZ string needs no tzdata on the host.
            self._env = {k: os.environ.get(k) for k in ("TZ", "AIQT_LEASE_FILE", "ORCH_LEASE_FILE",
                                                         "XDG_RUNTIME_DIR", "CLAUDE_PROJECT_DIR")}
            for k in ("AIQT_LEASE_FILE", "ORCH_LEASE_FILE", "CLAUDE_PROJECT_DIR"):
                os.environ.pop(k, None)
            os.environ["TZ"] = "EST5EDT,M3.2.0,M11.1.0"
            time.tzset()
            base = "/dev/shm" if os.path.isdir("/dev/shm") else None
            self.tmp = tempfile.mkdtemp(prefix="clk.", dir=base)
            os.environ["XDG_RUNTIME_DIR"] = self.tmp
            self.sdir = os.path.join(self.tmp, "state")
            self.tr = os.path.join(self.tmp, "t.jsonl")
            self.now = datetime.datetime(2026, 9, 23, 17, 45, 0, tzinfo=UTC)
            self.start = datetime.datetime(2026, 9, 23, 14, 18, 0, tzinfo=UTC)  # elapsed 03:27

        def tearDown(self):
            shutil.rmtree(self.tmp, ignore_errors=True)
            for k, v in self._env.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v
            time.tzset()

        def write(self, entries, mode="w"):
            if mode == "w":  # a fresh transcript path: a real transcript is append-only
                self.tr = os.path.join(self.tmp, f"t{time.monotonic_ns()}.jsonl")
            with open(self.tr, mode) as f:
                for e in entries:
                    f.write((e if isinstance(e, str) else json.dumps(e)) + "\n")

        def user(self, text, ts=None, **extra):
            e = {"type": "user", "timestamp": iso(ts or self.now), "message": {"role": "user", "content": text}}
            e.update(extra)
            return e

        def asst(self, text, ts=None, **extra):
            e = {"type": "assistant", "timestamp": iso(ts or self.now),
                 "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}
            e.update(extra)
            return e

        def block_entry(self):
            return {"type": "user", "timestamp": iso(self.now),
                    "message": {"role": "user", "content": "Stop hook feedback:\n" + BLOCK_PREFIX + ": ..."}}

        def ev(self, entries=None, sdir=None, now=None, **extra):
            if entries is not None:
                self.write(entries)
            payload = {"transcript_path": self.tr, "hook_event_name": "Stop", "stop_hook_active": False}
            payload.update(extra)
            self.report, self.diag = [], []
            return evaluate(payload, now or self.now, self.start, sdir or self.sdir, report=self.report,
                            diag=self.diag)

        def final(self, text, now=None):
            self.report, self.diag = [], []
            return evaluate({"last_assistant_message": text}, now or self.now, self.start, self.sdir,
                            report=self.report, diag=self.diag)

        def rep(self):
            # the full violation list behind the last ev() or final() (the one-line reason keeps only
            # the first rejected timestamp)
            return "\n".join(self.report)

        def seed(self, blocks=0, sdir=None):
            # the recovery state an earlier Stop of this hook leaves for the transcript (under
            # stop_hook_active an ABSENT state is an unknown count and fails open, so a test of the corrective
            # loop's other rules starts from the state the loop's own first block would have written)
            self.assertTrue(save_state(sdir or self.sdir, self.tr, 0, None, [], blocks))

        def key(self, tr=None, sdir=None, make=False):
            # the state FILE of a transcript, inside its own private state subdirectory (made 0700 when
            # `make`, with a private root)
            sub = os.path.join(sdir or self.sdir, state_subdir(tr or self.tr))
            if make:
                os.makedirs(sub, 0o700, exist_ok=True)
                os.chmod(os.path.dirname(sub), 0o700)
                os.chmod(sub, 0o700)
            return os.path.join(sub, STATE_FILE)

        def state_files(self, sdir):
            # every existing per-transcript state file under the state root `sdir`
            out = []
            for name in os.listdir(sdir) if os.path.isdir(sdir) else ():
                p = os.path.join(sdir, name, STATE_FILE)
                if os.path.isfile(p):
                    out.append(p)
            return out

        # -- AHEAD: every zoned claim anywhere --
        def test_correct_local_stamp_passes(self):
            self.assertIsNone(self.ev([self.user("go"), self.asst(f"{lstamp(self.now)} done.")]))

        def test_correct_utc_stamp_and_elapsed_pass(self):
            txt = f"{ustamp(self.now)} merged.\nSession elapsed 03:27, 0 compactions"
            self.assertIsNone(self.ev([self.user("go"), self.asst(txt)]))

        def test_stamp_30_min_ahead_blocks(self):
            r = self.ev([self.user("go"), self.asst(f"{lstamp(self.now + 30 * MIN)} x")])
            self.assertIn("+30m", r)
            self.assertTrue(r.startswith(BLOCK_PREFIX))
            self.assertIn(f"{BLOCK_PREFIX}: `{lstamp(self.now + 30 * MIN)[1:-1]}` +30m", r)
            # the true values are on the one stderr diagnostic line, not in the systemMessage
            self.assertIn("UTC now 2026-09-23T17:45:00Z", self.diag[0])

        def test_status_label_future_blocks(self):
            # every stamp is checked, not only a message-leading one; an earlier version passed 'Status: [future]'
            self.assertIn("+280m", self.final("Status: [2026-09-23T22:25Z] done."))

        def test_unbracketed_local_ahead_blocks(self):
            # an unbracketed console stamp is checked too; an earlier version never checked it
            self.assertIn("+280m", self.final("2026-09-23 18:25 EDT starting phase 3"))
            self.assertIn("+280m", self.final("progress at 2026-09-23 18:25:00 EDT, fine"))
            self.assertIn("+280m", self.final("2026-09-23 18:25:02 EDT | 2026-09-23T22:25:02Z | x"))

        def test_stamp_after_other_text_blocks(self):
            # a stamp after other text is still checked; an earlier leading-only check was evaded by any prefix
            self.assertIn("+300m", self.final("<thinking>checking clock</thinking>\n"
                                                      "[2026-09-23 22:45:00 UTC] Status update."))

        def test_long_emphasis_prefix_blocks(self):
            # the scan has no fixed window; an earlier 128-character window hid a stamp after a long permitted prefix
            self.assertIn(AHEAD_IN, self.final("***" + " " * 128 + "[2026-09-23T22:25Z]"))

        def test_numeric_and_spaced_offsets(self):
            self.assertIsNone(self.final("[2026-09-23 22:45 +05] ok"))
            self.assertIsNone(self.final("[2026-09-23 23:15 +05:30] ok"))
            self.assertIn("+300m", self.final("[2026-09-23 13:45 -09] x"))
            self.assertIn("+300m", self.final("at 2026-09-23T13:45-0900 x"))
            os.environ["TZ"] = "<+05>-5"
            time.tzset()
            self.assertIsNone(self.final(f"{lstamp(self.now)} ok"))

        def test_fractional_seconds(self):
            self.assertIn("+280m", self.final("[2026-09-23T22:25:00.000Z] x"))
            self.assertIsNone(self.final("[2026-09-23T17:44:59.123456789Z] x"))

        def test_zoneless_and_foreign_abbreviation_mid_line_ignored(self):
            self.assertIsNone(self.final("the job will run 2026-09-23 22:25 and 2026-09-24T01:00"))
            self.assertIsNone(self.final("their office shows 2026-09-23 22:25 PDT"))

        def test_status_foreign_abbreviation_fails_open(self):
            # in an earlier version a status stamp whose abbreviation is not local was UNVERIFIABLE and blocked; a
            # claim that cannot be converted cannot be evaluated, so it fails open (a disclosed MISS)
            self.assertIsNone(self.final("[2026-09-23 13:45:00 PDT] x"))
            self.assertIsNone(self.final("[2026-09-24 09:00 PDT] deploy scheduled"))

        def test_dst_fold_deterministic(self):
            # 2026-11-01 01:30 occurs twice in EST5EDT: EDT = 05:30Z, EST = 06:30Z
            t = datetime.datetime(2026, 11, 1, 5, 30, tzinfo=UTC)
            self.assertIsNone(self.final("[2026-11-01 01:30 EDT] a", t))
            self.assertIn("+60m", self.final("[2026-11-01 01:30 EST] a", t))

        # -- America/Toronto abbreviations through the zone database, with a host process zone that is not it --
        def utc_process_zone(self):
            os.environ["TZ"] = "UTC0"  # the host zone; tearDown restores the pinned zone
            time.tzset()
            self.assertIsNotNone(zoneinfo.ZoneInfo(LOCAL_ZONE))

        def assertReads(self, vectors):
            for text, want in vectors:
                got = claim_us(_CLAIM_RE.search(text))
                self.assertEqual(got, None if want is None else to_us(want), text)

        def notes_of(self, text, now):
            notes = []
            r = evaluate({"last_assistant_message": text}, now, self.start, self.sdir, notes=notes)
            return r, notes

        def test_toronto_abbreviation_accepted(self):
            self.utc_process_zone()
            now = datetime.datetime(2026, 11, 4, 21, 14, 35, tzinfo=UTC)
            self.assertEqual(self.notes_of("[2026-11-04 16:14:35 EST] directive applied", now), (None, []))
            self.assertEqual(self.notes_of("[2026-09-23 13:45:00 EDT] x", self.now), (None, []))
            self.assertIn("` +30m", self.final("[2026-11-04 16:44:35 EST] x", now))
            self.assertIn(BEHIND_IN, self.final("[2026-11-04 13:00 EST] x", now))

        def test_console_prefix_header_checked_under_any_process_zone(self):
            # the CONSOLE PREFIX line clock-inject.py adds ([YYYY-MM-DD HH:MM EST|EDT], America/Toronto, floored to
            # the minute) is checked as a header stamp whatever TZ this hook runs under, never left as a note
            now = datetime.datetime(2026, 11, 22, 1, 35, 38, tzinfo=UTC)
            for tz in ("UTC0", "JST-9", "<+05>-5", "EST5EDT,M3.2.0,M11.1.0"):
                os.environ["TZ"] = tz
                time.tzset()
                self.assertEqual(self.notes_of("[2026-11-21 20:35 EST] outcome", now), (None, []), tz)
                r = self.final("[2026-11-21 20:36 EST] outcome", now)  # the minute rounded up is refused
                self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `2026-11-21 20:36 EST` +<1m"), (tz, r))

        def test_toronto_wrong_abbreviation_not_checked(self):
            # a wrong Toronto abbreviation cannot be converted, so it fails open as before (a header gets the note)
            self.utc_process_zone()
            now = datetime.datetime(2026, 11, 4, 21, 14, 35, tzinfo=UTC)
            r, notes = self.notes_of("[2026-11-04 16:14:35 EDT] x", now)
            self.assertIsNone(r)
            self.assertEqual(len(notes), 1, notes)
            self.assertIn("`2026-11-04 16:14:35 EDT` not checked", notes[0])
            self.assertIsNone(self.final("[2026-07-01 08:00 EST] x"))
            # only EST and EDT count for LOCAL_ZONE: its historical LMT stays unconverted
            self.assertIsNone(self.final("[1890-01-01 00:00 LMT] x"))
            self.assertIsNone(self.final("their office shows 2026-11-04 16:14:35 EDT", now))
            self.assertReads((("2026-11-04 16:14:35 EDT", None), ("2026-07-01 08:00 EST", None),
                              ("1890-01-01 00:00 LMT", None)))

        def test_toronto_spring_change_2026(self):
            # 2026-03-08 07:00Z: 02:00 EST becomes 03:00 EDT, so 02:00:00 to 02:59:59 does not occur
            self.utc_process_zone()
            t = lambda *a: datetime.datetime(2026, 3, 8, *a, tzinfo=UTC)
            self.assertReads((("2026-03-08 01:59:59 EST", t(6, 59, 59)), ("2026-03-08 03:00:00 EDT", t(7, 0, 0)),
                              ("2026-03-08 03:00:01 EDT", t(7, 0, 1)), ("2026-03-08 01:59:59 EDT", None),
                              ("2026-03-08 03:00:00 EST", None), ("2026-03-08 02:00:00 EST", None),
                              ("2026-03-08 02:00:00 EDT", None), ("2026-03-08 02:30 EST", None),
                              ("2026-03-08 02:59:59 EDT", None)))
            self.assertIsNone(self.final("[2026-03-08 03:00:00 EDT] x", t(7, 0, 0)))
            r, notes = self.notes_of("[2026-03-08 02:30 EDT] x", t(7, 0, 0))
            self.assertIsNone(r)
            self.assertIn("`2026-03-08 02:30 EDT` not checked", notes[0])

        def test_toronto_autumn_change_2026(self):
            # 2026-11-01 06:00Z: 02:00 EDT becomes 01:00 EST, so 01:00:00 to 01:59:59 occurs twice
            self.utc_process_zone()
            t = lambda *a: datetime.datetime(2026, 11, 1, *a, tzinfo=UTC)
            self.assertReads((("2026-11-01 00:59:59 EDT", t(4, 59, 59)), ("2026-11-01 01:00:00 EDT", t(5, 0, 0)),
                              ("2026-11-01 01:30 EDT", t(5, 30)), ("2026-11-01 01:59:59 EDT", t(5, 59, 59)),
                              ("2026-11-01 01:00:00 EST", t(6, 0, 0)), ("2026-11-01 01:00:01 EST", t(6, 0, 1)),
                              ("2026-11-01 01:30 EST", t(6, 30)), ("2026-11-01 02:00:00 EST", t(7, 0, 0)),
                              ("2026-11-01 00:59:59 EST", None), ("2026-11-01 02:00:00 EDT", None)))
            self.assertIsNone(self.final("[2026-11-01 01:30 EDT] a", t(5, 30)))
            self.assertIn("+60m", self.final("[2026-11-01 01:30 EST] a", t(5, 30)))

        def test_utc_and_offset_forms_unchanged_under_utc_process_zone(self):
            self.utc_process_zone()
            t = datetime.datetime(2026, 11, 4, 21, 14, 35, tzinfo=UTC)
            self.assertReads((("2026-11-04T21:14:35Z", t), ("2026-11-04 21:14:35 Z", t),
                              ("2026-11-04 21:14:35 UTC", t), ("2026-11-04 21:14:35 GMT", t),
                              ("2026-11-04 16:14:35-05:00", t), ("2026-11-04 16:14:35 -0500", t),
                              ("2026-11-04 17:14:35 -04", t), ("2026-11-05 02:14:35 +05", t)))
            self.assertIsNone(self.final("[2026-11-04T21:14:35Z] x", t))
            self.assertIsNone(self.final("[2026-11-04 16:14:35 -05:00] x", t))

        def test_process_zone_reading_keeps_precedence(self):
            # a process zone whose abbreviation is also EST keeps its own reading, as before LOCAL_ZONE was added
            os.environ["TZ"] = "EST-10"
            time.tzset()
            self.assertReads((("2026-11-05 07:14:35 EST", datetime.datetime(2026, 11, 4, 21, 14, 35, tzinfo=UTC)),))
            # so under that zone the true Toronto CONSOLE PREFIX reads 15 hours old, and a header refusal follows;
            # the docstring and README state this precedence rather than "under any TZ"
            now = datetime.datetime(2026, 11, 22, 1, 35, 38, tzinfo=UTC)
            self.assertIn(BEHIND_IN, self.final("[2026-11-21 20:35 EST] outcome", now))
            self.assertIsNone(self.final("the run ended 2026-11-21 22:35 EST", now))  # mid-line: no BEHIND check

        def test_missing_zone_entry_keeps_process_zone_only(self):
            self.utc_process_zone()
            g = globals()
            old = g["LOCAL_ZONE"]
            g["LOCAL_ZONE"] = "Nowhere/Missing_Zone"
            try:
                now = datetime.datetime(2026, 11, 4, 21, 14, 35, tzinfo=UTC)
                r, notes = self.notes_of("[2026-11-04 16:14:35 EST] x", now)
                self.assertIsNone(r)
                self.assertIn("not checked", notes[0])
                self.assertIsNone(self.final("[2026-11-04 21:14:35 UTC] x", now))
                self.assertEqual(_zone_readings(2026, 11, 4, 16, 14, 35), [])
            finally:
                g["LOCAL_ZONE"] = old

        def damaged_zone(self, exc, method=None):
            """A stand-in for zoneinfo.ZoneInfo with a present but damaged LOCAL_ZONE file: building the zone
            raises `exc` (method None), or the named conversion (utcoffset, fromutc or tzname) does."""
            zone = zoneinfo.ZoneInfo(LOCAL_ZONE)

            class Damaged(datetime.tzinfo):
                def call(self, name, dt):
                    if name == method:
                        raise exc("damaged zone data")
                    return getattr(zone, name)(dt.replace(tzinfo=zone))

                def utcoffset(self, dt):
                    return self.call("utcoffset", dt)

                def dst(self, dt):
                    return self.call("dst", dt)

                def tzname(self, dt):
                    return self.call("tzname", dt)

                def fromutc(self, dt):
                    return self.call("fromutc", dt).replace(tzinfo=self)

            def build(key):
                if method is None:
                    raise exc("damaged zone data")
                return Damaged()
            return build

        def truncated_zone(self):
            """Point the zone search path at a copy of the LOCAL_ZONE file cut to half its length, a real damaged
            TZif file (loading it raises struct.error, neither ValueError nor OSError); the search path and the
            zone cache are restored afterwards."""
            src = next((os.path.join(d, LOCAL_ZONE) for d in zoneinfo.TZPATH
                        if os.path.isfile(os.path.join(d, LOCAL_ZONE))), None)
            self.assertIsNotNone(src, "no LOCAL_ZONE file on the zone search path")
            with open(src, "rb") as f:
                data = f.read()
            zdir = os.path.join(self.tmp, "zoneinfo")
            os.makedirs(os.path.dirname(os.path.join(zdir, LOCAL_ZONE)))
            with open(os.path.join(zdir, LOCAL_ZONE), "wb") as f:
                f.write(data[:len(data) // 2])
            old = zoneinfo.TZPATH

            def restore():
                zoneinfo.reset_tzpath(to=old)
                zoneinfo.ZoneInfo.clear_cache()
            self.addCleanup(restore)
            zoneinfo.reset_tzpath(to=[zdir])
            zoneinfo.ZoneInfo.clear_cache()  # a cached LOCAL_ZONE would hide the damaged file
            with self.assertRaises(struct.error):
                zoneinfo.ZoneInfo(LOCAL_ZONE)

        def assert_toronto_off(self, now, est):
            # Toronto acceptance is off and every reading and refusal without it still holds
            self.assertIn("` +105m", self.final("[2026-11-04T23:00Z] x", now))
            self.assertIn(BEHIND_IN, self.final("[2026-11-04T19:00Z] x", now))
            self.assertIn("` +30m", self.final("[2026-11-05 06:44:35 JST] x", now))
            r, notes = self.notes_of(est, now)
            self.assertIsNone(r)
            self.assertIn("not checked", notes[0])
            self.assertIsNone(self.final("the deploy ran at 2026-11-04 16:44:35 EST yesterday", now))
            self.assertEqual(_zone_readings(2026, 11, 4, 16, 14, 35), [])
            rc, out = run_main(json.dumps({"last_assistant_message": "[2999-01-01T00:00Z] x"}),
                               {"AIQT_LEASE_FILE": os.path.join(self.tmp, "absent.md")})
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out)["decision"], "block")

        def test_damaged_zone_never_fails_open(self):
            # a corrupt, truncated or unreadable zone file can raise any error, at construction or in a conversion
            os.environ["TZ"] = "JST-9"  # a process zone that is not Toronto, so the fallback is visible
            time.tzset()
            now = datetime.datetime(2026, 11, 4, 21, 14, 35, tzinfo=UTC)
            est = "[2026-11-04 16:14:35 EST] x"
            self.assertEqual(self.notes_of(est, now), (None, []))  # the control: an undamaged zone checks it
            self.assertIn("` +30m", self.final("the deploy ran at 2026-11-04 16:44:35 EST yesterday", now))
            for exc in (ValueError, OSError, struct.error):
                for method in (None, "utcoffset", "fromutc", "tzname"):
                    with self.subTest(exc=exc.__name__, method=method), \
                            unittest.mock.patch.object(zoneinfo, "ZoneInfo", self.damaged_zone(exc, method)):
                        self.assert_toronto_off(now, est)

        def test_truncated_zone_file_never_fails_open(self):
            # a real half-truncated LOCAL_ZONE file, loaded through the zone search path
            os.environ["TZ"] = "JST-9"
            time.tzset()
            now = datetime.datetime(2026, 11, 4, 21, 14, 35, tzinfo=UTC)
            est = "[2026-11-04 16:14:35 EST] x"
            self.assertEqual(self.notes_of(est, now), (None, []))  # the control: the intact file checks it
            self.truncated_zone()
            self.assert_toronto_off(now, est)

        # -- bounded prune enumeration --
        def test_prune_enumeration_bounds(self):
            class Entries:
                def __init__(self, count):
                    self.count, self.visited = count, 0

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    pass

                def __iter__(self):
                    for i in range(self.count):
                        self.visited += 1
                        yield type("Entry", (), {"name": f"{i:064x}.d"})()
            os.mkdir(self.sdir, 0o700)
            entries = Entries(PRUNE_ENTRIES + 100)
            with unittest.mock.patch.object(os, "scandir", return_value=entries):
                self.assertEqual(prune_state(self.sdir, now_ns=0), 0)
            self.assertEqual(entries.visited, PRUNE_ENTRIES + 1)  # listing stops one past the cap
            # the stop at the cap is not silent: a caller's notes receive one line naming the dir and the limit
            for count, want in ((PRUNE_ENTRIES + 1, 1), (PRUNE_ENTRIES, 0)):
                notes = []
                with unittest.mock.patch.object(os, "scandir", return_value=Entries(count)):
                    self.assertEqual(prune_state(self.sdir, now_ns=0, notes=notes), 0)
                self.assertEqual(len(notes), want, count)
            notes = []
            with unittest.mock.patch.object(os, "scandir", return_value=Entries(PRUNE_ENTRIES + 1)):
                prune_state(self.sdir, now_ns=0, notes=notes)
            self.assertEqual(notes, [_prune_full_note(self.sdir)])
            self.assertIn(self.sdir, notes[0])
            self.assertIn(str(PRUNE_ENTRIES), notes[0])
            self.assertNotIn("\n", notes[0])
            sub = os.path.join(self.sdir, "a" * 64 + ".d")
            os.mkdir(sub, 0o700)
            for i in range(PRUNE_CHILDREN + 1):
                with open(os.path.join(sub, str(i)), "w"):
                    pass
            os.utime(sub, ns=(0, 0))
            # a stale subdirectory over the child cap is skipped whole, never partially deleted
            self.assertEqual(prune_state(self.sdir, now_ns=PRUNE_AGE_NS + 1), 0)
            self.assertEqual(len(os.listdir(sub)), PRUNE_CHILDREN + 1)
            os.unlink(os.path.join(sub, "0"))
            os.utime(sub, ns=(0, 0))
            # at the cap it is removed as before
            self.assertEqual(prune_state(self.sdir, now_ns=PRUNE_AGE_NS + 1), 1)
            self.assertFalse(os.path.exists(sub))
            self.assertEqual((PRUNE_ENTRIES, PRUNE_CHILDREN), (16384, 64))

        def test_prune_note_reaches_the_stop(self):
            # the Stop that creates a transcript's subdirectory and then meets the root limit carries the note
            g = globals()
            old = g["PRUNE_ENTRIES"]
            g["PRUNE_ENTRIES"] = 2
            try:
                os.mkdir(self.sdir, 0o700)
                for i in range(3):
                    os.mkdir(os.path.join(self.sdir, f"{i:064x}.d"), 0o700)
                self.write([self.user("go"), self.asst("clean")])
                notes = []
                self.assertIsNone(evaluate({"transcript_path": self.tr, "hook_event_name": "Stop",
                                            "stop_hook_active": False, "last_assistant_message": "clean"},
                                           self.now, self.start, self.sdir, notes=notes))
                self.assertEqual(notes, [_prune_full_note(self.sdir)])
                self.assertEqual(len(os.listdir(self.sdir)), 4)  # nothing removed
            finally:
                g["PRUNE_ENTRIES"] = old

        # -- the alternate copy's table, suffix, past-event and footer-prose exemptions are not adopted --
        def test_alternate_exemptions_not_adopted(self):
            # each of these passed with one of the alternate copy's four exemptions and is blocked here, as before
            now = datetime.datetime(2026, 11, 22, 3, 0, 30, tzinfo=UTC)
            stamp = "2099-01-01T00:00:00Z"
            for text in ("- " + stamp + " due: cert rotation", stamp + " scheduled release",
                         "- " + stamp + ": certificate rotation",
                         "| Due |\n| --- |\n| " + stamp + " |",
                         "| Checked by worker |\n| --- |\n| " + stamp + " |",
                         "[2020-01-01T00:00:00Z] service launched",
                         "[" + stamp + "] service launched", "Session elapsed 99:00",
                         "total session elapsed: 14:30 across workers", "Timeout (session: 30m)"):
                self.assertIsNotNone(self.final(text), text)
            for text in ("[2026-11-22T05:00Z] Scheduled jobs all finished",
                         "[2026-11-22 00:00 EST] scheduled the follow-up; tests pass",
                         "[2026-11-22T05:00Z] Due: nothing outstanding, all done",
                         "Next step | Note\n--- | ---\n[2026-11-22T05:00Z] all done | x",
                         "[2026-11-22T01:00Z] Build released, tests pass",
                         "Session elapsed 09:00 (limit 12:00)", "(session: 9h) 3 workers idle"):
                self.assertIsNotNone(self.final(text, now), text)
            # the header keeps its zero AHEAD tolerance with a past-event word after it
            for text in ("[2026-11-22T03:01Z] Fix deployed to staging", "[2026-11-21 22:01 EST] Hotfix released"):
                r = self.final(text, now)
                self.assertIsNotNone(r, text)
                self.assertIn("+<1m", r, text)

        # -- the alternate copy's twelve extra scheduling words are not keywords here --
        def test_alternate_schedule_words_not_adopted(self):
            # each would exempt a mid-line future time this hook blocks ("the window opens T" is a case of
            # test_header_stamp_ahead_by_any_amount_blocks), so they stay out until the maintainers decide
            stamp = "2099-01-01T00:00:00Z"
            for prefix in ("revisit", "retry after", "maintenance window starts", "embargo lifts",
                           "follow-up check", "the maintainer returns on", "Release starts at",
                           "CI will rerun at", "I will check back at", "Standup moved to", "Rate limit resets",
                           "The maintenance window is", '{"run_at":'):
                text = prefix + " " + stamp
                self.assertIsNotNone(self.final(text), text)
            self.assertEqual(SCHED_KEYWORDS, ("due", "deadline", "expir", "until", "next", "scheduled", "not before",
                                              "not-before", "eta", "planned", "target date", "target:", "by ",
                                              "through", "valid"))

        # -- a clean pass outside the loop seeds the counter ONLY, so another hook's loop is capped --
        def test_clean_pass_seeds_counter_only(self):
            self.write([self.asst("clean") for _ in range(300)])
            self.assertIsNone(self.ev(last_assistant_message="clean"))
            extra = {}
            offset, tail, pending, ok = load_state(self.sdir, self.tr, extra)
            self.assertTrue(ok)
            self.assertEqual(extra["blocks"], 0)
            # the boundary stays the one loaded with no state, so the next Stop re-reads the turn as without state
            self.assertEqual((offset, tail, pending), (0, None, []))
            self.assertFalse(extra["reset"] or extra["unknown"])
            for count in range(1, BLOCK_CAP + 1):
                self.assertIsNotNone(self.ev(stop_hook_active=True,
                                            last_assistant_message="heartbeat: 2099-01-01T00:00Z"))
            self.assertIsNone(self.ev(stop_hook_active=True,
                                     last_assistant_message="heartbeat: 2099-01-01T00:00Z"))

        # -- the seed keeps every block the no-state path makes (QA finding: a seeded END boundary dropped one) --
        def test_clean_pass_seed_keeps_no_state_recheck(self):
            # the final is 20 minutes behind: inside the 30-minute final tolerance at Stop 1, but at a later Stop
            # of the same turn it is an earlier message with the 10-minute tolerance, which the hook with NO
            # saved state re-reads from offset 0 and blocks; the seed written at Stop 1 must keep that block
            m1 = "[2026-09-23 13:25 EDT] outcome: done"
            feedback = self.user("Stop hook feedback:\nstatus-header hook: your summary lacks a status header")
            for first in (None, False):  # Stop 1 omits the field, or sends an explicit false
                with self.subTest(first=first):
                    self.write([self.user("go", self.now - datetime.timedelta(minutes=40)), self.asst(m1)])
                    p1 = {"transcript_path": self.tr, "hook_event_name": "Stop", "last_assistant_message": m1}
                    if first is not None:
                        p1["stop_hook_active"] = first
                    self.assertIsNone(evaluate(p1, self.now, self.start, self.sdir))
                    extra = {}
                    self.assertEqual(load_state(self.sdir, self.tr, extra)[:3], (0, None, []))
                    self.assertEqual(extra["blocks"], 0)
                    self.write([feedback, self.asst("summary fixed")], mode="a")
                    p2 = {"transcript_path": self.tr, "hook_event_name": "Stop",
                          "last_assistant_message": "summary fixed"}  # Stop 2 omits the field
                    r = evaluate(p2, self.now, self.start, self.sdir)
                    self.assertIsNotNone(r)
                    self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `2026-09-23 13:25 EDT` -20m"), r)
            # the same two Stops with no state saved between them (the base path) block identically
            self.write([self.user("go", self.now - datetime.timedelta(minutes=40)), self.asst(m1), feedback,
                        self.asst("summary fixed")])
            r = evaluate({"transcript_path": self.tr, "hook_event_name": "Stop",
                          "last_assistant_message": "summary fixed"}, self.now, self.start, self.sdir)
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `2026-09-23 13:25 EDT` -20m"), r)

        # -- a clean explicit-true pass over the seed writes nothing, so a later Stop re-reads from 0 (QA minor) --
        def test_clean_true_pass_over_seed_keeps_offset_0(self):
            # pins the docstring's statement: Stop 1 seeds (counter 0, OFFSET 0); Stop 2, a clean explicit-true
            # pass, saves nothing over that seed, so Stop 3 (the field omitted or explicitly false) re-reads
            # Stop 1's final message as an earlier message and refuses it (-20m); with NO state before Stop 2
            # its pass saves the scanned end instead, and Stop 3 passes
            m1 = "[2026-09-23 13:25 EDT] outcome: done"
            feedback = self.user("Stop hook feedback:\nstatus-header hook: your summary lacks a status header")
            for seeded in (True, False):
                for first in (None, False):
                    for third in (None, False):
                        with self.subTest(seeded=seeded, first=first, third=third):
                            self.write([self.user("go", self.now - datetime.timedelta(minutes=40)), self.asst(m1)])
                            p1 = {"transcript_path": self.tr, "hook_event_name": "Stop",
                                  "last_assistant_message": m1}
                            if first is not None:
                                p1["stop_hook_active"] = first
                            self.assertIsNone(evaluate(p1, self.now, self.start, self.sdir))
                            if not seeded:
                                os.remove(self.key())
                            self.write([feedback, self.asst("summary fixed")], mode="a")
                            p2 = {"transcript_path": self.tr, "hook_event_name": "Stop",
                                  "stop_hook_active": True, "last_assistant_message": "summary fixed"}
                            self.assertIsNone(evaluate(p2, self.now, self.start, self.sdir))
                            extra = {}
                            loaded = load_state(self.sdir, self.tr, extra)
                            if seeded:
                                self.assertEqual(loaded[:3], (0, None, []))
                                self.assertEqual(extra["blocks"], 0)
                            else:
                                self.assertGreater(loaded[0], 0)
                            p3 = {"transcript_path": self.tr, "hook_event_name": "Stop",
                                  "last_assistant_message": "summary fixed"}
                            if third is not None:
                                p3["stop_hook_active"] = third
                            r = evaluate(p3, self.now, self.start, self.sdir)
                            if seeded:
                                self.assertIsNotNone(r)
                                self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `2026-09-23 13:25 EDT` -20m"), r)
                            else:
                                self.assertIsNone(r)

        # -- the bracketed header stamp: zero AHEAD tolerance --
        def test_header_stamp_ahead_by_any_amount_blocks(self):
            # a minute-precision header one minute later than the clock passed while the slack was 1 minute
            one_us = datetime.timedelta(microseconds=1)
            for ref, off in ((self.now, "+1m"), (self.now + one_us, "+1m"),
                             (self.now + datetime.timedelta(seconds=59, microseconds=999999), "+<1m")):
                with self.subTest(ref=ref):
                    r = self.final("[2026-09-23 17:46 UTC] x", ref)
                    self.assertIsNotNone(r, ref)
                    self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `2026-09-23 17:46 UTC` {off}; run `date`, "
                                                 f"`date -u`{TRUNCATE}"), r)
                    self.assertNotIn(HINT[1], r)  # the header claims now: the future-fact hint does not apply
                    self.assertLessEqual(len(r), MSG_CAP)
            # seconds precision: one second ahead of the clock is ahead too
            with self.subTest(stamp="17:45:01"):
                self.assertIn(f"` +<1m; run `date`, `date -u`{TRUNCATE}", self.final("[2026-09-23 17:45:01 UTC] x"))
            # a non-header time shown first keeps the future-fact hint, even with a header ahead behind it
            r = self.final("the window opens 2026-09-23T20:00Z\n[2026-09-23 17:46 UTC] x")
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `2026-09-23T20:00Z` +135m; +1 more"), r)
            self.assertIn(HINT[0], r)
            self.assertNotIn(TRUNCATE, r)

        def test_header_stamp_at_or_below_the_clock_passes(self):
            # exactly at the clock, and the correct truncated floor at the last microsecond of its minute
            for ref in (self.now, self.now + datetime.timedelta(seconds=59, microseconds=999999)):
                self.assertIsNone(self.final("[2026-09-23 17:45 UTC] x", ref), ref)
                self.assertIsNone(self.final(f"{lstamp(self.now)} x", ref), ref)

        def test_non_header_claim_keeps_the_minute_of_slack(self):
            # only the bracketed header claims the current time: an unbracketed leading stamp, a later status
            # stamp, and a mid-line claim 60 s ahead still pass, and 60 s plus 1 us ahead still blocks
            for txt in ("2026-09-23 17:46 UTC starting", "[2026-09-23 17:45 UTC] a\n[2026-09-23 17:46 UTC] b",
                        "progress at 2026-09-23 17:46 UTC, fine"):
                self.assertIsNone(self.final(txt), txt)
            r = self.final("2026-09-23 17:46:00.000001 UTC starting")
            self.assertIn("` +1m", r)
            self.assertNotIn("truncate", r)

        def test_foreign_zone_header_notes_not_checked(self):
            # a header whose letter zone is not the local zone still passes, but with a non-blocking note
            notes = []
            txt = "[2026-09-23 13:45 CST] x"
            self.assertIsNone(evaluate({"last_assistant_message": txt}, self.now, self.start, self.sdir, notes=notes))
            self.assertEqual(len(notes), 1, notes)
            self.assertIn("`2026-09-23 13:45 CST` not checked", notes[0])
            self.assertNotIn("\n", notes[0])
            # no note for a local-zone header, a foreign zone mid-line, an invalid date, or a UTC header
            for ok in (f"{lstamp(self.now)} x", "their office shows 2026-09-23 22:25 PDT",
                       "[2026-02-30 13:45 CST] x", "[2026-09-23 17:45 UTC] x"):
                notes = []
                self.assertIsNone(evaluate({"last_assistant_message": ok}, self.now, self.start, self.sdir,
                                           notes=notes))
                self.assertEqual(notes, [], ok)
            # a block still writes only its reason: the note never displaces a refusal
            notes = []
            r = evaluate({"last_assistant_message": "[2026-09-23 13:45 CST] x\nat 2099-01-01T00:00Z"}, self.now,
                         self.start, self.sdir, notes=notes)
            self.assertTrue(r.startswith(BLOCK_PREFIX), r)
            self.assertEqual(notes, [])

        # -- exemptions --
        def test_quoted_past_stamp_mid_line_passes(self):
            txt = (f"{lstamp(self.now)} The incident log said \"[2026-09-22T17:45:00Z] failed\" and "
                   "2026-09-20 10:00 UTC earlier.")
            self.assertIsNone(self.final(txt))

        def test_scheduled_future_with_keyword_passes(self):
            for txt in ("The next run is [2026-09-24T17:45:00Z].", "Deadline set for 2026-12-25 09:00:00 EST.",
                        "Retry not before 2026-09-24 01:00 UTC", "ETA 2026-09-24T00:00Z"):
                self.assertIsNone(self.final(txt), txt)

        def test_keyword_never_exempts_leading_status_stamp(self):
            # residual 1 closed: a keyword on the line no longer exempts the line-leading status stamp
            self.assertIn("+280m", self.final("[2026-09-23T22:25Z] merged. Next: QA"))
            self.assertIn("+280m", self.final("- **2026-09-23 18:25 EDT** deadline met, next up"))
            self.assertIn(BEHIND_IN, self.final("[2026-09-23T16:00Z] Next: QA"))

        def test_keyword_exempts_only_following_non_leading_claim(self):
            now = ustamp(self.now)
            self.assertIsNone(self.final(f"{now} merged; next run [2026-09-24T01:00Z] as planned"))
            self.assertIn("`2026-09-24T01:00Z` +435m", self.final(f"{now} merged; [2026-09-24T01:00Z] retry by then"))
            self.assertIn("2026-09-24T01:00Z in your final message: 435 min AHEAD", self.rep())
            self.assertIn(AHEAD_IN, self.final("Summary: 2026-09-24T01:00Z done, next QA"))

        def test_fence_and_blockquote_exempt(self):
            txt = "x\n```\n[2099-01-01T00:00Z] in code\n```\n> [2099-01-01T00:00Z] quoted\n  > 2099-01-01 00:00 UTC"
            self.assertIsNone(self.final(txt))
            self.assertIsNone(self.final("x\n~~~~\n2099-01-01T00:00Z\n~~~~~\ny"))

        def test_unclosed_fence_is_checked(self):
            self.assertIn(AHEAD_IN, self.final("x\n```\n[2099-01-01T00:00Z] unclosed"))
            self.assertIn(AHEAD_IN, self.final("```x\n````\n2099-01-01T00:00Z after mismatched fence\n```\n"))

        def test_inline_code_span_exempt(self):
            # the documented remedy: a code span is the way to quote a future or rejected value
            self.assertIsNone(self.final("example `2099-01-01T00:00Z` shape"))
            self.assertIsNone(self.final("example ``a ` 2099-01-01T00:00Z`` shape"))
            self.assertIn(AHEAD_IN, self.final("unclosed `2099-01-01T00:00Z shape"))
            self.assertIn(AHEAD_IN, self.final("`x` then 2099-01-01T00:00Z outside"))

        # -- BEHIND: status stamps only --
        def test_status_stamp_behind_blocks(self):
            r = self.ev([self.user("go"), self.asst(f"{ustamp(self.now - 20 * MIN)} x"), self.asst("done")])
            self.assertIn("-20m", r)
            self.assertIn("-20m", self.ev([self.user("go"), self.asst(f"- **{ustamp(self.now - 20 * MIN)}**"),
                                                    self.asst("done")]))

        def test_bullet_history_line_behind_blocks(self):
            # in an earlier version this WAS a documented false positive (an unbracketed history stamp that is the
            # message's first line-leading stamp was read as its header and checked for BEHIND). Only a header in
            # the bracketed console form claims the current time now, so the history line passes; a BRACKETED
            # first line-leading history stamp is still read as the header (disclosed)
            self.assertIsNone(self.final("History:\n- 2026-09-22 10:00 UTC incident began\nok"))
            self.assertIsNone(self.final("History: the incident began 2026-09-22 10:00 UTC.\nok"))
            self.assertIn(BEHIND_IN, self.final("History:\n- [2026-09-22 10:00 UTC] incident began\nok"))

        def test_history_bullet_after_header_passes(self):
            # an earlier version blocked a history bullet after a correct header stamp as ~-1800m
            hdr = ustamp(self.now)
            self.assertIsNone(self.final(f"{hdr} status.\n- [2026-09-22 14:00Z] CI failed.\nok"))
            self.assertIsNone(self.final(f"{lstamp(self.now)} x\n1. 2026-09-20 10:00 UTC opened\n"
                                         "2. **2026-09-21 10:00 UTC** closed"))
            self.assertIsNone(self.ev([self.user("go"), self.asst(f"{hdr} a\n- [2026-09-22 14:00Z] old"),
                                       self.asst("done")]))
            # the header stamp itself is still checked for BEHIND, and AHEAD still applies to every stamp
            self.assertIn("-35m", self.final(f"{ustamp(self.now - 35 * MIN)} x\n- [2026-09-22 14:00Z] y"))
            r = self.final(f"{hdr} x\n- [2026-09-23T20:00Z] fabricated history line")
            self.assertIn("2026-09-23T20:00Z in your final message: 135 min AHEAD", self.rep())
            # a keyword never exempts a later line-leading stamp from AHEAD either
            self.assertIn(AHEAD_IN, self.final(f"{hdr} x\n- [2026-09-23T20:00Z] next run"))
            # each message has its own header
            self.assertIn("-20m", self.ev([self.user("go"), self.asst(f"{hdr} a"),
                                                    self.asst(f"{ustamp(self.now - 20 * MIN)} b"),
                                                    self.asst("done")]))

        def test_final_message_behind_tolerance_30(self):
            # the final message gets a 30-minute BEHIND tolerance, so a long generation does not make a correct
            # final status stamp read as BEHIND
            self.assertIsNone(self.final(f"{ustamp(self.now - 12 * MIN)} started long"))
            self.assertIn("-35m", self.final(f"{ustamp(self.now - 35 * MIN)} stale"))

        # -- elapsed footer: last non-empty line only --
        def test_wrong_footer_on_last_line_blocks(self):
            for txt in ("status\nSession elapsed 08:07, 1 compaction", "x\nSession elapsed: 08:07", "x\n**Session elapsed** 08:07",
                        "x\n_Session elapsed_: 08:07\n\n", "x\nSession elapsed \u2014 08:07", "x\nsession - elapsed \u2013 08:07"):
                self.assertTrue(self.final(txt).startswith(f"{BLOCK_PREFIX}: `"), repr(txt))
                self.assertIn("true elapsed when written was 03:27", self.rep(), repr(txt))
            self.assertIsNone(self.final("x\n**Session elapsed:** 03:28"))

        def test_footer_quoted_mid_message_passes(self):
            # only the last-line footer counts, so a quoted worker footer or a corrected wrong value does not re-block
            txt = (f"{lstamp(self.now)} Worker done:\nSession elapsed 05:12\nCorrection: I wrote Session elapsed "
                   "08:07 earlier.\nSession elapsed 03:27")
            self.assertIsNone(self.final(txt))
            self.assertIsNone(self.final("x\n> Session elapsed 05:12"))
            self.assertIsNone(self.final("x\n```\nSession elapsed 05:12\n```\nSession elapsed 03:27\n> Session elapsed 05:12"))
            self.assertIsNone(self.final("x `Session elapsed 05:12` quoted"))

        def test_footer_tolerance_asymmetric(self):
            # the footer tolerance is asymmetric: an earlier flat 2-minute tolerance false-blocked a long final
            # wrap-up whose status stamp (same provenance) was tolerated to 30 minutes
            txt = f"{ustamp(self.now)} done.\nSession elapsed 03:27"
            for gap in (3, 7, 25, 30):
                self.assertIsNone(self.final(txt, now=self.now + gap * MIN), gap)
            r = self.final(txt, now=self.now + 35 * MIN)
            self.assertIn("(last elapsed footer in your final message)", self.rep())
            self.assertIn("-35m", r)
            # AHEAD stays strict at 2 minutes, final message or not
            self.assertIsNone(self.final("x\nSession elapsed 03:29"))
            self.assertIn("+3m", self.final("x\nSession elapsed 03:30"))
            # an earlier message keeps the 10-minute BEHIND window
            ref = to_us(self.now)
            self.assertEqual(check_message("Session elapsed 03:17", ref, to_us(self.start), "x", BEHIND_US), [])
            self.assertIn("11 min BEHIND",
                          check_message("Session elapsed 03:16", ref, to_us(self.start), "x", BEHIND_US)[0])
            self.assertIn("3 min AHEAD",
                          check_message("Session elapsed 03:30", ref, to_us(self.start), "x", BEHIND_US)[0])

        def test_footer_prose_collision_disclosed(self):
            # disclosed false positive: prose naming "session elapsed" before an HH:MM reads as the footer
            self.assertIsNotNone(self.final("The total session elapsed: 14:30 across all workers today."))
            self.assertIsNotNone(self.final("Our session elapsed: 14:30 so far, I think."))
            self.assertIsNone(self.final("The total `session elapsed: 14:30` across all workers today."))

        def test_elapsed_unknown_lease_skipped(self):
            self.assertIsNone(evaluate({"last_assistant_message": "Session elapsed 99:00"}, self.now, None, self.sdir))

        # -- reference time --
        def test_final_message_ref_from_matching_entry(self):
            # the final message is compared against its matching entry's timestamp, not always against now
            t = self.now - 20 * MIN
            ok = f"{ustamp(t)} ok\nSession elapsed 03:07"
            self.assertIsNone(self.ev([self.user("go", t), self.asst(ok, t)], last_assistant_message=ok))
            fab = f"{ustamp(self.now)} fabricated"
            self.assertIn("+20m", self.ev([self.user("go", t), self.asst(fab, t)], last_assistant_message=fab))

        def test_entry_timestamp_is_the_reference(self):
            then = self.now - 30 * MIN
            self.assertIsNone(self.ev([self.user("go", then), self.asst(f"{lstamp(then)} early", then),
                                       self.asst(f"{lstamp(self.now)} late")]))

        def test_naive_transcript_timestamp_is_utc(self):
            then = datetime.datetime(2026, 9, 23, 17, 5, tzinfo=UTC)
            e = self.asst(f"{lstamp(then + 40 * MIN)} early but fabricated")
            e["timestamp"] = "2026-09-23T17:05:00"
            self.assertIn("+40m", self.ev([self.user("go", then), e, self.asst(f"{lstamp(self.now)} late")]))

        def test_unparseable_transcript_timestamp_skipped_not_now(self):
            e = self.asst(f"{lstamp(self.now - 40 * MIN)} early")
            e["timestamp"] = "yesterday-ish"
            self.assertIsNone(self.ev([self.user("go"), e]))

        # -- isolation --
        def test_overflow_entry_does_not_hide_final(self):
            # a 9999 entry must not hide the final violation; an earlier ref + AHEAD overflowed and discarded it
            e = self.asst("[2026-09-23T17:45Z] earlier", ts=None)
            e["timestamp"] = "9999-12-31T23:59:59Z"
            r = self.ev([self.user("go"), e], last_assistant_message="[2099-01-01T00:00Z] final")
            self.assertIn("`2099-01-01T00:00Z`", r)
            self.assertIn("in your final message", self.rep())

        def test_claim_compare_is_overflow_safe(self):
            # the comparison itself is integer arithmetic: a 9999 reference cannot overflow it
            ref = to_us(datetime.datetime(9999, 12, 31, 23, 59, 59, tzinfo=UTC))
            line = "[9999-12-31T23:59Z] x"
            v = _check_claim(_CLAIM_RE.search(line), True, False, ref, BEHIND_US, "x")
            self.assertIsNone(v)
            line = "[2026-09-23T17:45Z] x"
            self.assertIn("BEHIND", _check_claim(_CLAIM_RE.search(line), True, False, ref, BEHIND_US, "x"))

        def test_year_one_local_zone_no_crash(self):
            # a year-one local stamp does not crash; [0001-01-01 00:00 JST] under TZ=JST-9 once raised in the conversion
            os.environ["TZ"] = "JST-9"
            time.tzset()
            r = self.final("[0001-01-01 00:00 JST] x\n[2099-01-01T00:00Z] y")
            self.assertTrue(r.startswith(BLOCK_PREFIX))
            self.assertIn("2099-01-01T00:00Z", self.rep())
            # an invalid claim (month 13) is isolated and never discards a violation on the same message
            self.assertIn("`2099-01-01T00:00Z`", self.final("[2026-13-01T00:00Z] bad\n[2099-01-01T00:00Z] y"))

        def test_malformed_entries_isolated(self):
            ents = [self.user("go"), self.asst("[2099-01-01T00:00Z] x"), {"type": "assistant", "message": 42},
                    "{not json", "[1,2]"]
            self.assertIsNotNone(self.ev(ents))

        def test_pathological_inputs_linear(self):
            out = in_subprocess("(m.check_message('prose '+'`'*200000+'\\n'+'2026-09-23 '*100000+'\\n'+' '*200000+'x'"
                                "+'[2099-01-01T00:00Z]',0,None,'x',0), m.check_message('Session elapsed'*20000+"
                                "'\\n'+'Session '+'-'*200000,0,0,'x',0))", timeout=HANG_TIMEOUT)
            self.assertIn("AHEAD", out)
            # linear: the growth from n to GROWTH * n (up to the sizes above), not a 5 s child timeout as the verdict
            small, large = growth_in_child(
                "def run(n):\n"
                "    m.check_message('prose ' + '`' * (2 * n) + '\\n' + '2026-09-23 ' * n + '\\n' + ' ' * (2 * n)\n"
                "                    + 'x[2099-01-01T00:00Z]', 0, None, 'x', 0)\n"
                "    m.check_message('Session elapsed' * (n // 5) + '\\nSession ' + '-' * (2 * n), 0, 0, 'x', 0)\n",
                12500)
            self.assertLess(large / max(small, 1e-3), LINEAR_LIMIT, (small, large))

        def test_growth_refuses_sub_floor_samples(self):
            # at the multiplier cap an earlier growth() returned sub-floor samples, voiding the
            # every-sample floor; it now fails closed. The child's CPU clock is replaced by a counter that
            # barely advances, so the cap is reached the same way on any host
            with self.assertRaises(AssertionError) as ctx:
                growth_in_child(
                    "ticks = [0.0]\n"
                    "def _fake_clock():\n"
                    "    ticks[0] += 1e-09\n"
                    "    return ticks[0]\n"
                    "time.process_time = _fake_clock\n"
                    "def run(n):\n"
                    "    pass\n", 1000, 1)
            self.assertIn("cannot measure above the floor", str(ctx.exception))

        def test_timed_child_ignores_ambient_allocator_policy(self):
            # in an earlier version a timed child inherited the parent's environment, so an ambient
            # MALLOC_* variable or GLIBC_TUNABLES entry pinned glibc's thresholds, disabled the adaptation
            # the GROWTH_SRC warmup relies on, and false-REDed healthy code under load (2.0 to 3.1x);
            # every timed child now launches with child_env(). Deterministic: the probe reports the
            # child's environment and answers before growth() runs, so no clock is read
            ambient = {"MALLOC_TOP_PAD_": "131072", "MALLOC_MMAP_THRESHOLD_": "131072",
                       "MALLOC_TRIM_THRESHOLD_": "0", "MALLOC_MMAP_MAX_": "65536",
                       "GLIBC_TUNABLES": "glibc.malloc.mmap_threshold=131072"}
            probe = ("leaked = [k for k in os.environ if k.startswith('MALLOC_') or k == 'GLIBC_TUNABLES']\n"
                     "assert not leaked, 'ambient allocator policy reached the timed child: %r' % leaked\n"
                     "print(json.dumps([1.0, 1.0]))\n"
                     "raise SystemExit(0)\n"
                     "def run(n):\n"
                     "    pass\n")
            saved = {k: os.environ.get(k) for k in ambient}
            os.environ.update(ambient)
            try:
                # the builder drops the overrides and nothing else
                dropped = set(os.environ) - set(child_env())
                self.assertTrue(dropped.issuperset(ambient), dropped)
                self.assertTrue(all(k.startswith("MALLOC_") or k == "GLIBC_TUNABLES" for k in dropped),
                                dropped)
                # the real launch path: the child observes none of them (a leak raises AssertionError)
                growth_in_child(probe, 1000, 1)
                # the builder bypassed (the environment inherited, the pre-fix launch): the same child is RED
                code = CHILD_HEAD + GROWTH_SRC + probe + "print(json.dumps(growth(1000, run, 1)))\n"
                r = subprocess.run([sys.executable, "-I", "-B", "-c", code], capture_output=True, text=True,
                                   timeout=HANG_TIMEOUT)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("ambient allocator policy reached the timed child", r.stderr)
                self.assertIn("MALLOC_TOP_PAD_", r.stderr)
            finally:
                for k, v in saved.items():
                    os.environ.pop(k, None)
                    if v is not None:
                        os.environ[k] = v

        # -- which messages --
        def test_only_after_last_genuine_user(self):
            old_bad = self.asst(f"{lstamp(self.now + 3 * 60 * MIN)} old turn")
            notif = self.user("<task-notification>done</task-notification>")
            tool_result = {"type": "user", "message": {"content": [{"type": "tool_result", "content": "x"}]}}
            ents = [old_bad, self.user("next"), self.asst("[2026-09-23T17:44Z] a"), notif, tool_result,
                    self.asst(f"{lstamp(self.now)} b")]
            self.assertIsNone(self.ev(ents))
            ents[2] = self.asst("[2026-09-23T19:00Z] a")
            self.assertIsNotNone(self.ev(ents))

        def test_quoted_block_text_is_not_a_boundary(self):
            # a notification quoting the block prefix is not this hook's block; an earlier version took it as one
            ents = [self.user("go"), self.asst("[2026-09-23T22:25Z] bad"),
                    self.user(f"<task-notification>QA tested {BLOCK_PREFIX}</task-notification>", isMeta=True),
                    self.asst("Done.")]
            self.assertIn("+280m", self.ev(ents, last_assistant_message="Done."))

        def test_stop_hook_active_checks_only_the_final_message(self):
            # under stop_hook_active an older message alone never re-blocks
            ents = [self.user("go"), self.asst("[2026-09-23T22:25:00Z] x"), self.asst("Done.")]
            self.assertIn("+280m", self.ev(ents, last_assistant_message="Done."))
            self.write(ents)
            self.seed()
            self.assertIsNone(self.ev(stop_hook_active=True, last_assistant_message="Done."))
            r = self.ev(stop_hook_active=True, last_assistant_message="[2026-09-23T22:30:00Z] Done.")
            self.assertIn("`2026-09-23T22:30:00Z` +285m", r)  # a bad FINAL message still blocks
            self.assertIn("in your final message: 285 min AHEAD", self.rep())
            self.assertIn("earlier message", self.rep())  # and, blocking anyway, the older one is reported too

        def test_recovery_boundary_via_state_file(self):
            bad_text = f"{lstamp(self.now + 40 * MIN)} wrong"
            ents = [self.user("go"), self.asst(bad_text)]
            self.assertTrue(self.ev(ents, last_assistant_message=bad_text).startswith(BLOCK_PREFIX))
            # one state file (the evaluation lock is the directory itself, so no `.lock` file; the file sits
            # in the transcript's own private subdirectory)
            self.assertEqual(os.listdir(self.sdir), [state_subdir(self.tr)])
            self.assertEqual(os.listdir(os.path.dirname(self.key())), [STATE_FILE])
            self.assertEqual(stat.S_IMODE(os.lstat(self.sdir).st_mode), 0o700)
            self.assertEqual(stat.S_IMODE(os.lstat(os.path.dirname(self.key())).st_mode), 0o700)
            corrected = (f"{lstamp(self.now)} Correction: I previously wrote a wrong stamp.\n"
                         "Session elapsed 03:27")
            self.write([self.block_entry(), self.asst(corrected)], "a")
            self.assertIsNone(self.ev(stop_hook_active=True, last_assistant_message=corrected))
            # a fresh fabrication in an intermediate message is caught without stop_hook_active; under it only
            # the final message can block (disclosed residual), and the boundary still advances past it
            self.write([self.asst("[2026-09-23T20:00Z] again")], "a")
            self.assertIsNone(self.ev(stop_hook_active=True, last_assistant_message="fine"))
            self.write([self.asst("[2026-09-23T20:30Z] and again")], "a")
            self.assertIn("+165m", self.ev(last_assistant_message="fine"))
            self.assertIn("+165m", self.ev(stop_hook_active=True,
                                                   last_assistant_message="[2026-09-23T20:30Z] and again"))

        def test_lagging_blocked_final_not_rechecked(self):
            bad_text = "[2026-09-23T20:00Z] wrong"
            self.assertIsNotNone(self.ev([self.user("go")], last_assistant_message=bad_text))
            self.write([self.asst(bad_text), self.block_entry(), self.asst(f"{lstamp(self.now)} fixed")], "a")
            self.assertIsNone(self.ev(last_assistant_message=f"{lstamp(self.now)} fixed"))

        def test_state_unusable_checks_final_only(self):
            # an earlier version re-checked the whole turn on an unusable state, re-blocking every Stop
            os.mkdir(self.sdir, 0o755)
            os.chmod(self.sdir, 0o755)
            self.assertEqual(load_state(self.sdir, self.tr)[3], False)
            bad_text = "[2026-09-23T20:00Z] wrong"
            self.assertIsNotNone(self.ev([self.user("go"), self.asst(bad_text)], last_assistant_message=bad_text))
            self.write([self.block_entry(), self.asst("fixed")], "a")
            self.assertIsNone(self.ev(last_assistant_message="fixed"))
            self.assertIsNone(self.ev(stop_hook_active=True, last_assistant_message="fixed"))
            # with the own counter unusable, a bad final message under stop_hook_active FAILS OPEN
            # with a warning (an earlier version blocked: the transcript count was the only brake)
            notes = []
            self.assertIsNone(evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                                        "last_assistant_message": bad_text}, self.now, self.start, self.sdir, notes))
            self.assertIn("1 UNRESOLVED", notes[0])
            self.assertIn("+135m", self.ev(last_assistant_message=bad_text))  # outside the loop: blocks
            self.assertEqual(os.listdir(self.sdir), [])

        def test_state_unreadable_never_wedges(self):
            # in an earlier version an older future stamp, a correct final message, and a state dir raising
            # PermissionError gave three consecutive BLOCKs (two with stop_hook_active)
            locked = os.path.join(self.tmp, "locked")
            os.mkdir(locked, 0o700)
            os.chmod(locked, 0)
            sdir = os.path.join(locked, "state")
            try:
                if os.access(locked, os.R_OK | os.X_OK):
                    self.skipTest("privileges bypass mode 0")
                self.assertEqual(load_state(sdir, self.tr), (0, None, [], False))
                good = f"{ustamp(self.now)} corrected."
                self.write([self.user("go"), self.asst("[2026-09-23T22:25:00Z] early bad"), self.asst(good)])
                for k, active in enumerate((False, True, True)):
                    self.assertIsNone(self.ev(sdir=sdir, stop_hook_active=active, last_assistant_message=good))
                    # two feedback cycles only: a third would reach the block cap
                    self.write(([self.block_entry()] if k < 2 else []) + [self.asst(good)], "a")
                # the state is unusable, so under stop_hook_active this fails open (an earlier version blocked);
                # outside the loop the bad final message still blocks
                self.assertIsNone(self.ev(sdir=sdir, stop_hook_active=True,
                                          last_assistant_message="[2026-09-23T20:00Z] x"))
                self.assertTrue(self.ev(sdir=sdir, last_assistant_message="[2026-09-23T20:00Z] x"))
                self.assertIn("in your final message", self.rep())
            finally:
                os.chmod(locked, 0o700)

        # -- block cap (requested for worker harnesses) --
        def cap_ev(self, entries, active=True, final="[2026-09-23T20:00Z] still wrong"):
            self.write(entries)
            if active:
                self.seed()  # an own counter of 0, so the transcript marker count decides
            notes = []
            payload = {"transcript_path": self.tr, "hook_event_name": "Stop", "stop_hook_active": active,
                       "last_assistant_message": final}
            return evaluate(payload, self.now, self.start, self.sdir, notes), notes

        def cycles(self, n, bad="[2026-09-23T20:00Z] still wrong"):
            out = [self.user("go"), self.asst(bad)]
            for _ in range(n):
                out += [self.block_entry(), self.asst(bad)]
            return out

        def test_block_cap_allows_with_warning(self):
            r, notes = self.cap_ev(self.cycles(3))
            self.assertIsNone(r)
            self.assertEqual(len(notes), 1)
            self.assertIn("block cap hit", notes[0])
            self.assertIn("`2026-09-23T20:00Z` +135m", notes[0])  # names the unresolved claim
            self.assertEqual(prior_block_cycles(self.tr), 3)
            r, notes = self.cap_ev(self.cycles(5))
            self.assertIsNone(r)
            self.assertTrue(notes)

        def test_block_cap_uncapped_still_blocks(self):
            for entries, active in ((self.cycles(2), True),  # under the cap
                                    (self.cycles(3), False),  # an explicit false is a new turn: no cap holds
                                    # a genuine user message ends the run of consecutive cycles
                                    (self.cycles(2) + [self.user("try again"), self.asst("x"), self.block_entry(),
                                                       self.asst("y")], True)):
                r, notes = self.cap_ev(entries, active)
                self.assertTrue(r and r.startswith(BLOCK_PREFIX), (len(entries), active))
                self.assertEqual(notes, [])
            # a quoted prefix in a tool result or an isMeta notification is not a block cycle; tool-use
            # entries inside a cycle do not break the run
            quoted = [self.user("go"), self.asst("a"),
                      self.user(f"<task-notification>QA tested {BLOCK_PREFIX}</task-notification>", isMeta=True),
                      self.asst("b"),
                      self.user([{"type": "tool_result", "content": f"Stop hook feedback:\n{BLOCK_PREFIX}"}]),
                      self.asst("c"), self.block_entry(), self.asst("d")]
            self.write(quoted)
            self.assertEqual(prior_block_cycles(self.tr), 1)
            # a duplicate feedback entry, with no assistant between, is one cycle
            dup = self.cycles(2) + [self.block_entry(), self.block_entry(), self.asst("e")]
            self.write(dup)
            self.assertEqual(prior_block_cycles(self.tr), 3)
            self.assertEqual(prior_block_cycles(os.path.join(self.tmp, "missing.jsonl")), 0)

        def test_block_cap_main_output(self):
            self.write(self.cycles(3))
            self.seed(sdir=default_state_dir())  # main() keys the state under XDG_RUNTIME_DIR
            p = json.dumps({"transcript_path": self.tr, "hook_event_name": "Stop", "stop_hook_active": True,
                            "last_assistant_message": "[2099-01-01T00:00Z] still wrong"})
            old_err, sys.stderr = sys.stderr, io.StringIO()
            try:
                rc, out = run_main(p)
                err = sys.stderr.getvalue()
            finally:
                sys.stderr = old_err
            obj = json.loads(out)
            self.assertEqual(rc, 0)
            self.assertNotIn("decision", obj)
            self.assertIn("block cap hit", obj["systemMessage"])
            # the systemMessage is one line within MSG_CAP; stderr gets ONE different diagnostic line
            self.assertNotIn("\n", obj["systemMessage"])
            self.assertLessEqual(len(obj["systemMessage"]), MSG_CAP)
            self.assertEqual(len(err.splitlines()), 1, err)
            self.assertNotIn("\r", err)  # one line, never cut: the first violation ends it whole
            self.assertRegex(err, r"; first: timestamp \S+ in your final message: \d+ min AHEAD of when it was "
                                  r"written \(\S+Z\)\n$")
            self.assertIn("diag: capped allow", err)
            self.assertNotIn(obj["systemMessage"], err)

        def test_block_cap_scan_bounded(self):
            # a long run of non-marker records never makes the count scan unbounded. Checked as WORK, not as a
            # wall-clock ceiling (which depended on the host's speed): GROWTH times the filler leaves the bytes
            # read and the records parsed unchanged. An assistant filler ends the walk at the counting gap
            # (CAP_GAP_ASSISTANT), long before the record bound; a tool-result filler neither widens the gap nor
            # ends the run, so only the record bound stops that walk, and its records parsed are EXACTLY
            # CAP_SCAN_RECORDS (a widened or removed bound parses more and fails here)
            result = self.user([{"type": "tool_result", "tool_use_id": "t", "content": "ok"}])
            for want, at_cap, build in (
                    (3, False, lambda k: self.cycles(3)[:2] + [self.asst("filler")] * k + self.cycles(3)[2:]),
                    (0, False, lambda k: self.cycles(3) + [self.asst("filler")] * k),
                    (0, True, lambda k: self.cycles(3) + [result] * k)):
                seen = []
                for filler in (2500, GROWTH * 2500) if want else (2 * CAP_SCAN_RECORDS, GROWTH * 2 * CAP_SCAN_RECORDS):
                    self.write(build(filler))
                    got, read, parsed = work(prior_block_cycles, self.tr)
                    self.assertEqual(got, want, filler)  # 0: the markers lie beyond the gap or the record bound
                    if at_cap:
                        self.assertEqual(len(parsed), CAP_SCAN_RECORDS, filler)
                    else:
                        self.assertLess(len(parsed), CAP_SCAN_RECORDS, filler)
                    seen.append((read, parsed))
                self.assertEqual(seen[0], seen[1], (want, at_cap))

        def test_block_cap_needs_tight_cycles(self):
            # in an earlier version old blocks followed by a long successful stretch still counted, so the
            # first bad final message after it was allowed; cycles now count only when tight
            def tool_cycle():
                return [{"type": "assistant", "message": {"role": "assistant", "content": [
                            {"type": "tool_use", "id": "t", "name": "Bash", "input": {}}]}},
                        self.user([{"type": "tool_result", "tool_use_id": "t", "content": "ok"}])]
            stale = self.cycles(3)
            for _ in range(100):
                stale += tool_cycle()
            self.write(stale)
            self.assertEqual(prior_block_cycles(self.tr), 0)
            r, notes = self.cap_ev(stale)
            self.assertTrue(r and r.startswith(BLOCK_PREFIX))
            self.assertEqual(notes, [])
            # at the gap bound the run still counts; one past it ends the run (cycles() ends on an assistant)
            self.write(self.cycles(3) + [self.asst("w")] * (CAP_GAP_ASSISTANT - 1))
            self.assertEqual(prior_block_cycles(self.tr), 3)
            self.write(self.cycles(3) + [self.asst("w")] * CAP_GAP_ASSISTANT)
            self.assertEqual(prior_block_cycles(self.tr), 0)
            # a long stretch BETWEEN old and new markers ends the run at the stretch
            self.write(self.cycles(2) + [self.asst("w")] * (CAP_GAP_ASSISTANT + 5) + [self.block_entry(),
                                                                                      self.asst("bad")])
            self.assertEqual(prior_block_cycles(self.tr), 1)
            # a corrective continuation that runs a few tools (reading the clock, say) is still a tight cycle
            tight = [self.user("go"), self.asst("bad")]
            for _ in range(3):
                tight += [self.block_entry()] + tool_cycle() + tool_cycle() + [self.asst("still bad")]
            r, notes = self.cap_ev(tight)
            self.assertIsNone(r)
            self.assertIn("block cap hit", notes[0])

        def test_block_cap_only_undercounts(self):
            # the two shapes that once overcounted the block cycles now count lower and do NOT cap
            final = "[2099-01-01T00:00Z] complete"
            sysrec = {"type": "system", "content": BLOCK_PREFIX + ": x"}
            # case 1: two cycles, then an isMeta assistant entry and a duplicate feedback record: the reported
            # system-record form, and a user-feedback duplicate separated from its original only by the isMeta
            for ents0 in (self.cycles(2) + [self.asst("meta", isMeta=True), sysrec],
                          self.cycles(2)[:-1] + [self.asst("meta", isMeta=True), self.block_entry()]):
                dup = ents0[-1]
                ents = ents0 + [self.asst(final)]
                self.write(ents)
                self.assertEqual(prior_block_cycles(self.tr), 2, dup)
                r, notes = self.cap_ev(ents, final=final)
                self.assertTrue(r and r.startswith(BLOCK_PREFIX), dup)
                self.assertEqual(notes, [])
            # case 2: system records merely quoting BLOCK_PREFIX are never markers
            ents = [self.user("go"), self.asst("x"), sysrec, self.asst("x"), sysrec, self.asst("x"), sysrec,
                    self.asst(final)]
            self.write(ents)
            self.assertEqual(prior_block_cycles(self.tr), 0)
            r, notes = self.cap_ev(ents, final=final)
            self.assertTrue(r and r.startswith(BLOCK_PREFIX))
            self.assertEqual(notes, [])
            # duplicates separated only by metadata collapse; a non-user-role entry is not a marker
            meta = [self.user("m", isMeta=True), self.asst("meta", isMeta=True), sysrec]
            self.write(self.cycles(2) + [self.block_entry()] + meta + [self.block_entry(), self.asst("z")])
            self.assertEqual(prior_block_cycles(self.tr), 3)
            self.write(self.cycles(2) + [self.block_entry()] + meta + meta + [self.block_entry(), self.asst("z")])
            self.assertEqual(prior_block_cycles(self.tr), 3)
            odd = self.block_entry()
            odd["message"]["role"] = "assistant"
            self.write(self.cycles(2) + [odd, self.asst("z")])
            self.assertEqual(prior_block_cycles(self.tr), 0)  # not a marker, so a user entry that ends the run
            # the disclosure: inferred shape, fail-safe never-fires, defence in depth only
            doc = " ".join(__doc__.split())
            for s in ("NOT been observed in a live transcript", "the transcript count never reaches the cap",
                      "ONLY as defence in depth"):
                self.assertIn(s, doc)

        def test_stderr_is_not_a_visible_fallback(self):
            # on exit 0, stderr reaches only the debug log; systemMessage is the visible channel
            doc = " ".join(__doc__.split())
            self.assertNotIn("stderr is the fallback", doc)
            self.assertIn("stderr is diagnostic logging", doc)
            self.assertIn("the stderr diagnostic line is logging only", doc)
            # stderr never repeats the systemMessage
            self.assertNotIn("the same text also goes to stderr", doc)
            self.assertNotIn("the same text on stderr", doc)

        def test_state_absent_is_not_unavailable(self):
            self.assertEqual(load_state(self.sdir, self.tr), (0, None, [], True))
            ents = [self.user("go"), self.asst("[2026-09-23T22:25:00Z] x"), self.asst("Done.")]
            self.assertTrue(self.ev(ents, last_assistant_message="Done."))
            self.assertIn("earlier message", self.rep())

        def test_state_unpersistable_drops_older_messages(self):
            # the state reads as absent but cannot be written: the boundary cannot advance, so only the final
            # message may block (else the next Stop re-reads and re-blocks the same older message)
            os.mkdir(self.sdir, 0o500)
            try:
                if os.access(self.sdir, os.W_OK):
                    self.skipTest("privileges bypass mode 0500")
                ents = [self.user("go"), self.asst("[2026-09-23T22:25:00Z] x"), self.asst("Done.")]
                self.assertIsNone(self.ev(ents, last_assistant_message="Done."))
                self.assertTrue(self.ev(last_assistant_message="[2026-09-23T20:00Z] y"))
                self.assertIn("in your final message", self.rep())
                self.write([self.block_entry(), self.asst("[2026-09-23T20:00Z] y"), self.asst("ok")], "a")
                self.assertIsNone(self.ev(last_assistant_message="ok"))
            finally:
                os.chmod(self.sdir, 0o700)

        def test_malformed_state_is_unavailable_then_repaired(self):
            self.write([self.user("go"), self.asst("[2026-09-23T22:25:00Z] x"), self.asst("Done.")])
            key = self.key(make=True)
            with open(key, "w") as f:
                f.write("{not json")
            self.assertEqual(load_state(self.sdir, self.tr)[3], False)
            self.assertIsNone(self.ev(last_assistant_message="Done."))  # final only
            off, _tail, _pending, ok = load_state(self.sdir, self.tr)
            self.assertEqual((ok, off), (True, os.path.getsize(self.tr)))  # rewritten valid on the pass

        def test_state_offset_past_end_ignored(self):
            bad_text = "[2026-09-23T20:00Z] wrong"
            self.assertIsNotNone(self.ev([self.user("go"), self.asst("pad " * 200), self.asst(bad_text)],
                                         last_assistant_message=bad_text))
            with open(self.tr, "w") as f:  # the same transcript path replaced by a shorter transcript
                f.write(json.dumps(self.user("go")) + "\n" + json.dumps(self.asst("[2026-09-23T20:30Z] new")) + "\n")
            self.assertIn("+165m", self.ev(last_assistant_message="ok"))

        def test_state_symlink_not_followed(self):
            self.write([self.user("go"), self.asst("[2099-01-01T00:00Z] x")])
            key = self.key(make=True)
            target = os.path.join(self.tmp, "elsewhere.json")
            size = os.path.getsize(self.tr)
            with open(self.tr, "rb") as f:
                tail = hashlib.sha256(f.read()[-TAIL_BYTES:]).hexdigest()
            with open(target, "w") as f:  # a planted VALID state that, if followed, would hide the whole transcript
                f.write(json.dumps({"v": 2, "offset": size, "tail": tail, "pending": []}))
            shutil.copy(target, self.key(sdir=os.path.join(self.tmp, "real"), make=True))
            self.assertIsNone(self.ev(sdir=os.path.join(self.tmp, "real")))  # the planted state is valid if read
            os.symlink(target, key)
            self.assertIsNotNone(self.ev())

        def test_assistant_meta_entry_skipped(self):
            self.assertIsNone(self.ev([self.user("go"), self.asst("[2099-01-01T00:00Z] x", isMeta=True)]))

        def test_missing_transcript_still_checks_final_message(self):
            rc, out = run_main(json.dumps({"transcript_path": os.path.join(self.tmp, "missing.jsonl"),
                                           "last_assistant_message": "[2099-01-01T00:00Z] x"}))
            obj = json.loads(out)
            self.assertEqual((rc, obj["decision"]), (0, "block"))

        def test_subagent_stop_skipped(self):
            p = {"agent_id": "a1", "last_assistant_message": "[2099-01-01T00:00Z] x"}
            self.assertEqual(run_main(json.dumps(p)), (0, ""))

        def test_worker_kill_switch_and_garbage_silent(self):
            p = json.dumps({"last_assistant_message": "[2099-01-01T00:00Z] x"})
            self.assertEqual(run_main(p, {"AIQT_HOOKS_WORKER": "1"}), (0, ""))
            self.assertEqual(run_main(p, {"ORCH_WORKER": "1"}), (0, ""))
            self.assertEqual(run_main("not json"), (0, ""))

        def test_worker_detected_by_verify_owner(self):
            # legacy spelling: a launcher that exports ORCH_VERIFY_OWNER (any value, even empty) marks a worker
            p = json.dumps({"last_assistant_message": "[2099-01-01T00:00Z] x"})
            self.assertEqual(json.loads(run_main(p)[1])["decision"], "block")
            for value in ("x", ""):
                self.assertEqual(run_main(p, {"ORCH_VERIFY_OWNER": value}), (0, ""))
            self.assertTrue(_is_worker({"ORCH_VERIFY_OWNER": ""}))
            self.assertTrue(_is_worker({"ORCH_WORKER": "1"}))
            self.assertFalse(_is_worker({"ORCH_WORKER": "0"}))
            self.assertFalse(_is_worker({}))

        def test_aiqt_hooks_worker(self):
            p = json.dumps({"last_assistant_message": "[2099-01-01T00:00Z] x"})
            self.assertTrue(_is_worker({"AIQT_HOOKS_WORKER": "1"}))
            for value in ("0", "", "true", "yes", " 1"):
                self.assertFalse(_is_worker({"AIQT_HOOKS_WORKER": value}), value)
                self.assertEqual(json.loads(run_main(p, {"AIQT_HOOKS_WORKER": value})[1])["decision"], "block")
            self.assertTrue(_is_worker({"AIQT_HOOKS_WORKER": "0", "ORCH_VERIFY_OWNER": ""}))

        def test_cfg_precedence(self):
            self.assertEqual(_cfg("X", {"AIQT_X": "a", "ORCH_X": "o"}), "a")
            self.assertEqual(_cfg("X", {"AIQT_X": "", "ORCH_X": "o"}), "")
            self.assertEqual(_cfg("X", {"ORCH_X": "o"}), "o")
            self.assertIsNone(_cfg("X", {}))

        def test_lease_label_portability(self):
            lease = os.path.join(self.tmp, "lease.md")
            want = datetime.datetime(2026, 9, 23, 14, 17, 10, tzinfo=UTC)
            for label in ("sess", "S88", "a", "A" * 32):
                with open(lease, "w") as f:
                    f.write(f"Active-session: {label}-20260923T141710Z\n")
                self.assertEqual(lease_start(lease), want, label)
            for bad in ("A" * 33 + "-20260923T141710Z", "-20260923T141710Z", "S_88-20260923T141710Z",
                        "S88 20260923T141710Z", "S88-20260923T141710"):
                with open(lease, "w") as f:
                    f.write(f"Active-session: {bad}\nActive-session: sess-20200101T000000Z\n")
                self.assertIsNone(lease_start(lease), bad)

        def test_lease_discovery_precedence(self):
            # only an explicit env lease is used: AIQT_ beats the legacy ORCH_ spelling, and the project
            # directory never supplies one
            proj = os.path.join(self.tmp, "proj")
            for sub in (".working", ".aiqt", "private"):
                os.makedirs(os.path.join(proj, sub))
                for name in ("lease.md", "session-lease.md"):
                    with open(os.path.join(proj, sub, name), "w") as f:
                        f.write("Active-session: S88-20000101T000000Z\n")
            own = os.path.join(self.tmp, "own.md")
            with open(own, "w") as f:
                f.write("Active-session: S88-20260923T141710Z\n")
            os.environ["CLAUDE_PROJECT_DIR"] = proj
            self.assertIsNone(lease_file())
            os.environ["ORCH_LEASE_FILE"] = own + ".legacy"
            self.assertEqual(lease_file(), own + ".legacy")
            os.environ["AIQT_LEASE_FILE"] = own
            self.assertEqual(lease_file(), own)
            self.assertEqual(lease_start(lease_file()), datetime.datetime(2026, 9, 23, 14, 17, 10, tzinfo=UTC))
            os.environ["AIQT_LEASE_FILE"] = ""
            self.assertIsNone(lease_file())  # a set-but-empty AIQT_ value still beats ORCH_: no lease

        def test_fifo_transcript_and_lease_do_not_block(self):
            fifo = os.path.join(self.tmp, "fifo")
            os.mkfifo(fifo)
            out = in_subprocess("(m.lease_start(%r), m.evaluate({'transcript_path':%r,'last_assistant_message':"
                                "'[2099-01-01T00:00Z] x'}, datetime.datetime.now(UTC), None, %r) is not None)"
                                % (fifo, fifo, self.sdir), timeout=HANG_TIMEOUT)  # the hang guard
            self.assertEqual(out, "(None, True)")

        def test_inactive_lease_never_reads_history(self):
            lease = os.path.join(self.tmp, "lease.md")
            with open(lease, "w") as f:
                f.write("Active-session: none\n## History\nActive-session: sess-20200101T000000Z\n")
            self.assertIsNone(lease_start(lease))

        def test_huge_single_record_is_fast(self):
            with open(self.tr, "w") as f:
                f.write(json.dumps(self.user("go")) + "\n")
                f.write(json.dumps({"type": "user", "message": {"content": [
                    {"type": "tool_result", "content": "x" * (32 << 20)}]}}) + "\n")
                f.write(json.dumps(self.asst("[2099-01-01T00:00Z] x")) + "\n")
            # fast because the 32 MiB record is read once, accumulated only up to MAX_RECORD_BYTES, and never
            # parsed: checked as WORK (the bytes read stay within the file's size and a chunk, and every parsed
            # text is shorter than the record and within MAX_RECORD_BYTES), not as a wall-clock ceiling, which
            # depended on the host's speed
            r, read, parsed = work(evaluate, {"transcript_path": self.tr}, self.now, self.start, self.sdir)
            self.assertIsNotNone(r)
            self.assertLessEqual(read, os.path.getsize(self.tr) + CHUNK)
            self.assertTrue(parsed)
            self.assertLess(max(parsed), 32 << 20, parsed)
            self.assertLessEqual(max(parsed), MAX_RECORD_BYTES, parsed)
            # the ASSEMBLY of a record under the bound is linear too: no pread or json.loads count sees the
            # joining of pieces, so it is checked twice, in children with CHUNK cut to 4 KiB (each record
            # spans many pieces). First COUNTED work (line events in this module's frames and the bytes newly
            # allocated while _reverse_records assembles one record, at n and at GROWTH * n): load never
            # moves the counts (line counts exact, allocated bytes about 1 percent of hash-seed jitter), and
            # a Python-frame re-scan or an allocating re-join of the growing tail leaves the linear band. The
            # counts CANNOT see a C-level, allocation-free quadratic (one C call re-scanning an accumulated
            # buffer adds no line events and no net allocation), so a CPU-clock growth check runs
            # beside them below; both must hold
            n = 384 << 10
            lines_small, alloc_small, lines_large, alloc_large = counted_in_child(
                "import os\n"
                "m.CHUNK = 4096\n"
                "d = tempfile.mkdtemp(dir=%r)\n"
                "for size in (%d, GROWTH * %d):\n"
                "    with open(os.path.join(d, str(size)), 'w') as f:\n"
                "        f.write(json.dumps({'type': 'user', 'message': {'content': [\n"
                "            {'type': 'tool_result', 'content': 'x' * size}]}}) + '\\n')\n"
                "def fn(size):\n"
                "    p = os.path.join(d, str(size))\n"
                "    fd = os.open(p, os.O_RDONLY)\n"
                "    try:\n"
                "        recs = list(m._reverse_records(fd, os.path.getsize(p)))\n"
                "    finally:\n"
                "        os.close(fd)\n"
                "    assert len(recs) == 1 and recs[0][1] is not None and len(recs[0][1]) > size, len(recs)\n"
                % (self.tmp, n, n), n)
            self.assertLessEqual(GROWTH * n + 100, MAX_RECORD_BYTES)  # both sizes are assembled, not dropped
            self.assertLess(lines_large / (GROWTH * lines_small), LINEAR_LIMIT, (lines_small, lines_large))
            self.assertLess(alloc_large / (GROWTH * alloc_small), LINEAR_LIMIT, (alloc_small, alloc_large))
            # and the same assembly TIMED on the CPU clock (growth_in_child), which does see C-level work:
            # a known quadratic variant (bytearray += piece, then a C-level find over the accumulated buffer per
            # piece) is counted-invisible yet time-quadratic. Smaller sizes than the counted pair, and a
            # smaller CHUNK: cache misses are charged to CPU time, so when the 8x record's working set
            # outgrows a cache level the ratio absorbs the host's cache pressure, not just this code's
            # work. The size is set by a MEASURED ladder, min-of-reps CPU time per point,
            # healthy code's MAX ratio under 24 CPU/cache-pressure workers against the mutant's MIN ratio
            # unloaded: 0.83 vs 1.89 at 32 KiB (the mutant ESCAPES the 2.0 limit), 1.14 vs 3.19 at
            # 64 KiB, 1.35 vs 4.32 at 128 KiB, 1.68 vs 5.68 at 256 KiB, 2.05 vs 6.95 at 384 KiB (healthy
            # code falsely RED under load). 64 KiB is the smallest measured size that separates both:
            # healthy max 1.14 is 1.76x inside the limit, mutant min 3.19 is 1.60x outside it. CHUNK 2048
            # keeps the piece counts high (32 against 256), which is what a per-piece re-scan or re-join
            # grows with. Residual, disclosed: a C-level quadratic tuned to stay below this frame's
            # measured detection floor still escapes any timed frame; the counted checks above stay
            # load-bearing for everything Python-visible or allocating
            nt = 64 << 10
            small, large = growth_in_child(
                "import os\n"
                "m.CHUNK = 2048\n"
                "d = tempfile.mkdtemp(dir=%r)\n"
                "for size in (%d, GROWTH * %d):\n"
                "    with open(os.path.join(d, str(size)), 'w') as f:\n"
                "        f.write(json.dumps({'type': 'user', 'message': {'content': [\n"
                "            {'type': 'tool_result', 'content': 'x' * size}]}}) + '\\n')\n"
                "def run(size):\n"
                "    p = os.path.join(d, str(size))\n"
                "    fd = os.open(p, os.O_RDONLY)\n"
                "    try:\n"
                "        recs = list(m._reverse_records(fd, os.path.getsize(p)))\n"
                "    finally:\n"
                "        os.close(fd)\n"
                "    assert len(recs) == 1 and recs[0][1] is not None and len(recs[0][1]) > size, len(recs)\n"
                % (self.tmp, nt, nt), nt, 3)
            self.assertLess(large / max(small, 1e-3), LINEAR_LIMIT, (small, large))

        def test_reverse_records_exact_with_offsets(self):
            lines = [b"a" * n for n in (0, 1, CHUNK - 1, CHUNK, CHUNK + 1, 3 * CHUNK + 7, 5)]
            data = b"\n".join(lines)
            with open(self.tr, "wb") as f:
                f.write(data)
            fd = os.open(self.tr, os.O_RDONLY)
            try:
                got = list(_reverse_records(fd, len(data)))
                floor = len(b"\n".join(lines[:4])) + 1
                tail = list(_reverse_records(fd, len(data), floor))
            finally:
                os.close(fd)
            self.assertEqual([r for _, r in got], [ln for ln in reversed(lines) if ln])
            for off, rec in got:
                self.assertEqual(data[off:off + len(rec)], rec)
            self.assertEqual([r for _, r in tail], [ln for ln in reversed(lines[4:]) if ln])

        # -- transcript exemptions, partial records, footers, corrections and keyword placement --
        def test_blocked_text_already_in_transcript_creates_no_exception(self):
            # an earlier version kept the blocked hash as a persistent exemption across a new user boundary
            bad_text = "[2026-09-23T22:25Z] done."
            self.assertIsNotNone(self.ev([self.user("go"), self.asst(bad_text)], last_assistant_message=bad_text))
            self.write([self.block_entry(), self.asst(f"{lstamp(self.now)} fixed"), self.user("next task"),
                        self.asst(bad_text), self.asst("Done.")], "a")
            self.assertIn("+280m", self.ev(last_assistant_message="Done."))
            # the same within one turn (no user boundary): an in-transcript blocked text is no exception
            self.assertIsNotNone(self.ev([self.user("go"), self.asst(bad_text)], last_assistant_message=bad_text))
            self.write([self.block_entry(), self.asst(bad_text), self.asst("Done.")], "a")
            self.assertIn("+280m", self.ev(last_assistant_message="Done."))

        def test_pending_consumed_once(self):
            bad_text = "[2026-09-23T20:00Z] wrong"
            self.assertIsNotNone(self.ev([self.user("go")], last_assistant_message=bad_text))  # lagging: pending
            self.write([self.asst(bad_text), self.block_entry(), self.asst("fixed")], "a")
            self.assertIsNone(self.ev(last_assistant_message="fixed"))  # consumed here
            self.write([self.asst(bad_text), self.asst("again fine")], "a")
            self.assertIn("+135m", self.ev(last_assistant_message="again fine"))

        def test_pending_dropped_at_genuine_user(self):
            bad_text = "[2026-09-23T20:00Z] wrong"
            self.assertIsNotNone(self.ev([self.user("go")], last_assistant_message=bad_text))
            self.write([self.user("new question"), self.asst(bad_text), self.asst("ok")], "a")
            self.assertIn("+135m", self.ev(last_assistant_message="ok"))

        def test_truncation_resets_boundary_and_pending(self):
            # in an earlier version a shrunk transcript kept the hash exemption
            bad_text = "[2026-09-23T22:25Z] done."
            self.assertIsNotNone(self.ev([self.user("go"), self.asst("pad " * 300)], last_assistant_message=bad_text))
            with open(self.tr, "w") as f:
                f.write(json.dumps(self.user("go")) + "\n" + json.dumps(self.asst(bad_text)) + "\n")
            self.assertIn("+280m", self.ev(last_assistant_message="Done."))

        def test_rewritten_prefix_resets_boundary(self):
            self.assertIsNotNone(self.ev([self.user("go"), self.asst("[2026-09-23T20:00Z] a")],
                                         last_assistant_message="[2026-09-23T20:00Z] a"))
            with open(self.tr, "w") as f:  # same path, different and LONGER content: the tail hash differs
                f.write(json.dumps(self.user("go")) + "\n" + json.dumps(self.asst("[2026-09-23T20:30Z] " + "b" * 400))
                        + "\n" + json.dumps(self.asst("ok")) + "\n")
            self.assertIn("+165m", self.ev(last_assistant_message="ok"))

        def test_unfinished_trailing_record_rechecked(self):
            # in an earlier version the sampled size acknowledged a half-written record unchecked
            rec = json.dumps(self.asst("[2026-09-23T23:00Z] DIFFERENT"))
            self.write([self.user("go")])
            with open(self.tr, "a") as f:
                f.write(rec[:40])
            self.assertIsNotNone(self.ev(last_assistant_message="[2026-09-23T22:25Z] fabricated"))
            with open(self.tr, "a") as f:
                f.write(rec[40:] + "\n" + json.dumps(self.asst(f"{lstamp(self.now)} ok")) + "\n")
            self.assertIn("+315m", self.ev(last_assistant_message=f"{lstamp(self.now)} ok"))

        def test_parseable_trailing_record_is_complete(self):
            self.write([self.user("go")])
            with open(self.tr, "a") as f:
                f.write(json.dumps(self.asst("[2026-09-23T23:00Z] x")))  # no newline yet, but whole
            self.assertIsNotNone(self.ev(last_assistant_message="[2026-09-23T22:25Z] y"))
            with open(self.tr, "a") as f:
                f.write("\n" + json.dumps(self.asst(f"{lstamp(self.now)} ok")) + "\n")
            self.assertIsNone(self.ev(last_assistant_message=f"{lstamp(self.now)} ok"))

        def test_footer_last_occurrence_outside_code(self):
            # in an earlier version a footer not on the last line was unchecked
            for txt in ("Status.\nSession elapsed 08:07\nWORKER_STATUS: COMPLETE",
                        f"{ustamp(self.now)} ok\nSession elapsed 08:07\n---", "Session elapsed 99:00\n> done",
                        "Session elapsed 08:07\n```\nlog\n```"):
                self.assertTrue(self.final(txt), repr(txt))
                self.assertIn("true elapsed when written was 03:27", self.rep(), repr(txt))
            # disclosed: an unquoted worker footer pasted after the real one is the one checked
            self.assertIn("05:12", self.final("x\nSession elapsed 03:27\nWorker said: Session elapsed 05:12"))

        def test_one_line_corrections_pass(self):
            # an earlier version re-blocked truthful corrections
            self.assertIsNone(self.final("Correction: I wrote Session elapsed 08:07. Correct is Session elapsed 03:27."))
            self.assertIsNone(self.final("Correction: I previously wrote `[2026-09-23T22:25Z]`, which was wrong. "
                                         "Correct: [2026-09-23T17:45Z]."))
            self.assertIn(AHEAD_IN, self.final("Correction: I previously wrote [2026-09-23T22:25Z], which was wrong."))

        def test_keyword_must_closely_precede(self):
            # in an earlier version an everyday or distant keyword exempted a composed future stamp
            now = lstamp(self.now)
            for txt in (f"{now} pushed to target branch; ran at 2026-09-23 22:25 EDT",
                        f"{now} the next thing I did was finish the long build at 2026-09-23T22:25Z",
                        f"{now} due to load we finished at 2026-09-23T22:25Z"):
                self.assertIn(AHEAD_IN, self.final(txt), txt)
            for txt in (f"{now} next run at 2026-09-24T01:00Z", f"{now} due 2026-09-24T01:00Z",
                        f"{now} deadline: **[2026-09-24T01:00Z]**", f"{now} scheduled for 2026-09-24T01:00Z",
                        f"{now} held until 2026-09-24T01:00Z", f"{now} not before 2026-09-24T01:00Z",
                        f"{now} done by 2026-09-24T01:00Z", f"{now} target date: 2026-09-24T01:00Z",
                        f"{now} Target: 2026-09-24T01:00Z", f"{now} it expires on 2026-09-24T01:00Z"):
                self.assertIsNone(self.final(txt), txt)

        def test_future_fact_false_positive_and_remedy(self):
            # AHEAD on every zoned claim blocks a future fact; this is disclosed, with a remedy.
            # "valid" and "through" are schedule/validity words, so the original example passes;
            # a future fact with no such word before it still blocks, with the same remedy text
            self.assertIsNone(self.final(f"{lstamp(self.now)} The TLS cert is valid through 2027-01-01T00:00:00Z."))
            r = self.final(f"{lstamp(self.now)} The eclipse occurs 2027-08-02T18:00:00Z.")
            self.assertIn(AHEAD_IN, r)
            # the reason quotes the rejected literal in a code span; the remedy lives in the docstring
            self.assertIn("`2027-08-02T18:00:00Z`", r)
            self.assertIn("`code span`", __doc__)
            self.assertIn("closely precedes it, ending at most three words before it", " ".join(__doc__.split()))
            self.assertIsNone(self.final(f"{lstamp(self.now)} The TLS cert is valid through `2027-01-01T00:00:00Z`."))
            self.assertIsNone(self.final(f"{lstamp(self.now)} The TLS cert expires 2027-01-01T00:00:00Z."))

        def test_repeated_stamps_linear(self):
            # an earlier version sliced the growing line prefix for each claim (quadratic)
            line = "2026-09-23T17:45Z " * 100000
            self.assertEqual(check_message(line, to_us(self.now), None, "x", BEHIND_US), [])
            r = check_message("next " + "2099-01-01T00:00Z x " * 50000, to_us(self.now), None, "x", BEHIND_US)
            self.assertEqual(len(r), 1)  # deduplicated
            # linear twice over: first the growth of COUNTED work (see counted_in_child) from n to
            # GROWTH * n stamps; the earlier defect sliced the growing line prefix per claim, which the
            # allocated-bytes count sees
            lines_small, alloc_small, lines_large, alloc_large = counted_in_child(
                "now = m.to_us(datetime.datetime(2026, 9, 23, 17, 45, tzinfo=UTC))\n"
                "def fn(n):\n"
                "    assert m.check_message('2026-09-23T17:45Z ' * n, now, None, 'x', m.BEHIND_US) == []\n"
                "    r = m.check_message('next ' + '2099-01-01T00:00Z x ' * (n // 2), now, None, 'x', m.BEHIND_US)\n"
                "    assert len(r) == 1, r\n", 12500)
            self.assertLess(lines_large / (GROWTH * lines_small), LINEAR_LIMIT, (lines_small, lines_large))
            self.assertLess(alloc_large / (GROWTH * alloc_small), LINEAR_LIMIT, (alloc_small, alloc_large))
            # and the same shape TIMED on the CPU clock (growth_in_child), which does see C-level work: a
            # known quadratic variant (line.count over the growing prefix, every 16th claim) allocates nothing and
            # adds no line events, so only the timed frame catches it
            small, large = growth_in_child(
                "now = m.to_us(datetime.datetime(2026, 9, 23, 17, 45, tzinfo=UTC))\n"
                "def run(n):\n"
                "    assert m.check_message('2026-09-23T17:45Z ' * n, now, None, 'x', m.BEHIND_US) == []\n"
                "    r = m.check_message('next ' + '2099-01-01T00:00Z x ' * (n // 2), now, None, 'x', m.BEHIND_US)\n"
                "    assert len(r) == 1, r\n", 12500, 3)
            self.assertLess(large / max(small, 1e-3), LINEAR_LIMIT, (small, large))

        def test_many_distinct_violations_linear_and_bounded(self):
            # add() stays linear; an earlier add() scanned the growing violation list (quadratic in distinct violations)
            lits = [f"2099-{1 + i % 12:02d}-{1 + (i // 12) % 28:02d}T{(i // 336) % 24:02d}:{(i // 8064) % 60:02d}Z"
                    for i in range(40000)]
            self.assertEqual(len(set(lits)), 40000)
            r = self.final(" ".join(lits))
            self.assertEqual(self.rep().count(" in your final message: "), MAX_REPORTED)
            self.assertLessEqual(len(r), MSG_CAP)
            self.assertNotIn("\n", r)
            # linear twice over: first the growth of COUNTED work (see counted_in_child: line events and
            # allocated bytes in this module's frames) from n to GROWTH * n distinct violations (up to
            # 40,000); a WALL-clock frame here read 2.744x on a loaded 16-core host with every sample above
            # the floor, an allocator and cache size effect of the 40,000-entry working set, which counting
            # removes and the CPU clock does not reward
            lines_small, alloc_small, lines_large, alloc_large = counted_in_child(
                "lits = [f'2099-{1 + i %% 12:02d}-{1 + (i // 12) %% 28:02d}T{(i // 336) %% 24:02d}:"
                "{(i // 8064) %% 60:02d}Z' for i in range(40000)]\n"
                "now = datetime.datetime(2026, 9, 23, 17, 45, tzinfo=UTC)\n"
                "start = datetime.datetime(2026, 9, 23, 14, 18, tzinfo=UTC)\n"
                "def fn(n):\n"
                "    sd = tempfile.mkdtemp(dir=%r)\n"
                "    assert m.evaluate({'last_assistant_message': ' '.join(lits[:n])}, now, start, sd)\n"
                % self.tmp, 5000)
            self.assertLess(lines_large / (GROWTH * lines_small), LINEAR_LIMIT, (lines_small, lines_large))
            self.assertLess(alloc_large / (GROWTH * alloc_small), LINEAR_LIMIT, (alloc_small, alloc_large))
            # and the same shape TIMED on the CPU clock (growth_in_child), which does see C-level,
            # allocation-free work the counts cannot
            small, large = growth_in_child(
                "lits = [f'2099-{1 + i %% 12:02d}-{1 + (i // 12) %% 28:02d}T{(i // 336) %% 24:02d}:"
                "{(i // 8064) %% 60:02d}Z' for i in range(40000)]\n"
                "now = datetime.datetime(2026, 9, 23, 17, 45, tzinfo=UTC)\n"
                "start = datetime.datetime(2026, 9, 23, 14, 18, tzinfo=UTC)\n"
                "def run(n):\n"
                "    sd = tempfile.mkdtemp(dir=%r)\n"
                "    assert m.evaluate({'last_assistant_message': ' '.join(lits[:n])}, now, start, sd)\n"
                % self.tmp, 5000, 3)
            self.assertLess(large / max(small, 1e-3), LINEAR_LIMIT, (small, large))
            self.assertIn(f"... and {40000 - MAX_REPORTED} more distinct violation(s) not listed", self.rep())

        def test_threat_model_stated(self):
            self.assertIn("THREAT MODEL", __doc__.split("\n\n")[1])

        # -- lease start sources and the (session: Xh Ym) footer --
        def lease(self, text):
            p = os.path.join(self.tmp, "lease.md")
            with open(p, "w") as f:
                f.write(text)
            return p

        def test_lease_field_forms(self):
            want = datetime.datetime(2026, 9, 23, 14, 17, 10, tzinfo=UTC)
            for line in ("Active-session: sess-20260923T141710Z", "**Active-session:** sess-20260923T141710Z",
                         "- Active-session: sess-20260923T141710Z", "* Active-session: sess-20260923T141710Z",
                         "  - **Active-session:**   sess-20260923T141710Z  ", "\t**Active-session:**sess-20260923T141710Z"):
                self.assertEqual(lease_start(self.lease(f"# Lease\n\n{line}\n")), want, line)
            # an unrecognized form is not a field: the first RECOGNIZED field is the one read
            for line in ("+ Active-session: sess-20200101T000000Z", "**Active-session: sess-20200101T000000Z",
                         "Active-session** sess-20200101T000000Z", "active-session: sess-20200101T000000Z"):
                self.assertEqual(lease_start(self.lease(f"{line}\nActive-session: sess-20260923T141710Z\n")), want,
                                 line)
            # still only the FIRST recognized field, whatever its form
            self.assertIsNone(lease_start(self.lease("**Active-session:** none\n- Active-session: sess-20260923T141710Z\n")))

        def test_date_only_id_and_session_start(self):
            want = datetime.datetime(2026, 9, 23, 14, 18, 0, tzinfo=UTC)
            ids = "# Lease\n\n**Active-session:** sess-2026-09-23-opus55-r1\n\n**Status:** active\n"
            self.assertIsNone(lease_start(self.lease(ids)))  # the symptom an earlier version showed, with no other source
            for field in ("**Session-start-UTC:** 2026-09-23T14:18:00Z", "Session-start-UTC: 20260923T141800Z",
                          "- Session-start-UTC: 2026-09-23T14:18:00Z"):
                self.assertEqual(lease_start(self.lease(ids + "\n" + field + "\n")), want, field)
                self.assertEqual(lease_start(self.lease(field + "\n" + ids)), want, field)  # above the id too
            # a timed id beats Session-start-UTC; the FIRST Session-start-UTC field only
            self.assertEqual(lease_start(self.lease("Active-session: S88-20260923T141710Z\n"
                                                    "Session-start-UTC: 2026-09-23T10:00:00Z\n")),
                             datetime.datetime(2026, 9, 23, 14, 17, 10, tzinfo=UTC))
            self.assertEqual(lease_start(self.lease(ids + "Session-start-UTC: 2026-09-23T14:18:00Z\n"
                                                    "Session-start-UTC: 2026-09-23T01:00:00Z\n")), want)
            # a Session-start-UTC below the next heading (a history section) is not this lease's start
            self.assertIsNone(lease_start(self.lease(ids + "\n## History\nSession-start-UTC: 2026-09-20T01:00:00Z\n")))
            # malformed values are not a start (no zone, a zone offset, an impossible date)
            for bad in ("2026-09-23T14:18:00", "2026-09-23 14:18:00Z", "2026-09-23T14:18:00+00:00",
                        "2026-13-23T14:18:00Z", "soon"):
                self.assertIsNone(lease_start(self.lease(ids + f"Session-start-UTC: {bad}\n")), bad)

        def test_transcript_fallback(self):
            ids = "**Active-session:** sess-2026-09-23-opus55-r1\n"
            t1, t2 = self.start, self.start + 5 * MIN
            self.write([{"type": "summary", "summary": "s"}, "{broken", self.user("later", t2),
                        {"type": "system", "timestamp": "not a time"}, self.user("go", t1),
                        {"type": "x", "message": {"timestamp": "2000-01-01T00:00:00Z"}}])  # nested: not top-level
            self.assertEqual(lease_start(self.lease(ids), self.tr), t1)  # the EARLIEST top-level timestamp
            self.assertEqual(transcript_start(self.tr), t1)
            # Session-start-UTC outranks the transcript; a malformed one falls through to it
            self.assertEqual(lease_start(self.lease(ids + "Session-start-UTC: 2026-09-23T15:00:00Z\n"), self.tr),
                             datetime.datetime(2026, 9, 23, 15, 0, tzinfo=UTC))
            self.assertEqual(lease_start(self.lease(ids + "Session-start-UTC: later\n"), self.tr), t1)
            # a timed id never consults the transcript
            self.assertEqual(lease_start(self.lease("Active-session: sess-20260923T160000Z\n"), self.tr),
                             datetime.datetime(2026, 9, 23, 16, 0, tzinfo=UTC))
            # bounded: a record the 256 KiB bound cuts is not parsed, so a huge first record hides its timestamp
            self.write([self.user("x" * TRANSCRIPT_PREFIX_BYTES, t1), self.user("go", t2)])
            self.assertIsNone(transcript_start(self.tr))
            self.write([self.user("go", t2)])
            with open(self.tr, "a") as f:
                f.write(json.dumps(self.user("partial", t1)))  # complete but newline-less trailing record
            self.assertEqual(transcript_start(self.tr), t1)
            for bad in (None, "", os.path.join(self.tmp, "absent.jsonl"), self.tmp, 42):
                self.assertIsNone(transcript_start(bad), bad)
            # end to end through main(): the id-only lease plus the payload transcript gives the footer a start
            # main() reads the real clock, so the transcript start is taken relative to it
            self.write([self.user("go", datetime.datetime.now(UTC) - datetime.timedelta(hours=2, minutes=5))])
            p = json.dumps({"transcript_path": self.tr, "last_assistant_message": "done (session: 9h 0m)"})
            rc, out = run_main(p, {"AIQT_LEASE_FILE": self.lease(ids)})
            r = json.loads(out)["reason"]
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `(session: 9h 0m)`"), r)
            self.assertIn(", true 02:0", r)

        def test_fifo_transcript_does_not_block(self):
            fifo = os.path.join(self.tmp, "tfifo")
            os.mkfifo(fifo)
            lease = self.lease("**Active-session:** sess-2026-09-23-opus55-r1\n")
            self.assertEqual(in_subprocess("(m.transcript_start(%r), m.lease_start(%r, %r))" % (fifo, lease, fifo),
                                           timeout=HANG_TIMEOUT), "(None, None)")  # the hang guard

        def test_inactive_lease_stays_unknown(self):
            self.write([self.user("go", self.start)])
            for head in ("Active-session: none", "**Active-session:** none", "- Active-session: NONE",
                         "Active-session:", "**Active-session:**   "):
                text = f"{head}\nSession-start-UTC: 2026-09-23T14:18:00Z\nActive-session: sess-20200101T000000Z\n"
                self.assertIsNone(lease_start(self.lease(text), self.tr), head)
            # no Active-session field at all: unknown, and the transcript is not consulted
            self.assertIsNone(lease_start(self.lease("# notes\nSession-start-UTC: 2026-09-23T14:18:00Z\n"), self.tr))
            self.assertIsNone(lease_start(None, self.tr))
            self.assertIsNone(lease_start(os.path.join(self.tmp, "absent.md"), self.tr))

        def test_session_footer_checked(self):
            # start 14:18Z, now 17:45Z: true elapsed 03:27
            for ok in ("done (session: 3h 27m)", "done (Session: 3h27m)", "done (session:3h 29m )", "(session: 207m)",
                       "x\n(session: 3h 27m)\n---", "x (session: 3h 27m)\n> (session: 9h 0m)",
                       "x (session: 3h 27m) `(session: 9h 0m)`", "x (session: 3h 27m)\n```\n(session: 9h 0m)\n```"):
                self.assertIsNone(self.final(ok), ok)
            r = self.final("done (session: 2h 5m)")
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `(session: 2h 5m)` -82m, true 03:27; run `date"), r)
            self.assertIn("\"(session: 2h 5m)\" (last elapsed footer in your final message): true elapsed when "
                          "written was 03:27 (82 min BEHIND)", self.rep())
            self.assertIn("+3m", self.final("done (session: 3h 30m)"))
            self.assertIn("+33m", self.final("done (session: 4h)"))
            self.assertIn("-147m", self.final("done (session: 60m)"))
            # the same tolerances as the HH:MM form: BEHIND 10 min for an earlier message, 30 for the final
            ref, st = to_us(self.now), to_us(self.start)
            self.assertEqual(check_message("(session: 3h 17m)", ref, st, "x", BEHIND_US), [])
            self.assertIn("11 min BEHIND", check_message("(session: 3h 16m)", ref, st, "x", BEHIND_US)[0])
            self.assertIn("27 min BEHIND", check_message("(session: 3h)", ref, st, "x", BEHIND_US)[0])
            self.assertIsNone(self.final("done (session: 3h)"))  # -27m is inside the final 30
            # not footers: other shapes are not recognized (disclosed)
            for other in ("(session 9h 0m)", "(session: 9h 0m, 1 compaction)", "(9h 0m session)", "(session: 9x)"):
                self.assertIsNone(self.final("done " + other), other)
            self.assertIsNone(evaluate({"last_assistant_message": "(session: 99h)"}, self.now, None, self.sdir))

        def test_last_footer_of_either_form_wins(self):
            for ok in ("Session elapsed 09:00\nlater (session: 3h 27m)", "(session: 9h 0m)\nSession elapsed 03:27",
                       "Session elapsed 09:00 then (session: 3h 27m)", "(session: 9h 0m) then Session elapsed 03:27"):
                self.assertIsNone(self.final(ok), ok)
            r = self.final("Session elapsed 03:27\nlater (session: 9h 0m)")
            self.assertIn("\"(session: 9h 0m)\" (last elapsed footer", self.rep())
            self.assertNotIn("\"Session elapsed 03:27\"", self.rep())
            r = self.final("(session: 3h 27m) and Session elapsed 09:00")
            self.assertIn("\"Session elapsed 09:00\" (last elapsed footer", self.rep())
            self.assertEqual(self.rep().count("(last elapsed footer"), 1)
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `Session elapsed 09:00`"), r)

        def test_session_footer_scan_linear(self):
            out = in_subprocess("m.check_message('(session: '*100000+'\\n'+'(session: 1'*100000, 0, 0, 'x', 0)",
                                timeout=HANG_TIMEOUT)
            self.assertEqual(out, "[]")
            # linear: the growth from n to GROWTH * n (up to the size above), not a 5 s child timeout as the verdict
            small, large = growth_in_child(
                "def run(n):\n"
                "    assert m.check_message('(session: ' * n + '\\n' + '(session: 1' * n, 0, 0, 'x', 0) == []\n",
                12500)
            self.assertLess(large / max(small, 1e-3), LINEAR_LIMIT, (small, large))

        def test_shared_lease_code_identical_to_clock_inject(self):
            sib = _sibling_or_skip("clock-inject.py")
            spec = importlib.util.spec_from_file_location("ci_sibling", sib)
            mod = importlib.util.module_from_spec(spec)
            # the sibling is loaded with no bytecode written, so no __pycache__ is left beside the hooks
            old_dwb, sys.dont_write_bytecode = sys.dont_write_bytecode, True
            try:
                spec.loader.exec_module(mod)
            finally:
                sys.dont_write_bytecode = old_dwb
            for name in ("read_regular", "lease_file", "_utc_field", "transcript_start", "lease_start", "_is_worker",
                     "_cfg", "_sibling_or_skip", "_wall_clock_asserts", "_wall_clock_alias_fixtures"):
                self.assertEqual(inspect.getsource(getattr(mod, name)), inspect.getsource(globals()[name]), name)
            for name in ("_SESS_RE", "_LEASE_FIELD_RE", "_START_VALUE_RE", "_HEADING_RE"):
                self.assertEqual((getattr(mod, name).pattern, getattr(mod, name).flags),
                                 (globals()[name].pattern, globals()[name].flags), name)
            self.assertEqual((mod.LEASE_MAX_BYTES, mod.TRANSCRIPT_PREFIX_BYTES),
                             (LEASE_MAX_BYTES, TRANSCRIPT_PREFIX_BYTES))

        def test_shared_grammar_identical_to_sibling(self):
            sib = _sibling_or_skip("future-stamp-write.py")
            spec = importlib.util.spec_from_file_location("fsw_sibling", sib)
            mod = importlib.util.module_from_spec(spec)
            # the sibling is loaded with no bytecode written, so no __pycache__ is left beside the hooks
            old_dwb, sys.dont_write_bytecode = sys.dont_write_bytecode, True
            try:
                spec.loader.exec_module(mod)
            finally:
                sys.dont_write_bytecode = old_dwb
            self.assertEqual(mod.SCHED_KEYWORDS, SCHED_KEYWORDS)
            self.assertEqual(mod.SCHED_GAP_TOKENS, SCHED_GAP_TOKENS)
            self.assertEqual((mod.TIME_GRAMMAR, mod.ZONE_GRAMMAR), (TIME_GRAMMAR, ZONE_GRAMMAR))
            self.assertEqual((mod._SCHED_RE.pattern, mod._SCHED_RE.flags), (_SCHED_RE.pattern, _SCHED_RE.flags))
            self.assertEqual(mod.SCHED_STEMS, SCHED_STEMS)
            self.assertEqual((mod._TOKEN_RE.pattern, mod._WORDCH_RE.pattern), (_TOKEN_RE.pattern, _WORDCH_RE.pattern))
            self.assertEqual(inspect.getsource(mod.sched_exempter), inspect.getsource(sched_exempter))
            # the code and quote exemption helpers are shared verbatim too
            for name in ("_code_lines", "_code_spans", "_in_spans"):
                self.assertEqual(inspect.getsource(getattr(mod, name)), inspect.getsource(globals()[name]), name)
            for name in ("_BTICK_RE", "_FENCE_RE"):
                self.assertEqual((getattr(mod, name).pattern, getattr(mod, name).flags),
                                 (globals()[name].pattern, globals()[name].flags), name)
            # the configuration and kill-switch helpers are shared verbatim across the three hooks
            for name in ("_cfg", "_is_worker", "_sibling_or_skip", "_wall_clock_asserts",
                         "_wall_clock_alias_fixtures"):
                self.assertEqual(inspect.getsource(getattr(mod, name)), inspect.getsource(globals()[name]), name)


        # -- block cap from the hook's own counter; validity prose; worker skip --
        def test_cap_from_own_counter_five_calls(self):
            # in an earlier version, with stop_hook_active, an unreadable transcript_path, and a future-stamped
            # final message, five consecutive Stops each blocked (the transcript count was 0 and never capped). The
            # hook's own recovery-state counter now caps it: the first may block, blocking stops within the cap
            # the loop starts, as in the host, with a Stop outside it (whose block writes the state); an
            # absent state under stop_hook_active is now an unknown count and fails open
            missing = os.path.join(self.tmp, "missing-transcript.jsonl")
            lease = {"AIQT_LEASE_FILE": os.path.join(self.tmp, "no-lease.md")}  # never the host's real lease
            outs = []
            for active in (False, True, True, True, True):
                p = json.dumps({"hook_event_name": "Stop", "stop_hook_active": active, "transcript_path": missing,
                                "last_assistant_message": "[2099-01-01T00:00Z] done"})
                outs.append(json.loads(run_main(p, lease)[1] or "{}"))
            kinds = ["block" if o.get("decision") == "block" else "warn" if "systemMessage" in o else "silent"
                     for o in outs]
            self.assertEqual(kinds[0], "block", kinds)
            self.assertLessEqual(kinds.count("block"), BLOCK_CAP, kinds)
            self.assertEqual(kinds[BLOCK_CAP:], ["warn"] * (5 - BLOCK_CAP), kinds)
            self.assertIn("block cap hit", outs[-1]["systemMessage"])
            # a Stop with stop_hook_active explicitly false starts the count again, and so blocks
            p0 = json.dumps({"hook_event_name": "Stop", "stop_hook_active": False, "transcript_path": missing,
                             "last_assistant_message": "[2099-01-01T00:00Z] done"})
            self.assertEqual(json.loads(run_main(p0, lease)[1]).get("decision"), "block")

        def test_unestablishable_count_fails_open(self):
            # no usable recovery state (a non-private dir) AND a count the transcript cannot establish
            # (unreadable, or a counting gap): FAIL OPEN at once, with a one-line warning
            os.mkdir(self.sdir, 0o755)
            os.chmod(self.sdir, 0o755)
            gap = [self.user("go")] + [self.asst("working")] * (CAP_GAP_ASSISTANT + 2)
            self.write(gap)
            for tp in (os.path.join(self.tmp, "missing.jsonl"), self.tr):
                notes = []
                r = evaluate({"transcript_path": tp, "stop_hook_active": True,
                              "last_assistant_message": "[2099-01-01T00:00Z] x"}, self.now, self.start, self.sdir, notes)
                self.assertIsNone(r, tp)
                self.assertEqual(len(notes), 1, tp)
                self.assertNotIn("\n", notes[0])
                self.assertIn("block count unknown", notes[0])
                self.assertIn("UNRESOLVED", notes[0])
            # an explicit false is a new turn and still blocks; a Stop whose field is ABSENT is
            # not, so with the counter unusable it fails open too
            self.assertTrue(evaluate({"transcript_path": self.tr, "stop_hook_active": False,
                                      "last_assistant_message": "[2099-01-01T00:00Z] x"},
                                     self.now, self.start, self.sdir).startswith(BLOCK_PREFIX))
            notes = []
            self.assertIsNone(evaluate({"transcript_path": self.tr,
                                        "last_assistant_message": "[2099-01-01T00:00Z] x"},
                                       self.now, self.start, self.sdir, notes))
            self.assertIn("block count unknown", notes[0])
            self.assertEqual(block_cycles(self.tr), (0, False))
            self.assertEqual(block_cycles(os.path.join(self.tmp, "missing.jsonl")), (0, False))
            self.write(self.cycles(1))
            self.assertEqual(block_cycles(self.tr), (1, True))  # ended by the genuine user message
            # a block that cannot be RECORDED (the state dir's parent is missing, so the write fails) with an
            # unestablished transcript count would leave the next Stop unable to cap: it fails open at once
            nodir = os.path.join(self.tmp, "absent-parent", "state")
            notes = []
            self.assertIsNone(evaluate({"transcript_path": os.path.join(self.tmp, "missing.jsonl"),
                                        "stop_hook_active": True, "last_assistant_message": "[2099-01-01T00:00Z] x"},
                                       self.now, self.start, nodir, notes))
            self.assertIn("block count unknown", notes[0])

        def test_historical_and_validity_prose_passes(self):
            # an earlier version blocked truthful prose: a leading historical date line (read as the header and
            # checked for BEHIND) and a future expiry after "valid through" (no keyword then)
            for ok in ("2020-01-01T00:00Z service launched", "The certificate is valid through 2099-01-01T00:00Z.",
                       "Token valid until 2099-01-01T00:00Z", "- 2020-01-01T00:00Z launch\n- 2021-06-01T00:00Z v2",
                       "Cert valid: 2099-01-01T00:00Z", "Maintenance runs through 2099-01-01T00:00Z."):
                self.assertIsNone(self.final(ok), ok)
            # a claim of the CURRENT time is still checked: a stale bracketed header, a wrong footer, and any
            # future stamp with no schedule or validity word before it (line-leading, or mid-line)
            self.assertIn("-35m", self.final(f"{ustamp(self.now - 35 * MIN)} status"))
            self.assertTrue(self.final("x\nSession elapsed 09:00"))
            self.assertIn("true elapsed", self.rep())
            self.assertIn(AHEAD_IN, self.final("2099-01-01T00:00Z service launched"))
            self.assertIn(AHEAD_IN, self.final("launched 2099-01-01T00:00Z"))
            self.assertIn(AHEAD_IN, self.final("[2099-01-01T00:00Z] valid through"))  # a keyword never exempts a status stamp
            self.assertIn("through", SCHED_KEYWORDS)
            self.assertIn("valid", SCHED_KEYWORDS)

        def test_worker_skip_warns_and_output_error_fails_open(self):
            # residuals: a worker marker silenced the hook with no warning, and an output error escaped the
            # fail-open handlers (the exit flush failed with status 120)
            old_err, sys.stderr = sys.stderr, io.StringIO()
            try:
                rc, out = run_main(json.dumps({"last_assistant_message": "[2099-01-01T00:00Z] x"}),
                                   {"AIQT_HOOKS_WORKER": "1"})
                err = sys.stderr.getvalue()
            finally:
                sys.stderr = old_err
            self.assertEqual((rc, out), (0, ""))
            self.assertEqual(err.count("\n"), 1)
            self.assertIn("skipped, worker marker present", err)
            self.assertLessEqual(len(err.rstrip("\n")), MSG_CAP)  # one line within the cap
            if not os.path.exists("/dev/full"):
                self.skipTest("/dev/full absent")
            env = {k: v for k, v in os.environ.items() if k not in ("AIQT_HOOKS_WORKER", "ORCH_WORKER",
                                                               "ORCH_VERIFY_OWNER")}
            env["AIQT_LEASE_FILE"] = os.path.join(self.tmp, "no-lease.md")  # never the host's real lease
            with open("/dev/full", "w") as full:
                p = subprocess.run([sys.executable, "-I", "-B", os.path.abspath(__file__)], stdout=full,
                                   stderr=subprocess.PIPE, text=True, env=env, timeout=30,
                                   input=json.dumps({"last_assistant_message": "[2099-01-01T00:00Z] x"}))
            self.assertEqual(p.returncode, 0, p.stderr)

        # -- generic port: bytes payload, a failed output rescue, fail-open before evaluation --
        def test_payload_read_as_bytes(self):
            # a UTF-8 payload behind a text layer that cannot decode it: only a bytes read parses it
            msg = "[2099-01-01T00:00Z] x " + chr(0xe9) + chr(0x2603)
            raw = json.dumps({"last_assistant_message": msg}, ensure_ascii=False).encode("utf-8")
            rc, out = run_main(io.TextIOWrapper(io.BytesIO(raw), encoding="ascii"))
            self.assertEqual((rc, json.loads(out)["decision"]), (0, "block"))
            bad = io.TextIOWrapper(io.BytesIO(b"\xff\xfe{"), encoding="ascii")  # undecodable: fails open
            self.assertEqual(run_main(bad), (0, ""))

        def test_emit_rescue_failure_exits_0(self):
            code = ("import importlib.util as u, io;s=u.spec_from_file_location('m',%r);m=u.module_from_spec(s);"
                    "s.loader.exec_module(m);print('before', flush=True);b=io.StringIO();b.close();"
                    "m._emit_line('x', b);print('after', flush=True)" % os.path.abspath(__file__))
            r = subprocess.run([sys.executable, "-I", "-B", "-c", code], capture_output=True, text=True, timeout=30)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "before\n", ""))

        def test_closed_stderr_line_never_reaches_stdout(self):
            # the worker-skip line is for stderr only: with descriptor 2 closed (sys.stderr is None) it is dropped,
            # never redirected to stdout, the hook's protocol channel; the open-stderr control shows it is emitted
            env = {k: v for k, v in os.environ.items() if k not in ("ORCH_WORKER", "ORCH_VERIFY_OWNER")}
            env["AIQT_HOOKS_WORKER"] = "1"
            hook = [sys.executable, "-I", "-S", "-B", os.path.abspath(__file__)]
            close2 = "import os, sys; os.close(2); os.execv(sys.argv[1], sys.argv[1:])"
            for closed in (False, True):
                argv = [sys.executable, "-I", "-S", "-B", "-c", close2] + hook if closed else hook
                p = subprocess.run(argv, input="{}", capture_output=True, text=True, env=env, timeout=30)
                self.assertEqual((p.returncode, p.stdout), (0, ""), (closed, p.stderr))
                self.assertEqual("skipped, worker marker present" in p.stderr, not closed, (closed, p.stderr))

        def test_closed_stderr_capped_allow_note_never_reaches_stdout(self):
            # the capped allow's diagnostic line is for stderr only: with descriptor 2 closed (sys.stderr is None)
            # it is dropped, so stdout carries exactly the one systemMessage line and no stray diagnostic line
            self.write(self.cycles(3))
            self.seed(sdir=default_state_dir())  # main() keys the state under XDG_RUNTIME_DIR
            p = json.dumps({"transcript_path": self.tr, "hook_event_name": "Stop", "stop_hook_active": True,
                            "last_assistant_message": "[2099-01-01T00:00Z] still wrong"})
            old_err, sys.stderr = sys.stderr, None
            try:
                rc, out = run_main(p)
            finally:
                sys.stderr = old_err
            self.assertEqual((rc, len(out.splitlines())), (0, 1), out)
            self.assertIn("block cap hit", json.loads(out)["systemMessage"])

        def test_fail_open_before_evaluation(self):
            class Unreadable:
                def read(self, *a):
                    raise OSError("unreadable stdin")
            for stdin in (Unreadable(), "[1, 2]", '"text"', "null", ""):
                self.assertEqual(run_main(stdin), (0, ""), stdin)
            p = json.dumps({"last_assistant_message": "[2099-01-01T00:00Z] x"})
            for argv in (None, 7):  # argv that cannot be inspected fails open: exit 0, silent, nothing evaluated
                self.assertEqual(run_main(p, argv=argv), (0, ""), argv)
            rc, out = run_main(p, argv=[None, 3])  # inspectable, merely not --self-test: evaluated as a hook
            self.assertEqual((rc, json.loads(out)["decision"]), (0, "block"))

        def test_unusable_state_fails_open_under_loop(self):
            # no usable state, stop_hook_active, and a transcript whose count reads 0 (established,
            # ended by a genuine user entry) blocked before; the transcript count is never the only brake
            os.mkdir(self.sdir, 0o755)
            os.chmod(self.sdir, 0o755)
            self.write([self.user("go"), self.asst("[2099-01-01T00:00Z] x")])
            notes = []
            r = evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                          "last_assistant_message": "[2099-01-01T00:00Z] x"}, self.now, self.start, self.sdir, notes)
            self.assertIsNone(r)
            self.assertEqual(block_cycles(self.tr), (0, True))  # the transcript count read an established 0
            self.assertEqual(len(notes), 1)
            self.assertNotIn("\n", notes[0])
            self.assertIn("block count unknown", notes[0])
            # no transcript_path at all (nothing to key the counter): also fails open under the loop
            notes = []
            self.assertIsNone(evaluate({"stop_hook_active": True, "last_assistant_message": "[2099-01-01T00:00Z] x"},
                                       self.now, self.start, self.sdir, notes))
            self.assertTrue(notes)
            # a USABLE state keeps the cap behaviour: block, block, block, then capped allow
            sdir = os.path.join(self.tmp, "ok-state")
            kinds = []
            for active in (False, True, True, True):
                notes = []
                r = evaluate({"transcript_path": self.tr, "stop_hook_active": active,
                              "last_assistant_message": "[2099-01-01T00:00Z] x"}, self.now, self.start, sdir, notes)
                kinds.append("block" if r else "cap" if notes and "block cap hit" in notes[0] else "other")
            self.assertEqual(kinds, ["block", "block", "block", "cap"])

        def test_sched_keywords_match_whole_words_only(self):
            # a keyword once matched as a PREFIX, so "validated", "throughput", "duet", or "etag" exempted a
            # fabricated time after it
            for bad in ("validated 2099-01-01T00:00Z", "throughput 2099-01-01T00:00Z", "duet 2099-01-01T00:00Z",
                        "etag 2099-01-01T00:00Z", "nextcloud 2099-01-01T00:00Z", "untilx 2099-01-01T00:00Z",
                        "plannedness 2099-01-01T00:00Z", "scheduledx 2099-01-01T00:00Z"):
                self.assertIn(AHEAD_IN, self.final(bad) or "", bad)
            for ok in ("valid 2099-01-01T00:00Z", "through 2099-01-01T00:00Z", "due 2099-01-01T00:00Z",
                       "ETA 2099-01-01T00:00Z", "next_run: 2099-01-01T00:00Z", "deadlines: 2099-01-01T00:00Z",
                       "expires 2099-01-01T00:00Z", "expiry 2099-01-01T00:00Z", "expiration 2099-01-01T00:00Z",
                       "Valid-through 2099-01-01T00:00Z", "planned for 2099-01-01T00:00Z"):
                self.assertIsNone(self.final(ok), ok)

        def test_disclosures_wall_time_validity_and_counter(self):
            doc = " ".join(__doc__.split())
            for s in ("bracketed console form", "compared as local wall time", "valid", "through",
                      "could not establish", "own recovery-state counter"):
                self.assertIn(s, doc)

        # -- an externally deleted state file --
        def test_deletion_residual_closed(self):
            # an externally deleted state file was once disclosed as leaving the cap unreachable; an absent
            # state under stop_hook_active is now an unknown count and fails open, which closes that residual
            doc = " ".join(__doc__.split())
            for s in ("the block cap may never be reached", "bounded only by the host's own stop_hook_active handling"):
                self.assertNotIn(s, doc)
            for s in ("never deletes it", "UNKNOWN count: this hook writes the file", "closes the earlier residual"):
                self.assertIn(s, doc)
            # with a `system`-record feedback shape (no transcript marker) and the state deleted, the loop fails open
            self.write([self.user("go"), self.asst("x"),
                        {"type": "system", "content": "Stop hook feedback: " + BLOCK_PREFIX}, self.asst("y")])
            self.assertEqual(block_cycles(self.tr), (0, True))
            extra = {}
            self.assertEqual(load_state(self.sdir, self.tr, extra), (0, None, [], True))
            self.assertEqual(extra, {"blocks": 0, "absent": True})
            notes = []
            self.assertIsNone(evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                                        "last_assistant_message": "[2099-01-01T00:00Z] y"},
                                       self.now, self.start, self.sdir, notes))
            self.assertIn("block count unknown", notes[0])

        # -- the recovery counter across loop resets; an unconvertible claim --
        def loop7(self, cond, sdir=None):
            """Seven violating Stops (one outside the corrective loop, then six under stop_hook_active) with
            `cond` applied before each corrective Stop; returns the outcome kinds. The hook never writes the
            transcript: its bytes are compared around every Stop."""
            sdir = sdir or os.path.join(tempfile.mkdtemp(dir=self.tmp), "state")
            bad = "[2026-09-23T20:00Z] still wrong"
            self.write([self.user("go"), self.asst(bad)])
            real_load, kinds = load_state, []
            for k in range(7):
                if k:
                    if cond == "rewrite":  # (a) a rewritten transcript resets the boundary (t["reset"])
                        with open(self.tr, "w") as f:
                            f.write(json.dumps(self.user("go" + "!" * k)) + "\n" + json.dumps(self.asst(bad)) + "\n")
                    elif cond == "hookfeedback":  # (b) a synthetic user-role entry read as a genuine user message
                        self.write([self.user("Hook feedback: " + BLOCK_PREFIX), self.asst(bad)], "a")
                    elif cond in ("delete", "delete-once") and (cond == "delete" or k == 2):  # (c)
                        for p in self.state_files(sdir):  # in the per-transcript subdirectory
                            os.unlink(p)
                    elif cond in ("dirrace",):  # (d) the dir removed after the evaluation opened (and locked) it
                        calls = []

                        def racing(*a, calls=calls, **kw):
                            # the evaluation's first load_state reads through the locked descriptor;
                            # the directory is removed just before it, so the load and the save meet a removed
                            # directory (the save cannot create a file there) and the next Stop recreates it
                            calls.append(a)
                            if len(calls) == 1:
                                shutil.rmtree(sdir)
                            return real_load(*a, **kw)
                        globals()["load_state"] = racing
                    if cond in ("control", "delete", "delete-once", "dirrace"):
                        self.write([self.asst(bad)], "a")
                with open(self.tr, "rb") as f:
                    before = f.read()
                notes = []
                try:
                    r = evaluate({"transcript_path": self.tr, "stop_hook_active": k > 0,
                                  "last_assistant_message": bad}, self.now, self.start, sdir, notes)
                finally:
                    globals()["load_state"] = real_load
                with open(self.tr, "rb") as f:
                    self.assertEqual(f.read(), before, (cond, k))  # no transcript write
                kinds.append("block" if r else "cap" if notes and "block cap hit" in notes[0]
                             else "open" if notes and "block count unknown" in notes[0] else "other")
            # at most one state file: no second counter, and no `.lock` file; a directory the dirrace
            # removed during the last Stop is not recreated by that Stop's save
            names = os.listdir(sdir) if os.path.isdir(sdir) else []
            self.assertEqual(names, [] if cond == "dirrace" else [state_subdir(self.tr)], cond)
            return kinds

        def test_recovery_counter_survives_loop_resets(self):
            # in an earlier version a transcript rewrite, a synthetic "Hook feedback:" user entry, a deleted state
            # file, and a state dir removed mid-call each reset the counter, so 7 violating Stops gave 7 blocks
            self.assertEqual(self.loop7("control"), ["block"] * 3 + ["cap"] * 4)
            for cond in ("rewrite", "hookfeedback"):  # the counter is preserved while stop_hook_active holds
                self.assertEqual(self.loop7(cond), ["block"] * 3 + ["cap"] * 4, cond)
            for cond in ("delete", "dirrace"):  # an absent state mid-loop is unknown: fail open at once
                self.assertEqual(self.loop7(cond), ["block"] + ["open"] * 6, cond)
            # a single deletion mid-loop cannot re-arm the cap: the fail-open allow records the counter at the cap
            kinds = self.loop7("delete-once")
            self.assertEqual(kinds, ["block", "block", "open", "cap", "cap", "cap", "cap"])
            for cond in ("control", "rewrite", "hookfeedback", "delete", "delete-once", "dirrace"):
                self.assertLessEqual(self.loop7(cond).count("block"), BLOCK_CAP, cond)
            # outside the corrective loop an absent state is still an established 0: the violation blocks
            self.write([self.user("go"), self.asst("[2026-09-23T20:00Z] x")])
            self.assertTrue(self.ev(last_assistant_message="[2026-09-23T20:00Z] x").startswith(BLOCK_PREFIX))

        def test_unconvertible_claim_fails_open(self):
            # in an earlier version an unbracketed historical claim with a non-local abbreviation, or an invalid
            # date, was UNVERIFIABLE and blocked (misreporting UTC as a non-local abbreviation for 2020-02-30)
            for txt in ("2020-01-01 00:00 PST service launched", "2020-02-30 00:00 UTC service launched",
                        "[2020-02-30 00:00 UTC] x", "- 2020-01-01 00:00 PST launch", "[2026-13-01T00:00Z] y"):
                self.assertIsNone(self.final(txt), txt)
            # no diagnostic survives to be wrong: an unconvertible claim never appears in a block reason, and a
            # convertible violation beside it still blocks
            r = self.final("[2020-02-30 00:00 UTC] x\n[2020-01-01 00:00 PST] y\n2099-01-01T00:00Z z")
            self.assertIn("2099-01-01T00:00Z in your final message", self.rep())
            for s in ("2020-02-30", "PST", "UNVERIFIABLE"):
                self.assertNotIn(s, r)
                self.assertNotIn(s, self.rep())
            self.assertNotIn("UNVERIFIABLE and blocks", " ".join(__doc__.split()))

        # -- clean and unknown-counter passes inside a loop; randomized interleavings --
        def other_hook_feedback(self):
            # ANOTHER Stop hook's block feedback: a user-role Stop-feedback record without this hook's prefix
            return self.user("Stop hook feedback:\nstatus-header hook: your final message lacks a status header")

        def alternating(self, tp, sdir, n=16):
            """One Stop outside the corrective loop, then n - 1 under stop_hook_active, alternating a future-stamped
            heartbeat and `Done.`, which another Stop hook rejects; returns (kinds, counters)."""
            bad = "[2026-09-23T20:00Z] heartbeat"
            kinds, counters = [], []
            for k in range(n):
                final = bad if k % 2 == 0 else "Done."
                if k and os.path.exists(tp):
                    self.write([self.asst(final)], "a")
                notes = []
                r = evaluate({"transcript_path": tp, "stop_hook_active": k > 0, "last_assistant_message": final},
                             self.now, self.start, sdir, notes)
                kinds.append("block" if r else "cap" if notes and "block cap hit" in notes[0]
                             else "open" if notes else "pass")
                extra = {}
                load_state(sdir, tp, extra)
                counters.append(extra.get("blocks"))
                if os.path.exists(tp):
                    self.write([self.block_entry() if r else self.other_hook_feedback()], "a")
            return kinds, counters

        def test_clean_pass_in_loop_keeps_counter_alternating_hook(self):
            # earlier, a clean Stop inside the corrective loop reset the counter, so alternating with another
            # Stop hook that rejected the clean message gave counter 1, 0, 1, 0 and eight blocks; the counter is
            # now preserved across every Stop while stop_hook_active holds
            self.write([self.user("go"), self.asst("[2026-09-23T20:00Z] heartbeat")])
            kinds, counters = self.alternating(self.tr, self.sdir)
            self.assertLessEqual(kinds.count("block"), BLOCK_CAP, kinds)
            self.assertLessEqual(kinds[1:].count("block"), BLOCK_CAP, kinds)
            self.assertEqual(kinds, ["block", "pass", "block", "pass", "block"] + ["pass", "cap"] * 5 + ["pass"],
                             kinds)
            self.assertEqual(counters[0], 1)
            self.assertEqual(counters[1:], sorted(counters[1:]), counters)  # never decreases inside the loop
            self.assertEqual(counters[-1], BLOCK_CAP)
            # the unreadable-transcript branch (the counter written with the boundary kept) preserves it too
            missing = os.path.join(self.tmp, "missing.jsonl")
            kinds, counters = self.alternating(missing, os.path.join(self.tmp, "state-missing"), 17)
            self.assertLessEqual(kinds.count("block"), BLOCK_CAP, kinds)
            self.assertEqual(counters[1:], sorted(counters[1:]), counters)
            # a Stop with an explicit false starts a new count: the next violation blocks again
            self.assertTrue(self.ev(last_assistant_message="[2026-09-23T20:00Z] x").startswith(BLOCK_PREFIX))

        def test_unknown_counter_pass_in_loop_records_cap(self):
            # an UNREADABLE counter met by a clean pass under stop_hook_active is repaired AT the cap, never at 0
            self.write([self.user("go"), self.asst("[2026-09-23T20:00Z] x")])
            self.assertIsNotNone(self.ev(last_assistant_message="[2026-09-23T20:00Z] x"))
            key = self.key()
            with open(key, "w") as f:
                f.write("{not json")
            self.write([self.block_entry(), self.asst("Done.")], "a")
            self.assertIsNone(self.ev(stop_hook_active=True, last_assistant_message="Done."))
            extra = {}
            self.assertTrue(load_state(self.sdir, self.tr, extra)[3])
            self.assertEqual(extra["blocks"], BLOCK_CAP)
            notes = []
            self.write([self.other_hook_feedback(), self.asst("[2026-09-23T20:00Z] y")], "a")
            self.assertIsNone(evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                                        "last_assistant_message": "[2026-09-23T20:00Z] y"}, self.now, self.start,
                                       self.sdir, notes))
            self.assertIn("block cap hit", notes[0])
            doc = " ".join(__doc__.split())
            for s in ("reset to 0 ONLY by an observable new-turn", "NEVER decreases",
                      "at most BLOCK_CAP times", "gets only the blocks the run has left"):
                self.assertIn(s, doc)
            self.assertNotIn("reset to 0 only by a pass", doc)

        def test_randomized_interleavings_bounded(self):
            # the bound, re-derived: within one continuous stop_hook_active run this hook blocks at most BLOCK_CAP
            # times for ANY interleaving of other hooks' feedback, transcript contents, and clean or violating
            # messages; 600 seeded random runs, each checked Stop by Stop
            import random
            rng = random.Random(27)
            finals = ("[2026-09-23T20:00Z] heartbeat", "Done.", f"{ustamp(self.now)} fixed.",
                      "work at 2026-09-23T21:00Z", "x\nSession elapsed 09:00", f"{ustamp(self.now - 40 * MIN)} old",
                      None)
            events = ("other", "own", "work", "meta", "user", "rewrite", "delete", "corrupt", "none")
            worst = 0
            for run in range(600):
                sdir = os.path.join(self.tmp, f"rs{run}")
                missing = rng.random() < 0.1
                self.write([self.user("go"), self.asst(rng.choice(finals[:-1]))])
                tp = os.path.join(self.tmp, f"missing{run}.jsonl") if missing else self.tr
                if rng.random() < 0.5:
                    self.assertTrue(save_state(sdir, tp, 0, None, [], rng.randrange(BLOCK_CAP + 1)))
                blocks, trace, prev, touched = 0, [], None, False
                for k in range(rng.randrange(2, 18)):
                    final = rng.choice(finals)
                    if k and not missing:
                        for ev in rng.sample(events, rng.randrange(1, 3)):
                            if ev == "other":
                                self.write([self.other_hook_feedback()], "a")
                            elif ev == "own":
                                self.write([self.block_entry()], "a")
                            elif ev == "work":
                                self.write([self.asst("working")] * rng.randrange(1, 13), "a")
                            elif ev == "meta":
                                self.write([self.user("m", isMeta=True), self.asst("meta", isMeta=True)], "a")
                            elif ev == "user":  # a user-role entry the hook reads as a genuine user message
                                self.write([self.user("Hook feedback: " + BLOCK_PREFIX)], "a")
                            elif ev == "rewrite":  # the transcript rewritten under the same path
                                with open(tp, "w") as f:
                                    f.write(json.dumps(self.user("go" + "!" * k)) + "\n")
                            elif ev in ("delete", "corrupt") and os.path.isdir(sdir):  # external state damage
                                touched = True
                                for p in self.state_files(sdir):  # in the per-transcript subdirectories
                                    if ev == "delete":
                                        os.unlink(p)
                                    else:
                                        with open(p, "w") as f:
                                            f.write("{bad")
                        if final is not None:
                            self.write([self.asst(final)], "a")
                    payload = {"transcript_path": tp, "stop_hook_active": k > 0}
                    if final is not None or missing:
                        payload["last_assistant_message"] = final or "Done."
                    notes = []
                    r = evaluate(payload, self.now, self.start, sdir, notes)
                    trace.append((k, final, "block" if r else notes[0][:40] if notes else "pass"))
                    blocks += bool(r)
                    if r and not missing:
                        self.write([self.block_entry()], "a")
                    extra = {}
                    ok = load_state(sdir, tp, extra)[3]
                    cur = extra.get("blocks") if ok and not extra.get("absent") else None
                    if k and cur is not None and prev is not None and not touched:
                        self.assertGreaterEqual(cur, prev, (run, trace))  # never decreases inside the loop
                    prev, touched = (cur if k else None), False
                    self.assertLessEqual(blocks, BLOCK_CAP, (run, trace))
                worst = max(worst, blocks)
            self.assertEqual(worst, BLOCK_CAP)  # the bound is reached, so the runs exercise it

        # -- concurrent Stops, an unavailable lock, and a counter that is never lowered --
        def test_concurrent_stops_cannot_rearm_counter(self):
            # an earlier bound assumed serialized Stops; two concurrent evaluations for one transcript
            # (a clean Stop A loads 1 and pauses before saving; a violating Stop B loads 1, saves 2, and blocks; A
            # saves 1; repeated) gave eight blocks; the whole load, evaluate, and save now runs under a per-transcript
            # exclusive NON-BLOCKING lock, and a Stop that cannot take it fails open with the counter unchanged
            bad = "[2026-09-23T20:00Z] heartbeat"
            self.write([self.user("go"), self.asst(bad)])
            self.assertTrue(self.ev(last_assistant_message=bad).startswith(BLOCK_PREFIX))  # counter 1
            real_save, paused, resume = save_state, threading.Event(), threading.Event()

            def parking_save(*a, **k):  # A parks after loading the counter, before saving it
                if threading.current_thread().name == "A":
                    paused.set()
                    resume.wait(10)
                return real_save(*a, **k)

            def counter():
                extra = {}
                load_state(self.sdir, self.tr, extra)
                return extra.get("blocks")

            b_kinds, counters = [], []
            globals()["save_state"] = parking_save
            try:
                for _ in range(8):
                    paused.clear()
                    resume.clear()
                    out = {"notes": []}

                    def run_a(out=out):
                        out["r"] = evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                                             "last_assistant_message": "Done."}, self.now, self.start, self.sdir,
                                            out["notes"])
                    a = threading.Thread(name="A", target=run_a)
                    a.start()
                    try:
                        self.assertTrue(paused.wait(10))  # A has loaded the counter (and holds the lock)
                        notes = []
                        r = evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                                      "last_assistant_message": bad}, self.now, self.start, self.sdir, notes)
                        b_kinds.append("block" if r else notes[0] if notes else "pass")
                    finally:
                        resume.set()
                        a.join(10)
                    self.assertFalse(a.is_alive())
                    self.assertEqual((out.get("r"), out["notes"]), (None, []))  # A's clean pass, unaffected
                    counters.append(counter())
            finally:
                globals()["save_state"] = real_save
            self.assertEqual(sum(k == "block" for k in b_kinds), 0, b_kinds)
            for k in b_kinds:
                self.assertIn("another evaluation holds the state lock", k)
                self.assertIn("block counter unchanged", k)
                self.assertLessEqual(len(k), MSG_CAP)  # one line within the cap
                self.assertNotIn("\n", k)
            self.assertEqual(counters, [1] * 8)
            # serialized Stops after the overlap still count up to the cap and stop blocking
            kinds = []
            for _ in range(3):
                notes = []
                r = evaluate({"transcript_path": self.tr, "stop_hook_active": True, "last_assistant_message": bad},
                             self.now, self.start, self.sdir, notes)
                kinds.append("block" if r else "cap" if notes and "block cap hit" in notes[0] else "other")
            self.assertEqual(kinds, ["block", "block", "cap"])
            # across PROCESSES too: while another process holds the lock (on the state DIRECTORY), a
            # Stop fails open and writes nothing
            key = self.key()
            lockp = os.path.dirname(key)  # the transcript's own state subdirectory
            with open(key, "rb") as f:
                before = f.read()
            holder = subprocess.Popen([sys.executable, "-I", "-B", "-c",
                                       "import fcntl, os, sys\n"
                                       "fd = os.open(sys.argv[1], os.O_RDONLY | os.O_DIRECTORY)\n"
                                       "fcntl.flock(fd, fcntl.LOCK_EX)\n"
                                       "print('held', flush=True)\n"
                                       "sys.stdin.readline()\n", lockp],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
            try:
                self.assertEqual(holder.stdout.readline().strip(), "held")
                for active in (False, True):
                    notes = []
                    self.assertIsNone(evaluate({"transcript_path": self.tr, "stop_hook_active": active,
                                                "last_assistant_message": bad}, self.now, self.start, self.sdir,
                                               notes))
                    self.assertIn("holds the state lock", notes[0])
                    self.assertLessEqual(len(notes[0]), MSG_CAP)
                with open(key, "rb") as f:
                    self.assertEqual(f.read(), before)  # no state change, the counter included
            finally:
                holder.stdin.close()
                holder.wait(10)
                holder.stdout.close()
            self.assertTrue(self.ev(last_assistant_message=bad).startswith(BLOCK_PREFIX))  # the lock is released

        def test_lock_unavailable_writes_no_state(self):
            # locking unavailable (no fcntl, or a flock the filesystem refuses, on a usable private state
            # dir): the Stop writes no state, so unless it is an explicit new turn it cannot block (it fails
            # open with a warning; a Stop whose field is ABSENT fails open too); an explicit false
            # still blocks on its final message, as for an unpersistable state (test_state_unpersistable_...)
            import errno
            bad = "[2026-09-23T20:00Z] heartbeat"
            self.write([self.user("go"), self.asst(bad)])
            self.seed(1)
            key = self.key()
            with open(key, "rb") as f:
                before = f.read()
            real_fcntl = globals().get("fcntl")

            class RefusingFcntl:  # a filesystem that refuses flock
                LOCK_EX, LOCK_NB = getattr(real_fcntl, "LOCK_EX", 2), getattr(real_fcntl, "LOCK_NB", 4)

                @staticmethod
                def flock(fd, op):
                    raise OSError(errno.ENOLCK, "no locks available")
            for how in ("nofcntl", "refused"):
                globals()["fcntl"] = None if how == "nofcntl" else RefusingFcntl
                try:
                    notes = []
                    self.assertIsNone(evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                                                "last_assistant_message": bad}, self.now, self.start, self.sdir,
                                               notes), how)
                    self.assertIn("block count unknown", notes[0], how)
                    self.assertTrue(evaluate({"transcript_path": self.tr, "stop_hook_active": False,
                                              "last_assistant_message": bad}, self.now,
                                             self.start, self.sdir).startswith(BLOCK_PREFIX), how)
                    notes = []
                    self.assertIsNone(evaluate({"transcript_path": self.tr, "last_assistant_message": bad},
                                               self.now, self.start, self.sdir, notes), how)
                    self.assertIn("block count unknown", notes[0], how)
                    dfd, status = lock_state(self.sdir, self.tr)
                    try:
                        self.assertEqual(status, "unavailable", how)
                        self.assertIsNotNone(dfd, how)  # open for reads only
                    finally:
                        if dfd is not None:
                            os.close(dfd)
                finally:
                    globals()["fcntl"] = real_fcntl
                with open(key, "rb") as f:
                    self.assertEqual(f.read(), before, how)
                self.assertEqual(os.listdir(self.sdir), [state_subdir(self.tr)], how)
            # with no usable private state dir (not private; a symlink to a private dir, which is not followed; a
            # regular file) there is nothing to serialize and no state can be read or written: on an explicit
            # false a bad final message still blocks; under an explicit true, and with the field
            # absent, the Stop fails open as before
            public = os.path.join(self.tmp, "public")
            os.mkdir(public, 0o755)
            os.chmod(public, 0o755)
            link = os.path.join(self.tmp, "link")
            os.symlink(self.sdir, link)
            plain = os.path.join(self.tmp, "plain")
            with open(plain, "w") as f:
                f.write("x")
            for sdir in (public, link, plain):
                self.assertEqual(lock_state(sdir, self.tr), (None, "nodir"), sdir)
                self.assertTrue(evaluate({"transcript_path": self.tr, "stop_hook_active": False,
                                          "last_assistant_message": bad}, self.now,
                                         self.start, sdir).startswith(BLOCK_PREFIX), sdir)
                notes = []
                self.assertIsNone(evaluate({"transcript_path": self.tr, "last_assistant_message": bad},
                                           self.now, self.start, sdir, notes), sdir)
                self.assertIn("block count unknown", notes[0], sdir)
                notes = []
                self.assertIsNone(evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                                            "last_assistant_message": bad}, self.now, self.start, sdir, notes), sdir)
                self.assertIn("block count unknown", notes[0], sdir)
            self.assertEqual(os.listdir(public), [])
            with open(key, "rb") as f:
                self.assertEqual(f.read(), before)  # the symlinked dir was not followed

        def test_save_never_lowers_counter_inside_loop(self):
            # defence in depth against a writer that ignores the (advisory) lock: under stop_hook_active the save
            # re-reads the stored counter and never writes a lower value, and a block whose write would not RAISE
            # the stored counter is not recorded, so it fails open
            bad = "[2026-09-23T20:00Z] heartbeat"
            real_tm = turn_messages

            def raising(*a, **k):  # between this Stop's load and its save, another writer records 2
                self.assertTrue(save_state(self.sdir, self.tr, 0, None, [], 2))
                return real_tm(*a, **k)

            def counter():
                extra = {}
                load_state(self.sdir, self.tr, extra)
                return extra.get("blocks")

            for final, expect in (("Done.", "pass"), (bad, "open")):
                self.write([self.user("go"), self.asst(bad)])
                self.seed(1)
                notes = []
                globals()["turn_messages"] = raising
                try:
                    r = evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                                  "last_assistant_message": final}, self.now, self.start, self.sdir, notes)
                finally:
                    globals()["turn_messages"] = real_tm
                kind = "block" if r else "open" if notes and "block count unknown" in notes[0] else "pass"
                self.assertEqual(kind, expect, final)
                self.assertEqual(counter(), 2, final)  # the other writer's higher value, never the loaded 1
            # outside the corrective loop the count legitimately restarts: no re-read, the Stop's own value is written
            self.write([self.user("go"), self.asst("Done.")])
            self.seed(2)
            self.assertIsNone(self.ev(last_assistant_message="Done."))
            self.assertEqual(counter(), 0)

        def test_disclosures_serialized_stops_lock(self):
            doc = " ".join(__doc__.split())
            for s in ("That bound assumes the Stops for one transcript are SERIALIZED", "NON-BLOCKING lock",
                      "Two OVERLAPPING Stops", "no state is ever written"):
                self.assertIn(s, doc)
            src = inspect.getsource(_evaluate)
            for s in ("CONCURRENCY. The argument below", "DISCHARGED by the lock", "never writes a value lower"):
                self.assertIn(s, " ".join(src.split()))

        # -- disturbed overlaps, a removed state directory, and directory-relative state I/O --
        def overlap_disturbed(self, mode, n=8, serial=8):
            """A regression of the serialized-Stop lock: an initial block records 1; then `n` times a clean Stop A
            (stop_hook_active) takes the lock, loads and RE-READS the counter, and parks at a barrier just before
            its save (inside save_state, which save() reaches only after its final re-read); `mode` disturbs the
            synchronization or the state meanwhile ("unlink-lock": delete only the *.lock file(s), the attack
            on an earlier `.lock`-file lock; "rename-dir": rename the state dir away and recreate it empty;
            "delete-state": delete the state file; "rename-subdir": rename the transcript's state subdirectory away and recreate
            it empty; "rmtree-subdir": remove that subdirectory); a violating Stop B (stop_hook_active) runs to
            completion; A resumes and saves. Then
            `serial` more violating Stops. Returns (B kinds, serial kinds, the counter after each B, blocks in
            the stop_hook_active run)."""
            bad = "[2026-09-23T20:00Z] heartbeat"
            self.write([self.user("go"), self.asst(bad)])
            self.assertTrue(self.ev(last_assistant_message=bad).startswith(BLOCK_PREFIX))  # counter 1
            real_save, paused, resume = save_state, threading.Event(), threading.Event()

            def parking_save(*a, **k):
                if threading.current_thread().name == "A":
                    paused.set()
                    resume.wait(10)
                return real_save(*a, **k)

            def counter():
                extra = {}
                ok = load_state(self.sdir, self.tr, extra)[3]
                return extra.get("blocks") if ok and not extra.get("absent") else None

            def kind(r, notes):
                return ("block" if r else "busy" if notes and "holds the state lock" in notes[0]
                        else "cap" if notes and "block cap hit" in notes[0]
                        else "open" if notes and "block count unknown" in notes[0] else "pass")
            b_kinds, s_kinds, counters, active_blocks = [], [], [], 0
            globals()["save_state"] = parking_save
            try:
                for i in range(n):
                    paused.clear()
                    resume.clear()
                    out = {"notes": []}

                    def run_a(out=out):
                        out["r"] = evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                                             "last_assistant_message": "Done."}, self.now, self.start, self.sdir,
                                            out["notes"])
                    a = threading.Thread(name="A", target=run_a)
                    a.start()
                    try:
                        self.assertTrue(paused.wait(10), (mode, i))  # A is past its final re-read
                        if mode == "unlink-lock":
                            for x in os.listdir(self.sdir):
                                if x.endswith(".lock"):
                                    os.unlink(os.path.join(self.sdir, x))
                        elif mode == "rename-dir":
                            os.rename(self.sdir, f"{self.sdir}.old{i}")
                            os.mkdir(self.sdir, 0o700)
                        elif mode == "delete-state":
                            os.unlink(self.key())
                        elif mode == "rename-subdir":
                            sub = os.path.dirname(self.key())
                            os.rename(sub, f"{sub}.old{i}")
                            os.mkdir(sub, 0o700)
                        elif mode == "rmtree-subdir":
                            shutil.rmtree(os.path.dirname(self.key()))
                        notes = []
                        r = evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                                      "last_assistant_message": bad}, self.now, self.start, self.sdir, notes)
                        b_kinds.append(kind(r, notes))
                        active_blocks += bool(r)
                    finally:
                        resume.set()
                        a.join(10)
                    self.assertFalse(a.is_alive())
                    self.assertEqual((out.get("r"), out["notes"]), (None, []), (mode, i))  # A's clean pass
                    counters.append(counter())
            finally:
                globals()["save_state"] = real_save
            for _ in range(serial):
                notes = []
                r = evaluate({"transcript_path": self.tr, "stop_hook_active": True, "last_assistant_message": bad},
                             self.now, self.start, self.sdir, notes)
                s_kinds.append(kind(r, notes))
                active_blocks += bool(r)
            return b_kinds, s_kinds, counters, active_blocks

        def test_disturbed_overlap_stays_bounded(self):
            # with an earlier per-file lock, deleting ONLY the `.lock` file while A was parked after its final
            # counter re-read let B lock a new inode, record 2, and block; A then saved 1; repeated, eight blocks in
            # one run (counter 1, 2, 1, ...). The hook now locks a state DIRECTORY and does every state read and
            # write through that one locked descriptor, so no single-file unlink replaces the lock identity (the
            # locked directory is the transcript's own state subdirectory, which is disturbed here too)
            for mode in ("unlink-lock", "rename-dir", "delete-state", "rename-subdir", "rmtree-subdir"):
                b_kinds, s_kinds, counters, active_blocks = self.overlap_disturbed(mode)
                trace = (mode, b_kinds, s_kinds, counters)
                # 1 + 8 overlapping pairs (16 Stops) + 8 serial Stops: the run's blocks stay within the cap (the
                # initial block recorded 1, so at most BLOCK_CAP - 1 more)
                self.assertLessEqual(active_blocks, BLOCK_CAP - 1, trace)
                self.assertEqual(counters, sorted(counters), trace)  # never decreases inside the loop
                self.assertFalse([x for x in os.listdir(self.sdir) if x.endswith(".lock")], trace)  # no lock file
                if mode in ("rename-dir", "rename-subdir", "rmtree-subdir"):
                    # B meets the NEW directory's absent state: an unknown count, so it fails open and records the
                    # cap; A's save lands in the orphaned directory, harmlessly (or, removed, nowhere)
                    self.assertEqual(b_kinds, ["open"] * 8, trace)
                    self.assertEqual(counters, [BLOCK_CAP] * 8, trace)
                    self.assertEqual(s_kinds, ["cap"] * 8, trace)
                    if mode == "rename-dir":
                        extra = {}
                        self.assertTrue(load_state(f"{self.sdir}.old0", self.tr, extra)[3])
                        self.assertEqual(extra["blocks"], 1)  # A's value, written into the orphan
                    elif mode == "rename-subdir":
                        with open(os.path.join(f"{os.path.dirname(self.key())}.old0", STATE_FILE)) as f:
                            self.assertEqual(json.load(f)["blocks"], 1)  # A's value, written into the orphan
                else:
                    # the directory lock is still HELD by A: B fails open unchecked, the counter unchanged at 1
                    self.assertEqual(b_kinds, ["busy"] * 8, trace)
                    self.assertEqual(counters, [1] * 8, trace)
                    self.assertEqual(s_kinds, ["block"] * (BLOCK_CAP - 1) + ["cap"] * (8 - BLOCK_CAP + 1), trace)
                self.tearDown()
                self.setUp()

        def test_dir_removed_mid_evaluation_save_fails_safe(self):
            # rm -r of the locked directory while A is parked: A's save cannot create a file in a removed directory
            # (it fails, never raising), and the next Stop recreates the dir, finds the state ABSENT, and under
            # stop_hook_active fails open and records the cap
            bad = "[2026-09-23T20:00Z] heartbeat"
            self.write([self.user("go"), self.asst(bad)])
            self.assertTrue(self.ev(last_assistant_message=bad).startswith(BLOCK_PREFIX))
            real_save, paused, resume, got = save_state, threading.Event(), threading.Event(), {}

            def parking_save(*a, **k):
                paused.set()
                resume.wait(10)
                got["saved"] = real_save(*a, **k)
                return got["saved"]
            globals()["save_state"] = parking_save
            a = threading.Thread(target=lambda: got.setdefault("r", evaluate(
                {"transcript_path": self.tr, "stop_hook_active": True, "last_assistant_message": bad},
                self.now, self.start, self.sdir, got.setdefault("notes", []))))
            try:
                a.start()
                self.assertTrue(paused.wait(10))
                shutil.rmtree(self.sdir)
            finally:
                resume.set()
                a.join(10)
                globals()["save_state"] = real_save
            self.assertIs(got["saved"], False)
            self.assertIsNone(got["r"])  # its block could not be recorded, so it failed open
            self.assertIn("block count unknown", got["notes"][0])
            notes = []
            self.assertIsNone(evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                                        "last_assistant_message": bad}, self.now, self.start, self.sdir, notes))
            self.assertIn("block count unknown", notes[0])
            extra = {}
            self.assertTrue(load_state(self.sdir, self.tr, extra)[3])
            self.assertEqual(extra["blocks"], BLOCK_CAP)

        def test_state_io_is_relative_to_the_locked_dir(self):
            # every state read and write of an evaluation goes through the one locked directory descriptor: with
            # the lock held, the path is renamed away and a DIFFERENT private directory put in its place; the load
            # and the save still reach the locked (original) directory, and nothing is written to the new one
            # (the locked directory is the transcript's own state subdirectory; both the subdirectory and
            # the whole root are moved and replaced)
            self.write([self.user("go"), self.asst("[2026-09-23T20:00Z] x")])
            for moved in ("subdir", "root"):
                self.seed(1)
                sub = os.path.dirname(self.key())
                path = sub if moved == "subdir" else self.sdir
                dfd, status = lock_state(self.sdir, self.tr)
                try:
                    self.assertEqual(status, "held", moved)
                    os.rename(path, path + ".moved")
                    os.mkdir(path, 0o700)
                    extra = {}
                    self.assertEqual(load_state(None, self.tr, extra, dfd)[3], True, moved)
                    self.assertEqual(extra, {"blocks": 1, "reset": False, "unknown": False}, moved)
                    self.assertTrue(save_state(None, self.tr, 0, None, [], 2, dfd), moved)
                    self.assertEqual(os.listdir(path), [], moved)
                    msub = sub + ".moved" if moved == "subdir" else os.path.join(self.sdir + ".moved",
                                                                                  state_subdir(self.tr))
                    self.assertEqual(os.listdir(msub), [STATE_FILE], moved)
                    # the lock is on the directory INODE: the moved directory is still held, the new one is free
                    probe = os.open(msub, os.O_RDONLY | os.O_DIRECTORY)
                    try:
                        with self.assertRaises(BlockingIOError):
                            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    finally:
                        os.close(probe)
                    other, st2 = lock_state(self.sdir, self.tr)
                    self.assertEqual(st2, "held", moved)
                    os.close(other)
                finally:
                    os.close(dfd)
                shutil.rmtree(path + ".moved")
                shutil.rmtree(self.sdir)

        def test_disclosures_state_directory_flock(self):
            doc = " ".join(__doc__.split())
            for s in ("fcntl.flock on the private state DIRECTORY itself", "no single-file unlink can replace",
                      "there is no `.lock` file now", "rewrites the state file directly while holding no lock"):
                self.assertIn(s, doc)
            # the per-user contention of the earlier state-root lock is gone with the per-transcript lock (see test_disclosures_per_transcript_lock_and_pruning)
            self.assertNotIn("DIFFERENT sessions of the same user also contend", doc)
            src = " ".join(inspect.getsource(_evaluate).split())
            for s in ("SYNCHRONIZATION IDENTITY, per transcript", "ORPHANED directory", "while holding no lock",
                      "outside the threat model"):
                self.assertIn(s, src)
            self.assertNotIn('".lock"', inspect.getsource(lock_state))

        # -- per-transcript locking and state pruning --
        def test_other_transcripts_are_not_serialized(self):
            # an earlier lock was the per-USER state directory, held for a whole evaluation
            # (about 1.2 s on a 49 MiB transcript), so every OTHER session's Stop overlapping it was allowed
            # unchecked; the lock is now the transcript's own state subdirectory, so only the same transcript's
            # Stops contend
            bad = "[2026-09-23T20:00Z] heartbeat"
            self.write([self.user("go"), self.asst(bad)])
            tr1 = self.tr
            self.write([self.user("go"), self.asst(bad)])
            tr2 = self.tr
            real_save, paused, resume = save_state, threading.Event(), threading.Event()

            def parking_save(*a, **k):  # A (transcript 1) parks inside its evaluation, holding its lock
                if threading.current_thread().name == "A":
                    paused.set()
                    resume.wait(10)
                return real_save(*a, **k)
            globals()["save_state"] = parking_save
            out = {"notes": []}
            a = threading.Thread(name="A", target=lambda: out.setdefault("r", evaluate(
                {"transcript_path": tr1, "last_assistant_message": bad}, self.now, self.start, self.sdir,
                out["notes"])))
            try:
                a.start()
                self.assertTrue(paused.wait(10))
                # a Stop of ANOTHER transcript is evaluated (it blocks), never skipped as busy
                notes = []
                r = evaluate({"transcript_path": tr2, "last_assistant_message": bad}, self.now, self.start,
                             self.sdir, notes)
                self.assertTrue(r and r.startswith(BLOCK_PREFIX), (r, notes))
                self.assertEqual(notes, [])
                # a Stop of the SAME transcript still finds the lock held and fails open unchecked
                notes = []
                self.assertIsNone(evaluate({"transcript_path": tr1, "last_assistant_message": bad}, self.now,
                                           self.start, self.sdir, notes))
                self.assertIn("holds the state lock", notes[0])
            finally:
                resume.set()
                a.join(10)
                globals()["save_state"] = real_save
            self.assertFalse(a.is_alive())
            self.assertTrue(out["r"].startswith(BLOCK_PREFIX))
            # across processes: a holder of the state ROOT directory's flock (an earlier version's lock identity) no longer
            # serializes anything, while a holder of a transcript's subdirectory serializes that transcript only
            for held, busy in ((self.sdir, ()), (os.path.dirname(self.key(tr1)), (tr1,))):
                holder = subprocess.Popen([sys.executable, "-I", "-B", "-c",
                                           "import fcntl, os, sys\n"
                                           "fd = os.open(sys.argv[1], os.O_RDONLY | os.O_DIRECTORY)\n"
                                           "fcntl.flock(fd, fcntl.LOCK_EX)\n"
                                           "print('held', flush=True)\n"
                                           "sys.stdin.readline()\n", held],
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
                try:
                    self.assertEqual(holder.stdout.readline().strip(), "held")
                    for tp in (tr1, tr2):
                        notes = []
                        r = evaluate({"transcript_path": tp, "last_assistant_message": bad}, self.now, self.start,
                                     self.sdir, notes)
                        if tp in busy:
                            self.assertIsNone(r, (held, tp))
                            self.assertIn("holds the state lock", notes[0])
                        else:
                            self.assertTrue(r and r.startswith(BLOCK_PREFIX), (held, tp, r, notes))
                finally:
                    holder.stdin.close()
                    holder.wait(10)
                    holder.stdout.close()

        def test_prune_state_policy(self):
            # the per-transcript subdirectories are bounded by pruning: a Stop that CREATES its subdirectory then
            # removes (at most PRUNE_BATCH of) the subdirectories unwritten for PRUNE_AGE_NS, never one an
            # evaluation holds locked, never a name without the subdirectory shape, never through a symlink
            bad = "[2026-09-23T20:00Z] heartbeat"
            old_s = (time.time_ns() - PRUNE_AGE_NS) / 1e9 - 3600
            trs = {}
            for name in ("old", "locked", "recent"):
                self.write([self.user("go"), self.asst(bad)])
                trs[name] = self.tr
                self.assertTrue(self.ev(last_assistant_message=bad).startswith(BLOCK_PREFIX), name)
            subs = {name: os.path.dirname(self.key(tp)) for name, tp in trs.items()}
            self.assertEqual(sorted(os.listdir(self.sdir)), sorted(os.path.basename(s) for s in subs.values()))
            for name in ("old", "locked"):
                os.utime(subs[name], (old_s, old_s))
            other = os.path.join(self.sdir, "keepme")  # a name without the subdirectory shape
            os.mkdir(other, 0o700)
            os.utime(other, (old_s, old_s))
            target = os.path.join(self.tmp, "elsewhere")  # a subdirectory-shaped SYMLINK is never followed
            os.mkdir(target, 0o700)
            os.utime(target, (old_s, old_s))
            link = os.path.join(self.sdir, _sha("link") + ".d")
            os.symlink(target, link)
            # a Stop on an EXISTING transcript creates nothing, so it prunes nothing
            self.write([self.asst("Done.")], "a")
            self.tr = trs["recent"]
            self.assertIsNone(self.ev(last_assistant_message="Done."))
            self.assertTrue(os.path.isdir(subs["old"]))
            held, status = lock_state(self.sdir, trs["locked"])  # an evaluation holding the old subdirectory
            try:
                self.assertEqual(status, "held")
                self.write([self.user("go"), self.asst("Done.")])  # a NEW transcript: its Stop prunes
                self.assertIsNone(self.ev(last_assistant_message="Done."))
            finally:
                os.close(held)
            names = os.listdir(self.sdir)
            self.assertNotIn(os.path.basename(subs["old"]), names)  # unlocked and 7+ days unwritten: removed
            for kept in (subs["locked"], subs["recent"], other, link):
                self.assertIn(os.path.basename(kept), names)
            self.assertIn(state_subdir(self.tr), names)
            self.assertTrue(os.path.isdir(target))
            self.assertTrue(os.path.isfile(self.key(trs["locked"])))
            # the pruned transcript's state is gone: outside the loop it is evaluated afresh, and inside a
            # corrective loop its Stop fails open (an absent state is an unknown count), never blocks
            notes = []
            self.assertIsNone(evaluate({"transcript_path": trs["old"], "stop_hook_active": True,
                                        "last_assistant_message": bad}, self.now, self.start, self.sdir, notes))
            self.assertIn("block count unknown", notes[0])
            # that Stop re-created the pruned transcript's subdirectory, so it pruned too: the old subdirectory
            # that was locked before, no longer held, is removed now
            self.assertFalse(os.path.exists(subs["locked"]))
            self.assertTrue(os.path.isdir(subs["old"]))
            # the batch bound: at most PRUNE_BATCH removals per prune
            for i in range(PRUNE_BATCH + 5):
                d = os.path.join(self.sdir, _sha(f"bulk{i}") + ".d")
                os.mkdir(d, 0o700)
                with open(os.path.join(d, STATE_FILE), "w") as f:
                    f.write("{}")
                os.utime(d, (old_s, old_s))
            self.assertEqual(prune_state(self.sdir), PRUNE_BATCH)
            self.assertEqual(prune_state(self.sdir), 5)  # the rest
            self.assertEqual(prune_state(self.sdir), 0)
            self.assertEqual(prune_state(os.path.join(self.tmp, "no-such-root")), 0)  # never creates the root
            self.assertFalse(os.path.exists(os.path.join(self.tmp, "no-such-root")))

        def test_disclosures_per_transcript_lock_and_pruning(self):
            doc = " ".join(__doc__.split())
            for s in ("only Stops of the SAME transcript contend", "about 1.2 s on a 49 MiB turn", "PRUNING",
                      "a NON-BLOCKING exclusive flock on it succeeds", "it has not been written for 7 days",
                      "neither read nor removed by the per-transcript lock code", "named by the SHA-256 of transcript_path plus `.d`"):
                self.assertIn(s, doc)
            self.assertNotIn("the window is one evaluation, milliseconds", doc)
            src = " ".join(inspect.getsource(_evaluate).split())
            for s in ("SYNCHRONIZATION IDENTITY, per transcript", "PRUNING: prune_state()", "treats exactly as an external deletion"):
                self.assertIn(s, src)
            self.assertEqual((PRUNE_AGE_NS, PRUNE_SCAN, PRUNE_BATCH), (7 * 86400 * 10 ** 9, 4096, 32))

        # -- the prune cursor reaches every subdirectory --
        def test_prune_cursor_reaches_every_subdirectory(self):
            # earlier, every prune examined the same first PRUNE_SCAN entries in directory order, so an
            # eligible stale subdirectory listed beyond them was never removed; a persisted cursor over the sorted
            # names now advances each prune. The stale one is created between two runs of PRUNE_SCAN recent ones,
            # so it lies beyond the first PRUNE_SCAN entries whichever way the filesystem orders creation
            os.makedirs(self.sdir, 0o700)
            os.chmod(self.sdir, 0o700)
            old_s = (time.time_ns() - PRUNE_AGE_NS) / 1e9 - 3600
            recent = [_sha(f"recent{i}") + ".d" for i in range(2 * PRUNE_SCAN)]
            stale = _sha("stale") + ".d"
            for name in recent[:PRUNE_SCAN] + [stale] + recent[PRUNE_SCAN:]:
                os.mkdir(os.path.join(self.sdir, name), 0o700)
            os.utime(os.path.join(self.sdir, stale), (old_s, old_s))
            with os.scandir(self.sdir) as it:
                order = [e.name for e in it]
            self.assertGreaterEqual(order.index(stale), PRUNE_SCAN)  # beyond a directory-order window
            removed = [prune_state(self.sdir) for _ in range(3)]
            self.assertEqual(sum(removed), 1, removed)
            names = set(os.listdir(self.sdir))
            self.assertNotIn(stale, names)
            self.assertTrue(set(recent) <= names)  # nothing recent is removed
            # the cursor persists between prunes and is dropped once a prune has examined every name
            self.assertEqual(prune_state(self.sdir), 0)
            cur = os.path.join(self.sdir, PRUNE_CURSOR)
            self.assertTrue(os.path.isfile(cur))  # 2 * PRUNE_SCAN names: a prune never covers them all
            def read_cursor():
                fd = os.open(self.sdir, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    return _read_prune_cursor(fd)
                finally:
                    os.close(fd)
            self.assertTrue(_is_state_subdir(read_cursor()))
            for junk in ("not a name", "../" + stale):
                with open(cur, "w") as f:
                    f.write(junk)
                self.assertIsNone(read_cursor())
            os.unlink(cur)
            with open(os.path.join(self.tmp, "planted"), "w") as f:
                f.write(stale)
            os.symlink(os.path.join(self.tmp, "planted"), cur)  # a symlinked cursor is never followed
            self.assertIsNone(read_cursor())
            os.unlink(cur)
            small = os.path.join(self.tmp, "small")
            os.mkdir(small, 0o700)
            for i in range(3):
                os.mkdir(os.path.join(small, _sha(f"s{i}") + ".d"), 0o700)
            self.assertEqual(prune_state(small), 0)
            self.assertNotIn(PRUNE_CURSOR, os.listdir(small))  # a prune that examined every name keeps no cursor
            doc = " ".join(__doc__.split())
            for s in ("starting just after a persisted CURSOR name and wrapping around", "every eligible subdirectory "
                      "is eventually examined and removed", "a backlog drains only as new transcripts arrive"):
                self.assertIn(s, doc)
            self.assertNotIn("which each later new transcript continues to remove", doc)

        # -- every message stays on one line within the cap --
        def test_messages_one_line_within_cap(self):
            # ONE stdout line per Stop; the reason keeps BLOCK_PREFIX and the first violation verbatim in
            # a code span (whole, never shortened), then extras that fit; stderr gets ONE different line
            for lit in ("2099-01-01T00:00Z", "2099-01-01 00:00:00 UTC", "2099-01-01T00:00:00.123456789+05:30"):
                old_err, sys.stderr = sys.stderr, io.StringIO()
                try:
                    rc, out = run_main(json.dumps({"last_assistant_message": f"[{lit}] x\n2099-02-01T00:00Z y"}))
                    err = sys.stderr.getvalue()
                finally:
                    sys.stderr = old_err
                self.assertEqual((rc, len(out.splitlines())), (0, 1), out)
                r = json.loads(out)["reason"]
                self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `{lit}` +"), r)
                self.assertNotIn("\u2026", r)
                self.assertIn("; +1 more", r)
                self.assertNotIn("\n", r)
                self.assertLessEqual(len(r), MSG_CAP)
                self.assertEqual(len(err.splitlines()), 1, err)
                self.assertIn(f"; first: timestamp {lit} in your final message: ", err)  # never cut
                self.assertRegex(err, r" min AHEAD of when it was written \(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\)\n$")
                self.assertIn("diag: block, 2 claim(s)", err)
                self.assertNotIn(r, err)
            # a footer-only block echoes the footer, its compact offset, and the true elapsed
            self.assertTrue(self.final("x\nSession elapsed 09:00").startswith(
                f"{BLOCK_PREFIX}: `Session elapsed 09:00` +333m, true 03:27"))
            # _fit keeps the core whole past the cap
            self.assertEqual(_fit("x" * (MSG_CAP + 20), [" a"], MSG_CAP), "x" * (MSG_CAP + 20))
            self.assertEqual(_fit("a\nb", ["\nc"], 10), "a b c")
            # _first_claim: the FIRST violation in report order, a footer included; else None
            foot = '"(session: 9h 0m)" (last elapsed footer in x): true elapsed when written was 02:05 (415 min AHEAD)'
            stamp = "timestamp 2099-01-01T00:00Z in x: 5 min AHEAD of when it was written (2026-09-23T17:45:00Z)"
            self.assertEqual(_first_claim([foot, stamp]), ("(session: 9h 0m)", "+415m, true 02:05"))
            self.assertEqual(_first_claim([stamp, foot]), ("2099-01-01T00:00Z", "+5m"))
            self.assertIsNone(_first_claim(["... and 3 more distinct violation(s) not listed"]))
            # the fail-open note: one line within the cap, and its diagnostic line is a different line
            notes, diag = [], []
            self.assertIsNone(evaluate({"stop_hook_active": True, "last_assistant_message": "[2099-01-01T00:00Z] x"},
                                       self.now, self.start, self.sdir, notes, diag=diag))
            self.assertEqual((len(notes), len(diag)), (1, 1), (notes, diag))
            self.assertNotIn("\n", notes[0])
            self.assertLessEqual(len(notes[0]), MSG_CAP)
            self.assertIn("1 UNRESOLVED: `2099-01-01T00:00Z` +", notes[0])  # the note names the claim
            self.assertIn("diag: fail-open allow", diag[0])
            self.assertIn("2099-01-01T00:00Z", diag[0])
            self.assertNotIn("\r", diag[0])
            self.assertNotIn(notes[0], diag[0])

        # -- block-message ordering, the violation count and the fit of later extras --
        def test_final_message_violation_shown_first(self):
            # the final message's violation is shown first; earlier, an older message's timestamp was shown ahead of the final message's footer, so the
            # reason pointed at history and hid the error that blocks the next response, its true value included
            ents = [self.user("go"), self.asst("[2026-09-23T22:25:00Z] x")]
            r = self.ev(ents, last_assistant_message="Done.\nSession elapsed 09:00")
            self.assertTrue(self.report[0].startswith('"Session elapsed 09:00"'), self.report)
            self.assertEqual(r[:r.index(";")], f"{BLOCK_PREFIX}: `Session elapsed 09:00` +333m, true 03:27")
            self.assertIn("; +1 more", r)
            self.assertLessEqual(len(r), MSG_CAP)
            # a timestamp first in the final message is shown first, ahead of the final footer
            r = self.final("[2026-09-23T22:25:00Z] x\nSession elapsed 09:00")
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `2026-09-23T22:25:00Z` +280m; +1 more"), r)

        def test_count_always_shown_one_correction_per_block(self):
            # undisclosed violations once used up the block cap. Each block now says how many remain;
            # four violations corrected one per block, the real reasons fed back as the host's feedback records
            lits = [f"2099-01-0{d}T00:00Z" for d in (1, 2, 3, 4)]
            msg = " ".join(lits)
            self.write([self.user("go"), self.asst(msg)])
            seen = []
            for k in range(3):
                r = self.ev(stop_hook_active=k > 0, last_assistant_message=msg)
                self.assertTrue(r and r.startswith(f"{BLOCK_PREFIX}: `{lits[k]}` +"), (k, r))
                self.assertIn(f"; +{3 - k} more", r)
                self.assertLessEqual(len(r), MSG_CAP)
                self.assertNotIn("\n", r)
                fb = dict(type="user", timestamp=iso(self.now),
                          message=dict(role="user", content=FEEDBACK_PREFIX + ":\n[python3 hook]: " + r))
                self.assertTrue(_is_block_marker(fb))  # the marker the block-cycle counter reads survives
                msg = " ".join(lits[k + 1:])
                self.write([fb, self.asst(msg)], "a")
                seen.append(block_cycles(self.tr))
            self.assertEqual(seen, [(1, True), (2, True), (3, True)])
            # the cap reached with one claim left: the warning counts it AND names it
            notes = []
            payload = dict(transcript_path=self.tr, hook_event_name="Stop", stop_hook_active=True,
                           last_assistant_message=msg)
            self.assertIsNone(evaluate(payload, self.now, self.start, self.sdir, notes))
            self.assertIn(f"block cap hit ({BLOCK_CAP}); ALLOWED, 1 UNRESOLVED: `{lits[3]}` +", notes[0])
            self.assertLessEqual(len(notes[0]), MSG_CAP)
            # the count is reserved even beside the longest literal, and counts violations past MAX_REPORTED
            r = self.final(" ".join(f"2099-01-{d:02d}T00:00:00.123456789+05:30" for d in range(1, 26)))
            self.assertIn("; +24 more", r)
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `2099-01-01T00:00:00.123456789+05:30` +"), r)  # the literal is whole
            self.assertLessEqual(len(r), MSG_CAP)

        def test_footer_block_keeps_true_elapsed(self):
            # a footer block keeps its offset and true elapsed; both were once dropped for common footer forms
            for txt in ("x\nSession elapsed: 08:07", "x\n**Session elapsed** 08:07", "x\n_Session elapsed_: 08:07",
                        "x\nSession elapsed \u2014 08:07"):
                r = self.final(txt)
                self.assertIn("` +280m, true 03:27", r, repr(txt))
                self.assertLessEqual(len(r), MSG_CAP)
            self.assertIn("` -147m, true 03:27", self.final("x\nSession elapsed 01:00"))
            # a long footer is echoed WHOLE in the code span, never shortened
            r = self.final("x\nSession -_-_-_-elapsed :_:_:_:9999:00")
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `Session -_-_-_-elapsed :_:_:_:9999:00` +599733m, true "
                                         "03:27"), r)
            self.assertLessEqual(len(r), MSG_CAP)
            # the helper: the literal whole at any length, on one line; no claim, the head alone
            self.assertEqual(_claim_line("H" * 95, ("a" * 150, "+5m")), "H" * 95 + ": `" + "a" * 150 + "` +5m")
            self.assertEqual(_claim_line("H" * 95, None), "H" * 95)
            self.assertEqual(_claim_line("a\nb", ("c", "+5m")), "a b: `c` +5m")

        def test_fit_reaches_shorter_later_extra(self):
            # _fit tries every extra; an earlier _fit stopped at the first extra that did not fit
            self.assertEqual(_fit("ab", [" c", "y" * 200, " d"], 10), "ab c d")
            self.assertEqual(_fit("ab", [("y" * 20, " z"), " d"], 10), "ab z d")
            self.assertEqual(_fit("ab", [("y" * 20, "w" * 20)], 10), "ab")
            # a block with room names both clocks (`date` gives the local time), then the
            # future-fact hint and UTC now, all within the soft cap; a header stamp AHEAD gets the truncation rule
            # in the hint's place
            self.assertEqual(self.final("at 2026-09-23T20:00Z x"), f"{BLOCK_PREFIX}: `2026-09-23T20:00Z` +135m; run "
                             f"`date`, `date -u`{HINT[0]}; UTC now 2026-09-23T17:45:00Z")
            self.assertEqual(self.final("[2026-09-23T20:00Z] x"), f"{BLOCK_PREFIX}: `2026-09-23T20:00Z` +135m; run "
                             f"`date`, `date -u`{TRUNCATE}; UTC now 2026-09-23T17:45:00Z")
            # every block through main() is one stdout line within the cap, with one stderr line
            for txt in ("[2099-01-01T00:00Z] x", "[2099-01-01 00:00:00 UTC] x", "2099-01-01T00:00Z 2099-01-02T00:00Z"):
                old_err, sys.stderr = sys.stderr, io.StringIO()
                try:
                    rc, out = run_main(json.dumps(dict(last_assistant_message=txt)))
                    err = sys.stderr.getvalue()
                finally:
                    sys.stderr = old_err
                self.assertEqual((rc, len(out.splitlines()), len(err.splitlines())), (0, 1, 1), (out, err))
                r = json.loads(out)["reason"]
                self.assertTrue(r.startswith(BLOCK_PREFIX + ": `"), r)
                self.assertLessEqual(len(r), MSG_CAP)

        # -- long and extreme claims keep the count; violations carry the remedy and hint --
        def test_long_timestamp_whole_with_count(self):
            # a long, supported literal stays whole; an earlier version cut it in the middle to fit 100 characters
            lit = "2099-01-01T00:00:00.123456789+05:30"
            r = self.final(f"[{lit}] x\n2099-02-01T00:00Z y")
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `{lit}` +38011725m; +1 more"), r)
            self.assertNotIn("\u2026", r)
            self.assertEqual(self.diag[0].split("; first: ", 1)[1], self.report[0])  # the diagnostic is never cut
            # a core past the soft cap is still sent whole, with no extras
            self.assertEqual(_fit("x" * 250, [REMEDY, HINT], MSG_CAP), "x" * 250)

        def test_extreme_elapsed_keeps_count_and_claim(self):
            # the count and claim survive an extreme elapsed; a year-0001 lease start once pushed the count out of the reason and the
            # claim out of the fail-open note
            lease = os.path.join(self.tmp, "lease.md")
            with open(lease, "w") as f:
                f.write("Active-session: qa-00010101T000000Z\n")
            start = lease_start(lease)
            self.assertEqual(start, datetime.datetime(1, 1, 1, tzinfo=UTC))
            self.write([self.user("go"), self.asst("2099-01-01T00:00Z")])
            claim = "`Session elapsed 00:00` -1065429705m, true 17757161:45"
            r = evaluate({"transcript_path": self.tr, "hook_event_name": "Stop", "stop_hook_active": False,
                          "last_assistant_message": "Session elapsed 00:00"}, self.now, start, self.sdir)
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: {claim}; +1 more"), r)
            notes = []
            self.assertIsNone(evaluate({"stop_hook_active": True, "last_assistant_message": "Session elapsed 00:00"},
                                       self.now, start, os.path.join(self.tmp, "fresh"), notes))
            self.assertEqual(notes, [f"stamp-truth-stop: block count unknown; ALLOWED, 1 UNRESOLVED: {claim}"])

        def test_two_violations_carry_remedy(self):
            # two violations still carry the remedy; it once did not fit in 100 characters
            r = self.final("2099-01-01T00:00Z 2099-01-02T00:00Z")
            self.assertIn("`2099-01-01T00:00Z` +38012055m; +1 more; run `date`, `date -u`", r)
            self.assertLessEqual(len(r), MSG_CAP)
            old_err, sys.stderr = sys.stderr, io.StringIO()
            try:
                rc, out = run_main(json.dumps(dict(last_assistant_message="2099-01-01T00:00Z 2099-01-02T00:00Z")))
            finally:
                sys.stderr = old_err
            self.assertEqual(rc, 0)
            self.assertIn("; +1 more; run `date`, `date -u`", json.loads(out)["reason"])

        def test_future_time_carries_hint(self):
            # the reason says how a genuine future fact passes; an earlier reason omitted it
            r = self.final("The eclipse occurs 2027-08-02T18:00:00Z.")
            self.assertEqual(r, f"{BLOCK_PREFIX}: `2027-08-02T18:00:00Z` +450735m; run `date`, `date -u`; a genuine "
                                "future time: put it in a `code span` or after 'due'; UTC now 2026-09-23T17:45:00Z")
            # the hint is only for a time AHEAD: not for a footer, nor for a stamp BEHIND
            self.assertNotIn(HINT[1][2:12], self.final("x\nSession elapsed 09:00"))
            self.assertNotIn(HINT[1][2:12], self.final("[2026-09-23T10:00Z] x") or "")
            # the hint is skipped, never cut, when it does not fit; the shorter form is tried first
            self.assertEqual(_fit("x" * 150, [HINT], MSG_CAP), "x" * 150 + HINT[1])
            self.assertEqual(_fit("x" * 170, [HINT], MSG_CAP), "x" * 170)

        # -- a hidden footer still gets the true elapsed --
        def test_hidden_footer_gets_true_elapsed(self):
            # earlier, a timestamp shown first hid a wrong footer behind "+1 more" with no true elapsed, so
            # the footer could be corrected only after a later block
            r = self.final("[2026-09-23T18:30:00Z] done\nSession elapsed 09:00")
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `2026-09-23T18:30:00Z` +45m; +1 more; run `date`"), r)
            self.assertIn("; elapsed now 03:27", r)
            self.assertLessEqual(len(r), MSG_CAP)
            # placed before UTC now when both fit
            r = self.final("[2026-09-23T10:00Z] x\nSession elapsed 09:00")
            self.assertTrue(r.endswith("; elapsed now 03:27; UTC now 2026-09-23T17:45:00Z"), r)
            # not added when the footer is the claim shown (it already carries `true HH:MM`), nor with no footer
            self.assertNotIn("elapsed now", self.final("x\nSession elapsed 09:00"))
            self.assertNotIn("elapsed now", self.final("2099-01-01T00:00Z 2099-01-02T00:00Z"))
            # an earlier message's wrong footer behind the final message's timestamp also gets it
            ents = [self.user("go"), self.asst("x\nSession elapsed 09:00")]
            r = self.ev(ents, last_assistant_message="[2026-09-23T18:30:00Z] done")
            self.assertIn("; +1 more", r)
            self.assertIn("; elapsed now 03:27", r)
            # skipped, never cut, when it does not fit; UTC now (shorter) is still tried
            self.assertEqual(_fit("x" * 185, ["; elapsed now 03:27", "; UTC now 2026"], MSG_CAP),
                             "x" * 185 + "; UTC now 2026")
            self.assertTrue(_is_footer('"Session elapsed 09:00" (last elapsed footer in x): true elapsed when written '
                                       'was 03:27 (333 min AHEAD)'))
            self.assertFalse(_is_footer("timestamp 2099-01-01T00:00Z in x: 5 min AHEAD of when it was written"))
            doc = " ".join(__doc__.split())
            self.assertIn('"; elapsed now HH:MM" (the true session elapsed', doc)

        # -- footers past the reported maximum, footer whitespace, uncut messages, a FIFO at the prune cursor --
        def test_footer_past_max_reported_gets_true_elapsed(self):
            # a wrong footer past the MAX_REPORTED truncation still adds "; elapsed now" (it once never did)
            stamps = " ".join(f"2099-01-{d:02d}T00:00Z" for d in range(1, MAX_REPORTED + 1))
            r = self.final(stamps + "\nSession elapsed 09:00")
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `2099-01-01T00:00Z` +38012055m; +{MAX_REPORTED} more"), r)
            self.assertFalse(any(_is_footer(v) for v in self.report))  # the footer is past the report truncation
            self.assertIn("; elapsed now 03:27", r)
            self.assertLessEqual(len(r), MSG_CAP)
            # not added when only timestamps lie past the truncation
            self.assertNotIn("elapsed now", self.final(stamps + " 2099-02-01T00:00Z"))
            # sibling: a time AHEAD past the truncation still carries the future-fact hint (MAX_REPORTED earlier
            # messages each with a header BEHIND, then one AHEAD)
            ents = [self.user("go")] + [self.asst(f"[2026-09-23T10:{d:02d}Z] x") for d in range(MAX_REPORTED)]
            r = self.ev(ents, last_assistant_message="ok")
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `2026-09-23T10:00Z` -465m; +{MAX_REPORTED - 1} more"), r)
            self.assertNotIn(HINT[1][2:12], r)
            r = self.ev(ents + [self.asst("2099-01-01T00:00Z")], last_assistant_message="ok")
            self.assertIn(f"; +{MAX_REPORTED} more", r)
            self.assertFalse(any(" min AHEAD" in v for v in self.report))  # past the report truncation
            self.assertIn(HINT[1][2:12], r)

        def test_footer_literal_whitespace_collapsed(self):
            # the documented contract states the whitespace exception precisely
            r = self.final("(session:  9h)")
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `(session: 9h)` +"), r)
            self.assertIn('"(session: 9h)"', self.report[0])
            r = self.final("x\nSession \t  elapsed \t 09:00")
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `Session elapsed 09:00` +333m, true 03:27"), r)
            r = self.final("(session:" + " " * 100000 + "9h)")
            self.assertTrue(r.startswith(f"{BLOCK_PREFIX}: `(session: 9h)` +333m, true 03:27"), r)
            self.assertLessEqual(len(r), MSG_CAP)
            # a timestamp's literal is verbatim (no collapsing applies to it)
            self.assertTrue(self.final("[2099-01-01T00:00:00.123456789+05:30] x").startswith(
                f"{BLOCK_PREFIX}: `2099-01-01T00:00:00.123456789+05:30` +"))
            doc = " ".join(__doc__.split())
            self.assertIn("a timestamp or status stamp VERBATIM; an elapsed-footer literal verbatim except that each "
                          "internal whitespace run is collapsed to one space, which keeps", doc)

        def test_every_message_one_line_never_cut(self):
            # the requirement: no multi-line hook text; the first rejected timestamp and the diagnostic whole
            texts = ("[2099-01-01T00:00:00.123456789+05:30] a\r\nb\u2028c 2099-02-01T00:00Z",
                     "x\nSession elapsed 09:00", "x\rSession elapsed: 08:07\r",
                     " ".join(f"2099-01-{d:02d}T00:00:00.123456789+05:30" for d in range(1, 26)),
                     "[2026-09-23 13:45:00 UTC] fine\n\nThe launch is 2099-01-01T00:00Z.")
            for txt in texts:
                msgs = []
                for active in (False, True):
                    notes, report, diag = [], [], []
                    sdir = tempfile.mkdtemp(dir=self.tmp)
                    r = evaluate({"stop_hook_active": active, "last_assistant_message": txt}, self.now, self.start,
                                 sdir, notes, report=report, diag=diag)
                    msgs += [m for m in [r] + notes + diag if m]
                    self.assertEqual(len(diag), 1, txt)
                    self.assertEqual(diag[0].split("; first: ", 1)[1], " ".join(report[0].splitlines()), txt)
                    lit = _first_claim(report)[0]
                    for m in [r] + notes:
                        if m:
                            self.assertIn(f": `{lit}` ", m)
                self.assertEqual(len(msgs), 4, (txt, msgs))
                for m in msgs:
                    self.assertNotIn("\n", m)
                    self.assertNotIn("\r", m)
                    self.assertEqual(len(m.splitlines()), 1, m)
                if "2099" not in txt:
                    continue  # main() reads no lease here, so a footer alone is not checked through it
                old_err, sys.stderr = sys.stderr, io.StringIO()
                try:
                    rc, out = run_main(json.dumps(dict(last_assistant_message=txt)))
                    err = sys.stderr.getvalue()
                finally:
                    sys.stderr = old_err
                self.assertEqual((rc, len(out.splitlines()), len(err.splitlines())), (0, 1, 1), (out, err))
                self.assertEqual(len(json.loads(out)["reason"].splitlines()), 1)

        def test_fifo_at_prune_cursor_never_hangs(self):
            # a FIFO planted at prune-cursor once blocked an earlier write-only open forever, so
            # a Stop that pruned past a whole window hung. The cursor is now written only through an exclusively
            # created regular temporary renamed over it. Run in a SUBPROCESS with a hard deadline, so a regression
            # fails the test instead of hanging the suite. A FIFO at the state file, and a directory at the
            # cursor, are exercised too; no temporary file is ever left behind.
            child = (
                "import datetime, hashlib, importlib.util, json, os, stat, sys, time\n"
                "spec = importlib.util.spec_from_file_location('sts32', sys.argv[1])\n"
                "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
                "tmp = sys.argv[2]; sdir = os.path.join(tmp, 'state'); os.mkdir(sdir, 0o700)\n"
                "m.PRUNE_SCAN = 8  # a prune that cannot cover every name, so it writes the cursor\n"
                "for i in range(m.PRUNE_SCAN + 1):\n"
                "    os.mkdir(os.path.join(sdir, hashlib.sha256(f'r{i}'.encode()).hexdigest() + '.d'), 0o700)\n"
                "cur = os.path.join(sdir, m.PRUNE_CURSOR); os.mkfifo(cur, 0o600)\n"
                "tr = os.path.join(tmp, 't.jsonl')\n"
                "with open(tr, 'w') as f:\n"
                "    f.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': 'go'}}) + '\\n')\n"
                "now = datetime.datetime.now(datetime.timezone.utc)\n"
                "r = m.evaluate({'transcript_path': tr, 'last_assistant_message': 'Done.'}, now, now, sdir, [])\n"
                "assert r is None, r\n"
                "assert stat.S_ISREG(os.lstat(cur).st_mode), 'the cursor was not replaced by a regular file'\n"
                "fd = os.open(sdir, os.O_RDONLY | os.O_DIRECTORY)\n"
                "assert m._is_state_subdir(m._read_prune_cursor(fd))\n"
                "os.unlink(cur); os.mkfifo(cur, 0o600)\n"
                "m._write_prune_cursor(fd, 'x' * 64 + '.d')\n"
                "assert stat.S_ISREG(os.lstat(cur).st_mode)\n"
                "os.unlink(cur); os.mkdir(cur, 0o700)  # a directory at the cursor: the rename fails, fail open\n"
                "m._write_prune_cursor(fd, 'x' * 64 + '.d')\n"
                "assert stat.S_ISDIR(os.lstat(cur).st_mode)\n"
                "sub = os.path.join(sdir, m.state_subdir(tr)); st = os.path.join(sub, m.STATE_FILE)\n"
                "if os.path.lexists(st):\n"
                "    os.unlink(st)\n"
                "os.mkfifo(st, 0o600)  # a FIFO at the state file: read and save never block\n"
                "assert m.load_state(sdir, tr)[3] is False\n"
                "assert m.save_state(sdir, tr, 0, None, [], 0) is True\n"
                "assert stat.S_ISREG(os.lstat(st).st_mode)\n"
                "left = [n for d in (sdir, sub) for n in os.listdir(d) if n.endswith('.tmp')]\n"
                "assert not left, left\n"
                "print('CHILD-OK')\n")
            p = subprocess.run([sys.executable, "-I", "-B", "-c", child, os.path.abspath(__file__), self.tmp],
                               capture_output=True, text=True, timeout=30)
            self.assertEqual((p.returncode, p.stdout.strip()), (0, "CHILD-OK"), p.stderr[-2000:])
            src = " ".join(inspect.getsource(_write_prune_cursor).split())
            self.assertIn("os.O_EXCL", src)
            self.assertIn("os.replace(tmp, PRUNE_CURSOR", src)
            self.assertNotIn("O_TRUNC", src)
            self.assertIn("never by opening the existing entry", " ".join(__doc__.split()))

        # -- an absent stop_hook_active field is not a new turn --
        def run_ev(self, sdir, final, append=None):
            """One Stop from a test payload that omits the stop_hook_active field; returns (outcome kind, notes)."""
            if append:
                self.write(append, "a")
            notes = []
            r = evaluate({"transcript_path": self.tr, "hook_event_name": "Stop", "last_assistant_message": final},
                         self.now, self.start, sdir, notes)
            return ("block" if r else "cap" if notes and "block cap hit" in notes[0]
                    else "open" if notes and "block count unknown" in notes[0] else "pass"), notes

        def test_cap_binds_when_the_field_is_absent(self):
            # the defect: a Stop without the field was read as a new turn, so the count restarted at every Stop
            # and the cap never bound; a host that omits the field could be refused at every stop. An absent
            # field is not a new turn: the count goes on from the stored value and blocking stays capped. The
            # first Stop (an absent state, outside any known loop) still read an established 0 and blocked
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-a")
            self.write([self.user("go"), self.asst(bad)])
            kinds = []
            for k in range(6):
                kind, _ = self.run_ev(sdir, bad, append=[self.block_entry(), self.asst(bad)] if k else None)
                kinds.append(kind)
            self.assertEqual(kinds, ["block"] * BLOCK_CAP + ["cap"] * (6 - BLOCK_CAP))
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual(extra["blocks"], BLOCK_CAP)

        def test_explicit_false_still_starts_a_new_count(self):
            # a payload field of exactly False is a new-turn statement from the platform: the count restarts,
            # so the next violating turn end is refused once more with a fresh count of 1
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-af")
            self.write([self.user("go"), self.asst(bad)])
            self.run_ev(sdir, bad)
            for _ in range(3):
                self.run_ev(sdir, bad, append=[self.block_entry(), self.asst(bad)])
            self.assertEqual(self.run_ev(sdir, bad)[0], "cap")
            payload = {"transcript_path": self.tr, "stop_hook_active": False, "last_assistant_message": bad}
            r = evaluate(payload, self.now, self.start, sdir)
            self.assertTrue(r and r.startswith(BLOCK_PREFIX))
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual(extra["blocks"], 1)

        def test_allowed_stop_never_resets_the_count(self):
            # a pass without the field preserves the count (two hooks that each reset at their own allowed
            # stop could refuse in turn without bound), so after it the run has only its remaining blocks
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-ap")
            self.write([self.user("go"), self.asst(bad)])
            kinds = [self.run_ev(sdir, bad)[0]]
            kinds.append(self.run_ev(sdir, bad, append=[self.block_entry(), self.asst(bad)])[0])
            kinds.append(self.run_ev(sdir, "Done.", append=[self.block_entry(), self.asst("Done.")])[0])
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual(extra["blocks"], 2)  # the allowed stop neither reset nor raised the count
            kinds.append(self.run_ev(sdir, bad, append=[self.other_hook_feedback(), self.asst(bad)])[0])
            kinds.append(self.run_ev(sdir, bad, append=[self.block_entry(), self.asst(bad)])[0])
            self.assertEqual(kinds, ["block", "block", "pass", "block", "cap"])

        def test_new_user_message_starts_a_new_count(self):
            # a NEW genuine user message past the boundary is the observable new-turn signal (this hook
            # registers only Stop, so the transcript is its UserPromptSubmit analogue): the count restarts;
            # under an explicit true the same message never resets the counter
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-au")
            self.write([self.user("go"), self.asst(bad)])
            self.run_ev(sdir, bad)
            for _ in range(3):
                self.run_ev(sdir, bad, append=[self.block_entry(), self.asst(bad)])
            self.assertEqual(self.run_ev(sdir, bad, append=[self.block_entry(), self.asst(bad)])[0], "cap")
            self.assertEqual(self.run_ev(sdir, bad, append=[self.user("try again"), self.asst(bad)])[0], "block")
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual(extra["blocks"], 1)
            for _ in range(2):
                self.run_ev(sdir, bad, append=[self.block_entry(), self.asst(bad)])
            self.write([self.user("try harder"), self.asst(bad)], "a")
            notes = []
            self.assertIsNone(evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                                        "last_assistant_message": bad}, self.now, self.start, sdir, notes))
            self.assertIn("block cap hit", notes[0])

        def test_unusable_counter_without_the_field_fails_open(self):
            # with the field absent the hook may be inside a corrective loop, so an unusable counter fails
            # open exactly as under an explicit true (the own counter is the required brake), where such a
            # turn end used to be refused with no bound available
            bad = "[2026-09-23T20:00Z] still wrong"
            self.write([self.user("go"), self.asst(bad)])
            self.seed()
            with open(self.key(), "w") as f:
                f.write("{not json")
            kind, notes = self.run_ev(self.sdir, bad)
            self.assertEqual(kind, "open")
            self.assertIn("block count unknown", notes[0])
            # the fail-open allow recorded the cap, so the loop stays capped until a new-turn signal
            self.assertEqual(self.run_ev(self.sdir, bad, append=[self.block_entry(), self.asst(bad)])[0], "cap")

        def test_save_never_lowers_counter_without_the_field(self):
            # the save's monotonic re-read also covers a Stop whose field is absent: a concurrent
            # writer's higher count is never overwritten with a lower one, and a block whose write would not
            # raise it fails open as unrecorded (test_save_never_lowers_counter_inside_loop, field absent)
            bad = "[2026-09-23T20:00Z] heartbeat"
            real_tm = turn_messages

            def raising(*a, **k):  # between this Stop's load and its save, another writer records 2
                self.assertTrue(save_state(self.sdir, self.tr, 0, None, [], 2))
                return real_tm(*a, **k)

            for final, expect in (("Done.", "pass"), (bad, "open")):
                # no genuine user message in the scanned span, so the Stop is not an observed new turn
                self.write([self.block_entry(), self.asst(final)])
                self.seed(1)
                globals()["turn_messages"] = raising
                try:
                    kind, _ = self.run_ev(self.sdir, final)
                finally:
                    globals()["turn_messages"] = real_tm
                self.assertEqual(kind, expect, final)
                extra = {}
                self.assertTrue(load_state(self.sdir, self.tr, extra)[3])
                self.assertEqual(extra["blocks"], 2, final)  # the other writer's higher value, never lowered

        # -- an unsaved or rewritten boundary must not re-arm the new-turn reset --
        def test_failed_save_user_message_fails_open_absent_state(self):
            # the defect: `fresh` required only `persist` (the lock taken), not a SAVED boundary, so with
            # every save failing (os.replace raising ENOSPC here; an unwritable subdirectory equally) the
            # same user message re-armed the reset at every Stop, each block went unrecorded, and the hook
            # blocked without limit. A block on a user-message new turn whose boundary save fails now takes
            # the unrecorded-block fail-open instead; here from an initially ABSENT state
            import errno
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-ba")
            self.write([self.user("go"), self.asst(bad)])
            real = os.replace

            def enospc(*a, **k):
                raise OSError(errno.ENOSPC, "No space left on device")
            kinds = []
            os.replace = enospc
            try:
                for k in range(4):
                    kinds.append(self.run_ev(sdir, bad,
                                             append=[self.block_entry(), self.asst(bad)] if k else None)[0])
            finally:
                os.replace = real
            self.assertEqual(kinds, ["open"] * 4)  # fails open every time, never blocks repeatedly
            self.assertFalse(os.path.exists(self.key(sdir=sdir)))  # the failed saves wrote no state at all

        def test_failed_save_user_message_fails_open_capped_state(self):
            # the second vector: an existing CAPPED state, then one new genuine user message whose boundary
            # can no longer be saved (os.replace raising ENOSPC). The reset is never consumed, so each Stop
            # re-reads the same message: every one fails open, none blocks, and the capped counter survives
            import errno
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-bb")
            self.write([self.user("go"), self.asst(bad)])
            kinds = [self.run_ev(sdir, bad, append=[self.block_entry(), self.asst(bad)] if k else None)[0]
                     for k in range(4)]
            self.assertEqual(kinds, ["block"] * BLOCK_CAP + ["cap"])  # the capped state the vector starts at
            real = os.replace

            def enospc(*a, **k):
                raise OSError(errno.ENOSPC, "No space left on device")
            kinds = []
            os.replace = enospc
            try:
                kinds.append(self.run_ev(sdir, bad, append=[self.user("try again"), self.asst(bad)])[0])
                for _ in range(3):
                    kinds.append(self.run_ev(sdir, bad, append=[self.block_entry(), self.asst(bad)])[0])
            finally:
                os.replace = real
            self.assertEqual(kinds, ["open"] * 4)
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual(extra["blocks"], BLOCK_CAP)  # the capped count survived every failed save

        def test_transcript_rewrite_never_restarts_the_count(self):
            # a record rewritten inside the TAIL_BYTES window invalidates the stored boundary, so the scan
            # is RESET and re-reads the turn from the start, meeting the OLD genuine user message again;
            # before, each such Stop read it as a new turn and the cap never bound where the host omits the
            # field. A reset scan is never a new turn: the count goes on and the cap binds
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-bc")
            self.write([self.user("go"), self.asst(bad)])
            kinds = [self.run_ev(sdir, bad)[0]]
            for _ in range(3):
                # rewrite the newest record inside the TAIL_BYTES window: b"still" becomes b"STILL" below,
                # so FIVE bytes of the record differ
                with open(self.tr, "r+b") as f:
                    data = f.read()
                    i = data.rindex(b"still wrong")
                    self.assertGreaterEqual(i, len(data) - TAIL_BYTES)
                    f.seek(i)
                    f.write(b"STILL")
                kinds.append(self.run_ev(sdir, bad, append=[self.block_entry(), self.asst(bad)])[0])
            self.assertEqual(kinds, ["block"] * BLOCK_CAP + ["cap"])
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual(extra["blocks"], BLOCK_CAP)

        def test_unknown_counter_pass_without_the_field_records_cap(self):
            # the absent-field sibling of test_unknown_counter_pass_in_loop_records_cap: a PASS meeting
            # an UNREADABLE counter repairs the state AT the cap, as a readable integer, never as 0 or a
            # non-integer, so the loop is capped at the next violation instead of failing open from then on
            bad = "[2026-09-23T20:00Z] still wrong"
            self.write([self.block_entry(), self.asst("Done.")])  # no genuine user message: not a new turn
            self.seed()
            with open(self.key(), "w") as f:
                f.write("{not json")
            self.assertEqual(self.run_ev(self.sdir, "Done.")[0], "pass")
            extra = {}
            self.assertTrue(load_state(self.sdir, self.tr, extra)[3])  # repaired to a READABLE state
            self.assertEqual(extra["blocks"], BLOCK_CAP)  # at the cap, never 0 or a non-integer
            self.assertEqual(self.run_ev(self.sdir, bad, append=[self.block_entry(), self.asst(bad)])[0],
                             "cap")

        def test_non_bool_field_values_cap_as_absent(self):
            # the field is trusted only as an exact Boolean: null, "true", "false", 1, 0, and "" are each
            # read as ABSENT (neither an explicit true nor an explicit-false new turn), so the count runs
            # to the cap: block three times, then capped allows
            bad = "[2026-09-23T20:00Z] still wrong"
            for i, v in enumerate((None, "true", "false", 1, 0, "")):
                sdir = os.path.join(self.tmp, f"sd-bv{i}")
                self.write([self.user("go"), self.asst(bad)])
                kinds = []
                for k in range(5):
                    if k:
                        self.write([self.block_entry(), self.asst(bad)], "a")
                    notes = []
                    r = evaluate({"transcript_path": self.tr, "hook_event_name": "Stop",
                                  "stop_hook_active": v, "last_assistant_message": bad},
                                 self.now, self.start, sdir, notes)
                    kinds.append("block" if r else "cap" if notes and "block cap hit" in notes[0]
                                 else "open" if notes and "block count unknown" in notes[0] else "pass")
                self.assertEqual(kinds, ["block"] * BLOCK_CAP + ["cap"] * (5 - BLOCK_CAP), repr(v))

        # -- a boundary that moved BACKWARDS must never re-enable a transcript-derived new turn on a
        # later Stop, and an unreadable scan is never a new turn --
        def test_truncate_restore_never_restarts_the_count(self):
            # the defect: an earlier reset exclusion bound only the resetting Stop, which saved its
            # re-scanned boundary of 0; the NEXT Stop verified that trivial boundary and read the RESTORED
            # old user message as a new turn, so a truncation of the transcript alternating with a restore
            # of its old content (state preserved, field absent) blocked at every Stop with the counter
            # going 1, 2, 1, 2 and the cap never bound. The reset is now recorded in the state: no later
            # transcript-derived user message is a new turn, the count goes on, and the cap binds
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-ca")
            self.write([self.user("go")])
            with open(self.tr, "rb") as f:
                record = f.read()
            kinds = []
            for k in range(6):
                with open(self.tr, "wb") as f:  # restore, truncate, restore, ... the SAME transcript path
                    f.write(b"" if k % 2 else record)
                kinds.append(self.run_ev(sdir, bad)[0])
            self.assertEqual(kinds, ["block"] * BLOCK_CAP + ["cap"] * (6 - BLOCK_CAP))
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual(extra["blocks"], BLOCK_CAP)
            self.assertTrue(extra["reset"])  # the reset history is what survives the restore

        def test_unreadable_scan_user_message_is_not_a_new_turn(self):
            # the defect: a scan that met a genuine user message and then failed to read (size None; here
            # _tail_sha raising EIO at the end-boundary hash) still counted as a new turn, and its block
            # SAVED the unmoved loaded boundary, so the same old user message re-armed the reset and the
            # hook blocked at every Stop. An unreadable scan cannot move its boundary and is never a new
            # turn: the count goes on and the cap binds
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-cb")
            self.write([self.user("go"), self.asst(bad)])
            real = _tail_sha

            def eio(fd, offset):
                raise OSError(5, "Input/output error")
            kinds = []
            globals()["_tail_sha"] = eio
            try:
                for _ in range(5):
                    kinds.append(self.run_ev(sdir, bad)[0])
            finally:
                globals()["_tail_sha"] = real
            self.assertEqual(kinds, ["block"] * BLOCK_CAP + ["cap"] * (5 - BLOCK_CAP))
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual(extra["blocks"], BLOCK_CAP)  # each block was recorded on the unmoved boundary

        # -- unreadable reset history is UNKNOWN, never read as cleared, and an explicit-false clean
        # Stop always clears a recorded reset; the carry-forward and the commit's reset-field claims
        # get their own vectors --
        def test_unreadable_state_repair_records_unknown_history(self):
            # the defect (12 blocks in 19 Stops): an unreadable state read the reset history
            # as False, and the save-time repair wrote the counter at the cap with the flag CLEAR, so the
            # restored OLD user record (104 bytes serialized here, not 63 as earlier wording said) was
            # read as a new turn one Stop later and the count restarted without new user input. The history
            # is UNKNOWN there: the repair records it (as the UNKNOWN marker; an earlier version wrote
            # the reset flag itself; the marker fails closed exactly like the flag, at any
            # boundary) and the sequence stays bounded at the cap
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-da")
            self.write([self.user("go")])
            with open(self.tr, "rb") as f:
                record = f.read()
            kinds = [self.run_ev(sdir, bad)[0]]  # the one user record: a new turn, block 1
            with open(self.tr, "wb") as f:
                f.write(b"")  # truncate: a reset scan, block 2, the reset recorded
            kinds.append(self.run_ev(sdir, bad)[0])
            with open(self.key(sdir=sdir), "w") as f:
                f.write("{not json")  # the next Stop's initial AND save-time state reads both fail
            kinds.append(self.run_ev(sdir, bad)[0])  # fails open; the repair must record the unknown history
            with open(self.tr, "wb") as f:
                f.write(record)  # restore the OLD bytes: never a new turn while the reset stands
            for _ in range(3):
                kinds.append(self.run_ev(sdir, bad)[0])
            self.assertEqual(kinds, ["block", "block", "open", "cap", "cap", "cap"])
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual(extra["blocks"], BLOCK_CAP)
            # the repair records the unknown marker, never the reset flag and never cleared history
            self.assertEqual((extra["reset"], extra["unknown"]), (False, True))

        def test_explicit_false_clean_stop_clears_a_recorded_reset(self):
            # the defect: had_state ignored the reset field, so a READABLE
            # clean explicit-false Stop at offset 0, counter 0 and the flag set wrote nothing: the one
            # signal that clears the flag left it standing, and every later genuine user turn stayed
            # suppressed (the recovery case of zero offset, zero counter). A recorded reset now triggers
            # the save, so the explicit false always writes the cleared flag
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-db")
            self.write([self.user("go"), self.asst(bad)])
            self.assertEqual(self.run_ev(sdir, bad)[0], "block")
            clean = {"transcript_path": self.tr, "stop_hook_active": False,
                     "last_assistant_message": "Done."}
            self.assertIsNone(evaluate(dict(clean), self.now, self.start, sdir))  # counter back to 0
            with open(self.tr, "wb") as f:
                f.write(b"")  # truncate, then a clean Stop: offset 0, counter 0, the flag set
            self.assertEqual(self.run_ev(sdir, "Done.")[0], "pass")
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"]), (0, True))
            self.assertIsNone(evaluate(dict(clean), self.now, self.start, sdir))  # explicit false, clean
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"]), (0, False))  # the flag no longer sticks
            # the cleared flag re-enables the transcript-derived signal: each genuinely new user turn
            # starts a fresh count of 1 instead of running to the cap
            for k in range(4):
                self.assertEqual(self.run_ev(sdir, bad, append=[self.user(f"try {k}"), self.asst(bad)])[0],
                                 "block", k)
                extra = {}
                self.assertTrue(load_state(sdir, self.tr, extra)[3], k)
                self.assertEqual(extra["blocks"], 1, k)  # EACH turn blocks with a fresh count of 1

        def test_reset_survives_a_stop_that_records_no_reset(self):
            # TWO pieces of code carry the recorded flag forward (reset_seen in new_reset,
            # and the save re-read), each alone sufficient under the lock, so a mutant removing BOTH
            # passed every test that then existed while restore, truncate, truncate, restore blocked without limit
            # (the counter going 1, 2, 3, 1, ...). The Stop between the truncation and the restore scans
            # an UNCHANGED empty transcript and re-records nothing: the flag must be CARRIED, not
            # re-derived, so the restore meets it and the cap binds
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-dc")
            self.write([self.user("go")])
            with open(self.tr, "rb") as f:
                record = f.read()
            kinds = []
            for data in (record, b"", b"", record, b"", b"", record):
                with open(self.tr, "wb") as f:
                    f.write(data)
                kinds.append(self.run_ev(sdir, bad)[0])
            self.assertEqual(kinds, ["block"] * BLOCK_CAP + ["cap"] * 4)
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"]), (BLOCK_CAP, True))

        def test_non_bool_stored_reset_makes_the_state_unavailable(self):
            # the commit that added the reset flag claims non-boolean `reset` values make the state
            # unavailable; no vector pinned it (the mutant dropping the type check survived). Each such state
            # is UNAVAILABLE: an unknown count that fails open and is repaired at the cap with the unknown
            # marker (an earlier version repaired it with the flag SET), never a readable state that blocks. A
            # non-boolean stored `unknown` value is held to the same type check
            bad = "[2026-09-23T20:00Z] still wrong"
            cases = [{"reset": v} for v in (None, "true", "false", 1, 0, "")]
            cases += [{"reset": False, "unknown": v} for v in (None, "true", "false", 1, 0, "")]
            for i, fields in enumerate(cases):
                sdir = os.path.join(self.tmp, f"sd-dd{i}")
                self.write([self.block_entry(), self.asst(bad)])  # no genuine user message: no new turn
                with open(self.key(sdir=sdir, make=True), "w") as f:
                    f.write(json.dumps({"v": 2, "offset": 0, "tail": None, "pending": [], "blocks": 1,
                                        **fields}))
                self.assertFalse(load_state(sdir, self.tr, {})[3], repr(fields))
                kind, notes = self.run_ev(sdir, bad)
                self.assertEqual(kind, "open", repr(fields))
                self.assertIn("block count unknown", notes[0])
                extra = {}
                self.assertTrue(load_state(sdir, self.tr, extra)[3], repr(fields))
                self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]),
                                 (BLOCK_CAP, False, True), repr(fields))

        def test_non_int_stored_version_makes_the_state_unavailable(self):
            # the state version is an exact int 2: a JSON 2.0 (a float equal to 2) once read as version 2, and
            # true, "2", 1 and 3 are refused alike, so each such state is UNAVAILABLE, never a readable one;
            # the integer 2 is the control that the same state otherwise reads
            versions = [2.0, True, "2", 1, 3, None]
            got = []
            for i, v in enumerate(versions + [2]):
                sdir = os.path.join(self.tmp, f"sd-dv{i}")
                self.write([self.user("go")])
                with open(self.key(sdir=sdir, make=True), "w") as f:
                    f.write(json.dumps({"v": v, "offset": 0, "tail": None, "pending": [], "blocks": 1}))
                got.append(load_state(sdir, self.tr, {})[3])
            self.assertEqual(got, [False] * len(versions) + [True])

        def test_pre_reset_key_state_restarts_the_count_once_per_record(self):
            # a v2 state written before the reset flag existed carries no reset key, which reads as False,
            # never True (the mutant defaulting it to True survived with no vector), so reset history lost
            # before the upgrade can let restored OLD user messages restart the count, once PER RESTORED
            # record under a staged restore (earlier wording claimed one restart in total;
            # each restarting Stop records normally, so each restart is bounded at the cap), a disclosed
            # residual (in deliberate tension with the unknown-history rule, a missing field
            # marks every pre-upgrade state, not a per-transcript fault, so it stays read as False rather
            # than putting each upgraded transcript into the suppressed mode; see the docstring)
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-de")
            self.write([self.user("go"), self.asst(bad)])
            with open(self.tr, "rb") as f:
                first = f.read()
            self.write([self.user("more"), self.asst(bad)], "a")
            with open(self.tr, "rb") as f:
                both = f.read()
            with open(self.key(sdir=sdir, make=True), "w") as f:  # the shape an earlier version's truncation saved
                f.write(json.dumps({"v": 2, "offset": 0, "tail": None, "pending": [], "blocks": 2}))
            with open(self.tr, "wb") as f:
                f.write(first)  # restore the first old record: the count restarts (restart 1)
            kinds = [self.run_ev(sdir, bad)[0]]
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual(extra["blocks"], 1)
            with open(self.tr, "wb") as f:
                f.write(both)  # restore the second old record: the count restarts AGAIN (restart 2)
            kinds.append(self.run_ev(sdir, bad)[0])
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual(extra["blocks"], 1)  # once per restored record, never once in total
            for _ in range(BLOCK_CAP):
                kinds.append(self.run_ev(sdir, bad, append=[self.block_entry(), self.asst(bad)])[0])
            self.assertEqual(kinds, ["block", "block"] + ["block"] * (BLOCK_CAP - 1) + ["cap"])

        def test_recorded_reset_caps_genuine_turns_until_explicit_false(self):
            # the disclosed trade-off of recording the reset, now stated in the residual
            # list: where the host omits the field, genuinely NEW user messages are suppressed as new-turn
            # signals while the flag stands, so once the count reaches the cap the hook stays in capped-
            # allow mode for that transcript (violations allowed with the cap warning, the fail-open
            # direction) until an explicit-false Stop, which clears the flag and blocks with a fresh
            # count of 1
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-df")
            self.write([self.user("go")])
            with open(self.tr, "rb") as f:
                record = f.read()
            kinds = [self.run_ev(sdir, bad)[0]]
            with open(self.tr, "wb") as f:
                f.write(b"")  # truncate: the reset is recorded
            kinds.append(self.run_ev(sdir, bad)[0])
            with open(self.tr, "wb") as f:
                f.write(record)  # restore: not a new turn while the reset stands
            kinds.append(self.run_ev(sdir, bad)[0])
            for k in range(3):  # three genuinely NEW violating user turns, field absent: each capped
                kinds.append(self.run_ev(sdir, bad, append=[self.user(f"redo {k}"), self.asst(bad)])[0])
            self.assertEqual(kinds, ["block"] * BLOCK_CAP + ["cap"] * 3)
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"]), (BLOCK_CAP, True))
            payload = {"transcript_path": self.tr, "stop_hook_active": False,
                       "last_assistant_message": bad}
            self.assertTrue(evaluate(payload, self.now, self.start, sdir))  # the explicit false releases
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"]), (1, False))

        # -- a clean explicit-false Stop clears the flags even with BOTH reads unavailable; unknown
        # history is its own marker; an absent state under an explicit true is unknown history too;
        # the next section makes the marker fail closed --
        def test_explicit_false_clears_with_both_reads_unavailable(self):
            # the defect: with the state read failing (EIO) AND the transcript unreadable, a
            # clean explicit-false Stop satisfied none of will_block, had_state (the failed read hid the
            # recorded reset) or cap == "open", so the one clearing signal wrote nothing, the stored reset
            # survived two transient faults, and later genuine turns ran to the cap. `new_turn` now joins
            # the final save condition: the clearing save is written from the clean in-memory state
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-ea")
            self.assertTrue(save_state(sdir, self.tr, 0, None, [], 0, reset=True))  # a recorded reset stands
            clean = {"transcript_path": self.tr, "stop_hook_active": False, "last_assistant_message": "Done."}
            real, fails = os.read, []

            def eio(fd, n):
                fails.append(fd)
                raise OSError(5, "Input/output error")
            os.read = eio  # the state read fails; self.tr does not exist, so the transcript read fails too
            try:
                r = evaluate(dict(clean), self.now, self.start, sdir)
            finally:
                os.read = real
            self.assertIsNone(r)
            self.assertTrue(fails)  # the state read was attempted and actually FAILED, never routed around
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])  # the clearing save was written
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (0, False, False))
            self.write([self.user("go"), self.asst(bad)], "a")  # both reads recover
            for k in range(4):  # every genuine user turn blocks with a fresh count of 1: nothing stuck
                self.assertEqual(self.run_ev(sdir, bad,
                                             append=[self.user(f"try {k}"), self.asst(bad)] if k else None)[0],
                                 "block", k)
                extra = {}
                self.assertTrue(load_state(sdir, self.tr, extra)[3], k)
                self.assertEqual(extra["blocks"], 1, k)

        def test_unknown_history_caps_new_turns_until_explicit_false(self):
            # decided fail-closed: an earlier version cleared the
            # unknown marker at a genuinely new user message past a held non-trivial boundary, but a
            # staged restore of old records satisfies that rule with no new user input (see the three
            # staged-restore vectors below), so the marker now fails CLOSED like the recorded reset:
            # while it stands, NO transcript-derived user message is a new turn, at any offset, and only
            # the explicit false clears it. The disclosed cost: after ONE state fault a host that omits
            # the field stays in capped-allow mode for the rest of the transcript
            # (test_recorded_reset_caps_genuine_turns_until_explicit_false pins the reset-flag side)
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-eb")
            self.write([self.user("go"), self.asst(bad)])
            kinds = [self.run_ev(sdir, bad)[0]]  # block, count 1, a boundary past offset 0
            with open(self.key(sdir=sdir), "w") as f:
                f.write("{not json")  # ONE unreadable read: the repair save replaces it, so reads recover
            kinds.append(self.run_ev(sdir, bad, append=[self.block_entry(), self.asst(bad)])[0])
            self.assertEqual(kinds, ["block", "open"])
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            # the repair records the unknown marker, never the reset flag, at its own non-trivial boundary
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (BLOCK_CAP, False, True))
            for k in range(3):  # genuinely NEW user turns past the held boundary: capped, never a restart
                self.assertEqual(self.run_ev(sdir, bad, append=[self.user(f"again {k}"), self.asst(bad)])[0],
                                 "cap", k)
                extra = {}
                self.assertTrue(load_state(sdir, self.tr, extra)[3], k)
                self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]),
                                 (BLOCK_CAP, False, True), k)
            payload = {"transcript_path": self.tr, "stop_hook_active": False, "last_assistant_message": bad}
            self.assertTrue(evaluate(payload, self.now, self.start, sdir))  # only the explicit false releases
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (1, False, False))

        def test_absent_state_under_explicit_true_is_unknown_history(self):
            # the defect (pre-existing since the reset flag was added): an absent state under an explicit
            # true is an UNKNOWN count, but its reset history read as CLEARED, so an external
            # deletion of the state file mid-loop erased a recorded reset and the restored old user record
            # restarted the count (block, block, block after the deletion, up to BLOCK_CAP more blocks per
            # deletion). The deletion is unknown history too (reset_unknown): the repair records the marker
            # (at any boundary), the restored record is never a new turn while it stands, and
            # only the explicit false releases
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-ec")
            self.write([self.user("go")])
            with open(self.tr, "rb") as f:
                record = f.read()
            kinds = [self.run_ev(sdir, bad)[0]]  # block 1
            with open(self.tr, "wb") as f:
                f.write(b"")  # truncate: block 2, the reset recorded
            kinds.append(self.run_ev(sdir, bad)[0])
            os.remove(self.key(sdir=sdir))  # external deletion between Stops
            notes = []
            payload = {"transcript_path": self.tr, "stop_hook_active": True, "last_assistant_message": bad}
            self.assertIsNone(evaluate(payload, self.now, self.start, sdir, notes))
            self.assertIn("block count unknown", notes[0])  # an unknown count, fail-open
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (BLOCK_CAP, False, True))
            with open(self.tr, "wb") as f:
                f.write(record)  # restore the OLD record: never a new turn while the marker stands
            for _ in range(3):
                kinds.append(self.run_ev(sdir, bad)[0])
            self.assertEqual(kinds, ["block", "block", "cap", "cap", "cap"])
            payload = {"transcript_path": self.tr, "stop_hook_active": False, "last_assistant_message": bad}
            self.assertTrue(evaluate(payload, self.now, self.start, sdir))  # the explicit false releases
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (1, False, False))

        # -- unknown history fails closed; staged restores, short writes and pending-entry recovery;
        # the once-per-explicit-false restart and the flag carry --
        def test_unknown_history_staged_restore_stays_capped(self):
            # staged restoration: truncate, make the state unreadable (the
            # repair saves the marker at its trivial offset-0 boundary), then restore the old content in
            # TWO writes: first a non-user prefix (a system record), whose capped Stop advances the
            # boundary past 0 and carries the marker, then the old user suffix, which an earlier version read as a
            # new user message past a held non-trivial boundary: the count restarted with no new user
            # input and no fabricated records. The marker now suppresses at ANY offset: every restore
            # Stop stays capped, and only the explicit false releases
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-fa")
            sysrec = {"type": "system", "timestamp": iso(self.now), "content": "session start"}
            self.write([sysrec, self.user("go")])
            with open(self.tr, "rb") as f:
                record = f.read()
            prefix = record.splitlines(keepends=True)[0]
            kinds = [self.run_ev(sdir, bad)[0]]  # block 1
            with open(self.tr, "wb") as f:
                f.write(b"")  # truncate: block 2, the reset recorded
            kinds.append(self.run_ev(sdir, bad)[0])
            with open(self.key(sdir=sdir), "w") as f:
                f.write("{not json")  # the state fault: the repair records the marker at offset 0
            kinds.append(self.run_ev(sdir, bad)[0])
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (BLOCK_CAP, False, True))
            with open(self.tr, "wb") as f:
                f.write(prefix)  # stage 1: the old system record alone; the capped Stop moves the boundary
            kinds.append(self.run_ev(sdir, bad)[0])
            extra = {}
            off, _tl, _pd, ok = load_state(sdir, self.tr, extra)
            self.assertTrue(ok)
            self.assertGreater(off, 0)  # the boundary advanced past 0 and the marker was carried
            self.assertTrue(extra["unknown"])
            with open(self.tr, "wb") as f:
                f.write(record)  # stage 2: the old user suffix past the held boundary: NOT a new turn
            for _ in range(3):
                kinds.append(self.run_ev(sdir, bad)[0])
            self.assertEqual(kinds, ["block", "block", "open", "cap", "cap", "cap", "cap"])
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (BLOCK_CAP, False, True))
            payload = {"transcript_path": self.tr, "stop_hook_active": False, "last_assistant_message": bad}
            self.assertTrue(evaluate(payload, self.now, self.start, sdir))  # the explicit false releases
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (1, False, False))

        def test_unknown_history_two_write_restore_stays_capped(self):
            # the two-write variant: the earlier unreadable-state blocker vector with the
            # restore done in TWO writes. The repair saved the marker at offset 0; an earlier version suppressed
            # only the FIRST
            # restore Stop (trivial boundary), whose capped allow advanced the boundary, so the second
            # write was read as a new user message past a held boundary and the count restarted (five
            # blocks over the sequence against two at the version before it). Every restore stays capped
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-fb")
            self.write([self.user("go")])
            with open(self.tr, "rb") as f:
                first = f.read()
            self.write([self.user("second")], "a")
            with open(self.tr, "rb") as f:
                both = f.read()
            kinds = [self.run_ev(sdir, bad)[0]]  # block 1
            with open(self.tr, "wb") as f:
                f.write(b"")  # truncate: block 2, the reset recorded
            kinds.append(self.run_ev(sdir, bad)[0])
            with open(self.key(sdir=sdir), "w") as f:
                f.write("{not json")  # the state fault: the repair records the marker at offset 0
            kinds.append(self.run_ev(sdir, bad)[0])
            with open(self.tr, "wb") as f:
                f.write(first)  # restore the first OLD user record
            kinds.append(self.run_ev(sdir, bad)[0])
            with open(self.tr, "wb") as f:
                f.write(both)  # restore the rest of the OLD content past the now-held boundary
            for _ in range(4):
                kinds.append(self.run_ev(sdir, bad)[0])
            self.assertEqual(kinds, ["block", "block", "open", "cap", "cap", "cap", "cap", "cap"])
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (BLOCK_CAP, False, True))

        def test_unknown_history_nonzero_offset_repair_stays_capped(self):
            # the nonzero-offset variant: truncation to a
            # NON-empty record prefix, then the state fault. The repair scanned the partial prefix, so
            # it saved the marker at a NON-trivial boundary sitting on truncated content; an earlier version read
            # the restored old suffix past that held boundary as a new user message and the count
            # restarted (and one corrupt read had erased the recorded reset: three extra blocks per
            # corruption cycle, the earlier unreadable-state shape again). The marker suppresses at any offset
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-fc")
            self.write([self.user("go")])
            with open(self.tr, "rb") as f:
                first = f.read()
            self.write([self.user("second")], "a")
            with open(self.tr, "rb") as f:
                both = f.read()
            kinds = [self.run_ev(sdir, bad)[0]]  # block 1, a boundary at the end of both records
            with open(self.tr, "wb") as f:
                f.write(first)  # truncate to the first record: a reset scan, block 2, the reset recorded
            kinds.append(self.run_ev(sdir, bad)[0])
            with open(self.key(sdir=sdir), "w") as f:
                f.write("{not json")  # the state fault hides the recorded reset
            kinds.append(self.run_ev(sdir, bad)[0])  # the repair saves the marker, boundary NON-trivial
            extra = {}
            off, _tl, _pd, ok = load_state(sdir, self.tr, extra)
            self.assertTrue(ok)
            self.assertGreater(off, 0)  # the repair boundary sits on truncated old content
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (BLOCK_CAP, False, True))
            with open(self.tr, "wb") as f:
                f.write(both)  # restore the OLD suffix past the held boundary: NOT a new turn
            for _ in range(4):
                kinds.append(self.run_ev(sdir, bad)[0])
            self.assertEqual(kinds, ["block", "block", "open", "cap", "cap", "cap", "cap"])
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (BLOCK_CAP, False, True))

        def test_absent_state_clean_explicit_true_persists_unknown(self):
            # in an earlier version a CLEAN explicit-true Stop that discovered an
            # absent state computed the unknown history but persisted nothing (the readable branch needed
            # had_state or an unreadable state, the other branch a readable counter), so the deletion was
            # forgotten by the next Stop and a host that omits the field restarted the count on restored
            # old content. The discovery is now saved on both transcript branches, right at that Stop
            bad = "[2026-09-23T20:00Z] still wrong"
            for i, readable in enumerate((True, False)):
                sdir = os.path.join(self.tmp, f"sd-fd{i}")
                self.write([self.user("go")])
                with open(self.tr, "rb") as f:
                    record = f.read()
                kinds = [self.run_ev(sdir, bad)[0]]  # block 1
                with open(self.tr, "wb") as f:
                    f.write(b"")  # truncate: block 2, the reset recorded
                kinds.append(self.run_ev(sdir, bad)[0])
                self.assertEqual(kinds, ["block", "block"], readable)
                os.remove(self.key(sdir=sdir))  # external deletion between Stops
                if not readable:
                    os.remove(self.tr)  # the unreadable-transcript branch
                payload = {"transcript_path": self.tr, "stop_hook_active": True,
                           "last_assistant_message": "Done."}
                self.assertIsNone(evaluate(payload, self.now, self.start, sdir))  # a CLEAN explicit true
                extra = {}
                self.assertTrue(load_state(sdir, self.tr, extra)[3], readable)
                # the marker is stored right after the clean explicit-true Stop, on either branch
                self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]),
                                 (BLOCK_CAP, False, True), readable)
                with open(self.tr, "wb") as f:
                    f.write(record)  # restore the OLD record: never a new turn while the marker stands
                self.assertEqual(self.run_ev(sdir, bad)[0], "cap", readable)

        def test_save_state_short_write_fails_and_keeps_the_state(self):
            # a long-standing defect: save_state ignored the os.write return value,
            # so a SHORT write renamed a truncated JSON prefix into place: the next load was unavailable
            # and neither the cleared state nor the previous stored flag survived, against the clear-
            # durability disclosure. The write now loops until every byte is written, zero progress is a
            # failure, and any failure BEFORE the atomic rename, the commit point, keeps the previous
            # state file untouched and returns False
            sdir = os.path.join(self.tmp, "sd-fe")
            self.write([self.user("go")])
            self.assertTrue(save_state(sdir, self.tr, 0, None, [], 2, reset=True))
            with open(self.key(sdir=sdir), "rb") as f:
                before = f.read()
            real, calls = os.write, []

            def partial(fd, data):  # writes half, then refuses progress
                calls.append(1)
                half = bytes(data)[:len(bytes(data)) // 2]
                return real(fd, half) if len(calls) == 1 else 0

            def zero(fd, data):  # no progress at all
                calls.append(1)
                return 0

            def partial_then_error(fd, data):  # writes half, then fails
                calls.append(1)
                if len(calls) == 1:
                    return real(fd, bytes(data)[:len(bytes(data)) // 2])
                raise OSError(5, "Input/output error")

            for wrapper in (partial, zero, partial_then_error):
                calls.clear()
                os.write = wrapper
                try:
                    r = save_state(sdir, self.tr, 0, None, [], 0, reset=False, unknown=False)
                finally:
                    os.write = real
                self.assertFalse(r, wrapper.__name__)  # a short write is never reported as persistence
                with open(self.key(sdir=sdir), "rb") as f:
                    self.assertEqual(f.read(), before, wrapper.__name__)  # the previous state untouched
                extra = {}
                self.assertTrue(load_state(sdir, self.tr, extra)[3], wrapper.__name__)
                self.assertEqual((extra["blocks"], extra["reset"]), (2, True), wrapper.__name__)
                sub = os.path.dirname(self.key(sdir=sdir))
                left = [n for n in os.listdir(sub) if n.endswith(".tmp")]
                self.assertEqual(left, [], wrapper.__name__)  # cleaned up here; cleanup itself is best
                # effort, see test_save_state_failed_unlink_is_best_effort_cleanup

            def dribble(fd, data):  # the loop finishes a write the kernel splits into single bytes
                return real(fd, bytes(data)[:1])
            os.write = dribble
            try:
                r = save_state(sdir, self.tr, 7, "a" * 64, [], 1, reset=False, unknown=True)
            finally:
                os.write = real
            self.assertTrue(r)  # every byte was written, one at a time
            extra = {}
            self.assertEqual(load_state(sdir, self.tr, extra), (7, "a" * 64, [], True))
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (1, False, True))

        def test_explicit_false_unreadable_state_keeps_the_boundary(self):
            # in an earlier version an explicit-false Stop whose state read failed loaded
            # 0, None and [], and the then-new new_turn save wrote THAT over the stored boundary and
            # pending list, so the next Stop re-scanned from 0 and re-blocked on an already-reported old
            # message. The Stop now re-reads the state under the lock: a boundary that reads back is kept
            # (no spurious block), and a state still unreadable at the re-read is cleared to boundary 0,
            # whose ONE-time recheck is the disclosed residual. The preserved
            # pending list is seeded NON-empty (a block whose last_assistant_message is not yet in the
            # transcript), asserted to survive the re-read, and consumed at its late arrival, so a mutant
            # that keeps the boundary but drops the pending list fails here
            bad = "[2026-09-23T20:00Z] still wrong"
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load = load_state
            for i, transient in enumerate((True, False)):
                sdir = os.path.join(self.tmp, f"sd-ff{i}")
                self.write([self.user("go"), self.asst(bad)])
                self.assertEqual(self.run_ev(sdir, missing)[0], "block")  # block 1, a boundary past 0
                extra = {}
                off0, tl0, pend0, ok0 = load_state(sdir, self.tr, extra)
                self.assertTrue(ok0, transient)
                self.assertGreater(off0, 0, transient)
                self.assertEqual(pend0, [_sha(missing)], transient)  # a NON-empty pending list at stake
                self.write([self.asst("Done.")], "a")  # the corrected final message
                with open(self.tr, "rb") as f:
                    content = f.read()
                os.remove(self.tr)  # the transcript is unreadable for the explicit-false Stop
                fails = []
                real_tm = turn_messages

                def unavailable_load(*a, **k):
                    fails.append(1)
                    return 0, None, [], False  # UNAVAILABLE, as for an unreadable file

                def recovering_tm(*a, **k):  # the transient fault clears before the save-time re-read
                    globals()["load_state"] = real_load
                    return real_tm(*a, **k)
                clean = {"transcript_path": self.tr, "stop_hook_active": False,
                         "last_assistant_message": "Done."}
                globals()["load_state"] = unavailable_load
                if transient:
                    globals()["turn_messages"] = recovering_tm
                try:
                    r = evaluate(dict(clean), self.now, self.start, sdir)
                finally:
                    globals()["load_state"] = real_load
                    globals()["turn_messages"] = real_tm
                self.assertIsNone(r, transient)
                self.assertTrue(fails, transient)  # the state load was attempted and actually failed
                extra = {}
                off, tl, pend, ok = load_state(sdir, self.tr, extra)
                self.assertTrue(ok, transient)
                self.assertEqual(extra["blocks"], 0, transient)  # the explicit false reset the count
                if transient:  # ...and the re-read kept the stored boundary AND pending list
                    self.assertEqual((off, tl, pend), (off0, tl0, pend0))
                else:  # both reads failed: the disclosed reset to 0 clears the pending list too
                    self.assertEqual((off, tl, pend), (0, None, []))
                with open(self.tr, "wb") as f:
                    f.write(content)  # the transcript recovers
                if transient:
                    self.write([self.asst(missing)], "a")  # the reported message ARRIVES late
                    self.assertEqual(self.run_ev(sdir, "Done.")[0], "pass")  # consumed, never re-blocked
                    extra = {}
                    _o, _t, pend, ok = load_state(sdir, self.tr, extra)
                    self.assertTrue(ok)
                    self.assertEqual(pend, [])  # the late arrival consumed the pending hash
                else:
                    self.assertEqual(self.run_ev(sdir, "Done.")[0], "block")  # the ONE-time recheck
                    extra = {}
                    self.assertTrue(load_state(sdir, self.tr, extra)[3])
                    self.assertEqual(extra["blocks"], 1)
                    self.assertEqual(self.run_ev(sdir, "Done.")[0], "pass")  # bounded: the boundary moved

        def test_save_reread_carries_each_flag_on_its_own(self):
            # the save-time re-read carries rs = new_reset or the stored flag
            # and un = new_unknown or the stored marker, defence in depth under the advisory lock; no
            # vector discriminated either carry on its own (each alone failed no test). Between this
            # Stop's load and its save another writer records the flag: the re-read must carry it, for
            # each flag on its own
            real_tm = turn_messages
            for field in ("reset", "unknown"):
                sdir = os.path.join(self.tmp, f"sd-fg{field}")
                self.write([self.block_entry(), self.asst("Done.")])  # no user message: not a new turn
                self.seed(1, sdir=sdir)

                def writer(*a, **k):  # between the load and the save, another writer records the flag
                    self.assertTrue(save_state(sdir, self.tr, 0, None, [], 1, **{field: True}))
                    return real_tm(*a, **k)
                globals()["turn_messages"] = writer
                try:
                    kind, _ = self.run_ev(sdir, "Done.")
                finally:
                    globals()["turn_messages"] = real_tm
                self.assertEqual(kind, "pass", field)
                extra = {}
                self.assertTrue(load_state(sdir, self.tr, extra)[3], field)
                self.assertTrue(extra[field], field)  # the re-read carried the concurrent record

        def test_explicit_false_staged_restore_restarts_per_record(self):
            # an earlier once-per-explicit-false wording was wrong. An explicit
            # false that read a TRUNCATED transcript clears the recorded reset (the field is the
            # platform's own new-turn statement), so a STAGED restore of the old content afterwards
            # restarts the count once PER restored old user record, each restart recorded normally and
            # bounded at the cap; the corrected docstring discloses exactly that
            bad = "[2026-09-23T20:00Z] still wrong"
            sdir = os.path.join(self.tmp, "sd-fh")
            self.write([self.user("go")])
            with open(self.tr, "rb") as f:
                first = f.read()
            self.write([self.user("second")], "a")
            with open(self.tr, "rb") as f:
                both = f.read()
            self.assertEqual(self.run_ev(sdir, bad)[0], "block")  # block 1
            with open(self.tr, "wb") as f:
                f.write(b"")  # truncate: the reset is recorded on the next Stop
            self.assertEqual(self.run_ev(sdir, bad)[0], "block")  # block 2
            clean = {"transcript_path": self.tr, "stop_hook_active": False,
                     "last_assistant_message": "Done."}
            self.assertIsNone(evaluate(dict(clean), self.now, self.start, sdir))  # clears, count 0
            for data in (first, both):  # each restored OLD user record restarts the count once
                with open(self.tr, "wb") as f:
                    f.write(data)
                self.assertEqual(self.run_ev(sdir, bad)[0], "block")
                extra = {}
                self.assertTrue(load_state(sdir, self.tr, extra)[3])
                self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (1, False, False))

        def test_unreadable_state_clean_stop_persists_unknown(self):
            # earlier, a CLEAN Stop whose STATE read failed, with the transcript
            # unreadable and the field omitted (or explicitly true), satisfied neither predicate of the
            # unreadable-transcript save (blocks None, cap None, no absent state), so the one Stop that
            # observed the fault persisted nothing: the next genuine user turn read a clear history and
            # restarted the count, against the disclosed one-fault capped-allow residual. Unreadable-
            # state discovery (reset_unknown) now joins both predicates: the marker and the capped
            # counter are stored right at the faulting Stop, and the re-read under the lock keeps the
            # recoverable boundary and the pending list, seeded NON-empty here
            # so a conditional mutant that keeps the boundary but drops the pending list on
            # the legs that are not a new turn goes red on both field variants
            bad = "[2026-09-23T20:00Z] still wrong"
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load = load_state
            for i, field in enumerate(({}, {"stop_hook_active": True})):
                sdir = os.path.join(self.tmp, f"sd-fi{i}")
                self.write([self.user("go"), self.asst(bad)])
                # block 1 reports a message NOT yet in the transcript: a boundary past 0 AND a
                # non-empty pending list are both at stake
                self.assertEqual(self.run_ev(sdir, missing)[0], "block", i)
                off0, tl0, pend0, ok0 = load_state(sdir, self.tr, {})
                self.assertTrue(ok0, i)
                self.assertGreater(off0, 0, i)
                self.assertEqual(pend0, [_sha(missing)], i)  # the non-empty pending list at stake
                with open(self.tr, "rb") as f:
                    content = f.read()
                os.remove(self.tr)  # the transcript is unreadable for the faulting Stop
                fails = []

                def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                    fails.append(1)
                    globals()["load_state"] = real_load
                    return 0, None, [], False
                payload = {"transcript_path": self.tr, "last_assistant_message": "Done."}
                payload.update(field)
                globals()["load_state"] = transient_load
                try:
                    r = evaluate(dict(payload), self.now, self.start, sdir)
                finally:
                    globals()["load_state"] = real_load
                self.assertIsNone(r, i)  # the final message is clean: allowed
                self.assertTrue(fails, i)  # the state load was attempted and actually failed
                extra = {}
                off, tl, pend, ok = load_state(sdir, self.tr, extra)
                self.assertTrue(ok, i)  # the discovery was persisted right at the faulting Stop
                self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]),
                                 (BLOCK_CAP, False, True), i)
                self.assertEqual((off, tl, pend), (off0, tl0, pend0), i)  # the boundary stays recoverable
                with open(self.tr, "wb") as f:
                    f.write(content)  # the transcript recovers
                # a genuinely NEW violating user turn, field absent: capped, never a restart
                self.assertEqual(self.run_ev(sdir, bad, append=[self.user("again"), self.asst(bad)])[0],
                                 "cap", i)
                extra = {}
                self.assertTrue(load_state(sdir, self.tr, extra)[3], i)
                self.assertEqual((extra["blocks"], extra["unknown"]), (BLOCK_CAP, True), i)
                payload = {"transcript_path": self.tr, "stop_hook_active": False,
                           "last_assistant_message": bad}
                self.assertTrue(evaluate(payload, self.now, self.start, sdir), i)  # the false releases
                extra = {}
                self.assertTrue(load_state(sdir, self.tr, extra)[3], i)
                self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (1, False, False), i)

        def test_readable_transcript_state_fault_keeps_pending(self):
            # the defect: a Stop whose STATE read failed but whose transcript was
            # READABLE loaded an empty pending list, and both readable-branch saves wrote that over
            # the stored one, so one transient fault erased the late-arrival exception and the
            # already-reported message was re-reported (field omitted or explicitly true) or
            # re-refused (explicit false) once at its late arrival. The readable branch now re-reads
            # the state under the still-held lock and keeps the stored pending hashes that read
            # back and that the transcript past the recovered boundary neither consumed nor
            # invalidated (added by a later repair), under the MAX_PENDING eviction, for the field omitted,
            # explicitly true and explicitly false alike; the boundary is EXACTLY the one the
            # readable scan established, asserted with its tail hash (added by that repair)
            bad = "[2026-09-23T20:00Z] still wrong"
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load = load_state
            for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                sdir = os.path.join(self.tmp, f"sd-fm{i}")
                self.write([self.user("go"), self.asst(bad)])
                self.assertEqual(self.run_ev(sdir, missing)[0], "block", i)  # block 1, pending seeded
                st0 = load_state(sdir, self.tr, {})
                self.assertTrue(st0[3], i)
                pend0 = st0[2]
                self.assertEqual(pend0, [_sha(missing)], i)  # the non-empty pending list at stake
                self.write([self.asst("Done.")], "a")  # the corrected final message: a CLEAN Stop
                fails = []

                def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                    fails.append(1)
                    globals()["load_state"] = real_load
                    return 0, None, [], False
                payload = {"transcript_path": self.tr, "last_assistant_message": "Done."}
                payload.update(field)
                globals()["load_state"] = transient_load
                try:
                    r = evaluate(dict(payload), self.now, self.start, sdir)
                finally:
                    globals()["load_state"] = real_load
                self.assertIsNone(r, i)  # the final message is clean: allowed
                self.assertTrue(fails, i)  # the state load was attempted and actually failed
                extra = {}
                off, tl, pend, ok = load_state(sdir, self.tr, extra)
                self.assertTrue(ok, i)
                self.assertEqual(pend, pend0, i)  # the stored pending list survives the fault
                t = turn_messages(self.tr)
                self.assertGreater(t["end"], st0[0], i)  # the scan moved past the stored boundary
                # EXACTLY the readable scan complete-record offset and
                # tail hash; off > 0 alone also held for a mutant that saved the OLD boundary that
                # the re-read under the lock recovered
                self.assertEqual((off, tl), (t["end"], t["tail"]), i)
                self.write([self.asst(missing)], "a")  # the reported message ARRIVES late
                self.assertEqual(self.run_ev(sdir, "Done.")[0], "pass", i)  # consumed, never re-blocked
                self.assertEqual(load_state(sdir, self.tr, {})[2], [], i)  # consumed exactly once

        def test_readable_violating_stop_state_fault_keeps_pending(self):
            # the readable-branch recovery holds on the VIOLATING
            # faulting Stop too, for the field omitted, explicitly true and explicitly false alike,
            # and the saved boundary is EXACTLY the readable scan complete-record offset and tail
            # hash: red when the recovery is restricted to non-violating Stops, and red when the
            # save keeps the OLD boundary from the re-read. Only the explicit-false leg BLOCKS and
            # so records its new late hash; the fail-open allows keep the stored entry and store
            # none of their own (only an actual block owes a late arrival)
            bad = "[2026-09-23T20:00Z] still wrong"
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            late2 = "[2026-09-23T22:00Z] also wrong and also not yet in the transcript"
            real_load = load_state
            for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                sdir = os.path.join(self.tmp, f"sd-fp{i}")
                self.write([self.user("go"), self.asst(bad)])
                self.assertEqual(self.run_ev(sdir, missing)[0], "block", i)  # block 1, pending seeded
                st0 = load_state(sdir, self.tr, {})
                self.assertTrue(st0[3], i)
                self.assertEqual(st0[2], [_sha(missing)], i)
                self.write([self.asst("working")], "a")  # the readable scan moves past the stored boundary
                fails = []

                def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                    fails.append(1)
                    globals()["load_state"] = real_load
                    return 0, None, [], False
                payload = {"transcript_path": self.tr, "last_assistant_message": late2}
                payload.update(field)
                notes = []
                globals()["load_state"] = transient_load
                try:
                    r = evaluate(dict(payload), self.now, self.start, sdir, notes)
                finally:
                    globals()["load_state"] = real_load
                self.assertTrue(fails, i)  # the state load was attempted and actually failed
                extra = {}
                off, tl, pend, ok = load_state(sdir, self.tr, extra)
                self.assertTrue(ok, i)
                t = turn_messages(self.tr)
                self.assertGreater(t["end"], st0[0], i)  # the boundaries differ, so EXACT discriminates
                self.assertEqual((off, tl), (t["end"], t["tail"]), i)  # the readable scan boundary
                if field.get("stop_hook_active") is False:
                    self.assertTrue(r, i)  # the explicit false restarts the count: refused
                    self.assertEqual((extra["blocks"], extra["unknown"]), (1, False), i)
                    self.assertEqual(pend, [_sha(missing), _sha(late2)], i)  # kept, plus the refusal's
                    # own new late hash
                else:
                    self.assertIsNone(r, i)  # the unknown count fails open, loudly
                    self.assertTrue(notes and "block count unknown" in notes[0], i)
                    self.assertEqual((extra["blocks"], extra["unknown"]), (BLOCK_CAP, True), i)
                    self.assertEqual(pend, [_sha(missing)], i)  # kept; the fail-open ALLOW stores no
                    # new late hash, so no entry ever outnumbers the refusals made

        def test_recovered_pending_hash_of_arrived_message_is_consumed(self):
            # the defect: the first merge of the recovered pending
            # hashes ran AFTER the consumption scan, on the readable-branch saves, so a hash whose
            # message had already arrived was saved back, and the same violating message, repeated
            # verbatim on the next Stop, passed with nothing reported (the parent and the no-fault
            # path both refuse it). A recovered hash whose message is already present in the
            # readable transcript past the recovered boundary is consumed before the save, for the
            # field omitted, explicitly true and explicitly false alike
            bad = "[2026-09-23T20:00Z] still wrong"
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load = load_state
            for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                sdir = os.path.join(self.tmp, f"sd-fq{i}")
                self.write([self.user("go"), self.asst(bad)])
                self.assertEqual(self.run_ev(sdir, missing)[0], "block", i)  # block 1, pending seeded
                self.assertEqual(load_state(sdir, self.tr, {})[2], [_sha(missing)], i)
                self.write([self.asst(missing), self.asst("Done.")], "a")  # it ARRIVES before the fault
                fails = []

                def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                    fails.append(1)
                    globals()["load_state"] = real_load
                    return 0, None, [], False
                payload = {"transcript_path": self.tr, "last_assistant_message": "Done."}
                payload.update(field)
                globals()["load_state"] = transient_load
                try:
                    r = evaluate(dict(payload), self.now, self.start, sdir)
                finally:
                    globals()["load_state"] = real_load
                self.assertIsNone(r, i)  # the final message is clean; the arrival was already excused
                self.assertTrue(fails, i)  # the state load was attempted and actually failed
                self.assertEqual(load_state(sdir, self.tr, {})[2], [], i)  # consumed, never saved back
                # the same violating message again, verbatim: the exception is spent, so it is refused
                # (the explicit false restarted the count) or capped with the violation reported (the
                # fault left the counter at the cap), never passed in silence
                kind, _ = self.run_ev(sdir, "Done 2.", append=[self.asst(missing), self.asst("Done 2.")])
                self.assertEqual(kind, "block" if i == 2 else "cap", i)

        def test_recovered_pending_dropped_at_new_user_turn(self):
            # the defect: a reset transcript or a new genuine user
            # message invalidates the late-arrival exception, but the first merge ran after that
            # invalidation and resurrected the recovered hashes, so a message refused in an earlier
            # turn, repeated verbatim after the fault, passed with nothing reported. Recovered
            # hashes are dropped when the readable transcript past the recovered boundary shows a
            # genuine user message, for the field omitted, explicitly true and explicitly false alike
            bad = "[2026-09-23T20:00Z] still wrong"
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load = load_state
            for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                sdir = os.path.join(self.tmp, f"sd-fr{i}")
                self.write([self.user("go"), self.asst(bad)])
                self.assertEqual(self.run_ev(sdir, missing)[0], "block", i)  # block 1, pending seeded
                self.assertEqual(load_state(sdir, self.tr, {})[2], [_sha(missing)], i)
                self.write([self.user("next task"), self.asst("Done.")], "a")  # a NEW genuine user turn
                fails = []

                def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                    fails.append(1)
                    globals()["load_state"] = real_load
                    return 0, None, [], False
                payload = {"transcript_path": self.tr, "last_assistant_message": "Done."}
                payload.update(field)
                globals()["load_state"] = transient_load
                try:
                    r = evaluate(dict(payload), self.now, self.start, sdir)
                finally:
                    globals()["load_state"] = real_load
                self.assertIsNone(r, i)  # the final message is clean
                self.assertTrue(fails, i)  # the state load was attempted and actually failed
                self.assertEqual(load_state(sdir, self.tr, {})[2], [], i)  # invalidated, never saved back
                kind, _ = self.run_ev(sdir, "Done 2.", append=[self.asst(missing), self.asst("Done 2.")])
                self.assertEqual(kind, "block" if i == 2 else "cap", i)  # refused or capped, reported

        def test_pending_capacity_evicts_oldest_at_max_pending(self):
            # "keeps every stored pending hash" was always bounded by
            # the MAX_PENDING (8) eviction that every save applies; the docstring now states it. A
            # CONTRACT test at the capacity boundary: the eighth stored hash still fits (just
            # inside), and a ninth, recorded by a state-faulting Stop whose recovery read all eight
            # back, evicts exactly the oldest (just past the limit). Every seeding Stop carries the
            # explicit false, so each one BLOCKS and stores its hash (only an actual refusal stores
            # one; a stop allowed at the cap stores none, so a capped run could not seed this). At the
            # full list, a fail-open allow and then a capped allow, each supplying a lagging text of
            # its own, store no hash and so evict none: red when the gate that keeps an allow from
            # storing an entry is reverted, for either allow (the stored ninth would evict the oldest)
            self.assertEqual(MAX_PENDING, 8)
            lates = [f"[2026-09-23T21:0{k}Z] not yet in the transcript, number {k}" for k in range(9)]
            spares = [f"[2026-09-23T22:0{k}Z] allowed and not yet in the transcript, number {k}"
                      for k in range(2)]
            real_load = load_state
            sdir = os.path.join(self.tmp, "sd-fs")
            self.write([self.user("go")])
            for k in range(8):  # eight refusals whose final messages never reach the transcript
                r = evaluate({"transcript_path": self.tr, "stop_hook_active": False,
                              "last_assistant_message": lates[k]}, self.now, self.start, sdir)
                self.assertTrue(r, k)
            st = load_state(sdir, self.tr, {})
            self.assertTrue(st[3])
            self.assertEqual(st[2], [_sha(x) for x in lates[:8]])  # exactly at the limit: all kept
            fails = []

            def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                fails.append(1)
                globals()["load_state"] = real_load
                return 0, None, [], False
            globals()["load_state"] = transient_load
            try:  # a fail-open allow at the full list: the unknown count fails open, loudly
                kind, _ = self.run_ev(sdir, spares[0])
            finally:
                globals()["load_state"] = real_load
            self.assertEqual(kind, "open")
            self.assertEqual(len(fails), 1)  # the state load was attempted and actually failed
            st = load_state(sdir, self.tr, {})
            self.assertTrue(st[3])
            self.assertEqual(st[2], [_sha(x) for x in lates[:8]])  # no hash stored, none evicted
            # the fail-open allow recorded the cap, so the next Stop without the field is a capped allow
            kind, _ = self.run_ev(sdir, spares[1])
            self.assertEqual(kind, "cap")
            st = load_state(sdir, self.tr, {})
            self.assertTrue(st[3])
            self.assertEqual(st[2], [_sha(x) for x in lates[:8]])  # no hash stored, none evicted
            globals()["load_state"] = transient_load
            try:  # the ninth hash, recorded by a refusal through the recovery read under the lock
                r = evaluate({"transcript_path": self.tr, "stop_hook_active": False,
                              "last_assistant_message": lates[8]}, self.now, self.start, sdir)
            finally:
                globals()["load_state"] = real_load
            self.assertTrue(r)  # the explicit false restarts the count: the ninth is refused too
            self.assertEqual(len(fails), 2)  # this second state load was attempted and actually failed
            st = load_state(sdir, self.tr, {})
            self.assertTrue(st[3])
            self.assertEqual(st[2], [_sha(x) for x in lates[1:]])  # just past the limit: the oldest
            # hash is evicted, so that message, were it still to arrive, would be refused once more

        def test_supplied_final_matching_arrived_pending_consumed_once(self):
            # the defect: a supplied last_assistant_message matching the arrived pending
            # record was exempted as that record's late arrival, so re-submitting the refused message
            # word for word ended the corrective loop with nothing reported and nothing noted, where
            # the pre-recovery code refused it. The pending entry excuses one TRANSCRIPT record, never
            # the current final: the verbatim re-submission is re-checked, and the entry is spent (the
            # arrival IS the checked final here), never saved back for a later repeat, for the field
            # omitted, explicitly true and explicitly false alike, with and without a transient
            # state-read fault
            bad = "[2026-09-23T20:00Z] still wrong"
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load = load_state
            for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                for transient in (False, True):
                    sdir = os.path.join(self.tmp, f"sd-ga{i}{int(transient)}")
                    self.write([self.user("go"), self.asst(bad)])
                    self.assertEqual(self.run_ev(sdir, missing)[0], "block", (i, transient))
                    self.assertEqual(load_state(sdir, self.tr, {})[2], [_sha(missing)], (i, transient))
                    self.write([self.asst(missing)], "a")  # the reported message ARRIVES as the last record
                    fails = []

                    def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                        fails.append(1)
                        globals()["load_state"] = real_load
                        return 0, None, [], False
                    payload = {"transcript_path": self.tr, "last_assistant_message": missing}
                    payload.update(field)
                    if transient:
                        globals()["load_state"] = transient_load
                    notes, report = [], []
                    try:
                        r = evaluate(dict(payload), self.now, self.start, sdir, notes, report)
                    finally:
                        globals()["load_state"] = real_load
                    if transient:
                        self.assertTrue(fails, (i, transient))  # the state load actually failed
                    if transient and i < 2:
                        # the fault left the counter unknown: the refusal fails open, loudly, with the
                        # violation reported, never passed in silence
                        self.assertIsNone(r, (i, transient))
                        self.assertTrue(notes and "block count unknown" in notes[0], (i, transient))
                    else:
                        self.assertIsNotNone(r, (i, transient))  # re-checked and refused
                    self.assertTrue(any("your final message" in v for v in report), (i, transient))
                    st = load_state(sdir, self.tr, {})
                    self.assertTrue(st[3], (i, transient))
                    self.assertEqual(st[2], [], (i, transient))  # spent, never saved back
                    # the same message once more, verbatim, behind a clean final on a new turn: the
                    # spent entry never excuses it, so the earlier repeat is reported
                    notes2, report2 = [], []
                    self.write([self.asst(missing), self.asst("Done.")], "a")
                    r2 = evaluate({"transcript_path": self.tr, "stop_hook_active": False,
                                   "last_assistant_message": "Done."}, self.now, self.start, sdir,
                                  notes2, report2)
                    self.assertIsNotNone(r2, (i, transient))
                    self.assertTrue(any("earlier message" in v for v in report2), (i, transient))

        def test_same_scan_arrival_and_repeat_leave_the_final_checked(self):
            # the defect: with the late arrival AND its verbatim repeat in one scan, the
            # repeat supplied as the current final was exempted by the pending entry while the arrival,
            # re-reported in its place, was discarded by the clean-final corrective-loop rule under an
            # explicit stop_hook_active true, so the pair passed with nothing reported, where the
            # pre-recovery code refused it. The entry is spent at the FIRST matching record in
            # transcript order (the arrival, excused once, never re-reported) and the identical current
            # final stays checked, for the field omitted, explicitly true and explicitly false alike,
            # with and without a transient state-read fault
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load = load_state
            for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                for transient in (False, True):
                    sdir = os.path.join(self.tmp, f"sd-gd{i}{int(transient)}")
                    self.write([self.user("go")])
                    self.assertEqual(self.run_ev(sdir, missing)[0], "block", (i, transient))
                    self.assertEqual(load_state(sdir, self.tr, {})[2], [_sha(missing)], (i, transient))
                    # the late arrival and its verbatim repeat land in the SAME scan
                    self.write([self.asst(missing), self.asst(missing)], "a")
                    fails = []

                    def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                        fails.append(1)
                        globals()["load_state"] = real_load
                        return 0, None, [], False
                    payload = {"transcript_path": self.tr, "last_assistant_message": missing}
                    payload.update(field)
                    if transient:
                        globals()["load_state"] = transient_load
                    notes, report = [], []
                    try:
                        r = evaluate(dict(payload), self.now, self.start, sdir, notes, report)
                    finally:
                        globals()["load_state"] = real_load
                    if transient:
                        self.assertTrue(fails, (i, transient))  # the state load actually failed
                    if transient and i < 2:
                        self.assertIsNone(r, (i, transient))  # the counter is unknown: fail open, loudly
                        self.assertTrue(notes and "block count unknown" in notes[0], (i, transient))
                    else:
                        self.assertIsNotNone(r, (i, transient))  # the current final is refused
                    # the violation named is the final's; the arrival earlier in the scan is excused,
                    # not re-reported
                    self.assertTrue(any("your final message" in v for v in report), (i, transient))
                    if not transient:
                        # discriminating only on the no-fault legs: after a state-read fault older
                        # messages are never re-checked, so no "earlier message" line could appear
                        # whether or not the arrival was consumed (there, the empty saved pending
                        # list below carries the consumption check)
                        self.assertFalse(any("earlier message" in v for v in report), (i, transient))
                    st = load_state(sdir, self.tr, {})
                    self.assertTrue(st[3], (i, transient))
                    self.assertEqual(st[2], [], (i, transient))  # spent at the arrival, never saved back

        def test_transcript_final_repeat_stays_checked_without_supplied_final(self):
            # the defect: with no last_assistant_message, the pending entry was spent on the
            # LAST transcript record before earlier records were scanned, so with the late arrival and
            # its verbatim repeat in one scan the repeat, read from the transcript as the final, was
            # exempted while the arrival, re-reported in its place, was discarded by the clean-final
            # corrective-loop rule under an explicit stop_hook_active true, and after a transient
            # state-read fault (older messages are never re-checked) the pair passed silently under
            # every field setting. The entry is spent at the FIRST matching record in transcript order
            # here too: the arrival is excused once and the identical final transcript record stays
            # checked, for the field omitted, explicitly true and explicitly false alike, with and
            # without a transient state-read fault
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load = load_state
            for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                for transient in (False, True):
                    sdir = os.path.join(self.tmp, f"sd-ge{i}{int(transient)}")
                    self.write([self.user("go")])
                    self.assertEqual(self.run_ev(sdir, missing)[0], "block", (i, transient))
                    self.assertEqual(load_state(sdir, self.tr, {})[2], [_sha(missing)], (i, transient))
                    # the late arrival and its verbatim repeat land in the SAME scan; no supplied
                    # final, so the repeat is read from the transcript as the final message
                    self.write([self.asst(missing), self.asst(missing)], "a")
                    fails = []

                    def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                        fails.append(1)
                        globals()["load_state"] = real_load
                        return 0, None, [], False
                    payload = {"transcript_path": self.tr}
                    payload.update(field)
                    if transient:
                        globals()["load_state"] = transient_load
                    notes, report = [], []
                    try:
                        r = evaluate(dict(payload), self.now, self.start, sdir, notes, report)
                    finally:
                        globals()["load_state"] = real_load
                    if transient:
                        self.assertTrue(fails, (i, transient))  # the state load actually failed
                    if transient and i < 2:
                        self.assertIsNone(r, (i, transient))  # the counter is unknown: fail open, loudly
                        self.assertTrue(notes and "block count unknown" in notes[0], (i, transient))
                    else:
                        self.assertIsNotNone(r, (i, transient))  # the final transcript record is refused
                    # the violation named is the final's; the arrival earlier in the scan is excused,
                    # not re-reported
                    self.assertTrue(any("your final message" in v for v in report), (i, transient))
                    if not transient:
                        # discriminating only on the no-fault legs: after a state-read fault older
                        # messages are never re-checked, so no "earlier message" line could appear
                        # whether or not the arrival was consumed (there, the empty saved pending
                        # list below carries the consumption check)
                        self.assertFalse(any("earlier message" in v for v in report), (i, transient))
                    st = load_state(sdir, self.tr, {})
                    self.assertTrue(st[3], (i, transient))
                    self.assertEqual(st[2], [], (i, transient))  # spent at the arrival, never saved back

        def test_transcript_final_single_arrival_excused_once(self):
            # the control for the repeat test above: with no supplied final and the ONE late arrival
            # as the last transcript record, that arrival is itself the earliest matching record of the
            # scan, so the pending entry still excuses it exactly once, for the field omitted,
            # explicitly true and explicitly false alike, with and without a transient state-read
            # fault; the spent entry never excuses a later verbatim repeat
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load = load_state
            for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                for transient in (False, True):
                    sdir = os.path.join(self.tmp, f"sd-gf{i}{int(transient)}")
                    self.write([self.user("go")])
                    self.assertEqual(self.run_ev(sdir, missing)[0], "block", (i, transient))
                    self.assertEqual(load_state(sdir, self.tr, {})[2], [_sha(missing)], (i, transient))
                    self.write([self.asst(missing)], "a")  # the reported message ARRIVES as the last record
                    fails = []

                    def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                        fails.append(1)
                        globals()["load_state"] = real_load
                        return 0, None, [], False
                    payload = {"transcript_path": self.tr}
                    payload.update(field)
                    if transient:
                        globals()["load_state"] = transient_load
                    notes, report = [], []
                    try:
                        r = evaluate(dict(payload), self.now, self.start, sdir, notes, report)
                    finally:
                        globals()["load_state"] = real_load
                    if transient:
                        self.assertTrue(fails, (i, transient))  # the state load actually failed
                    self.assertIsNone(r, (i, transient))  # excused once: the arrival IS the final here
                    self.assertEqual(report, [], (i, transient))
                    self.assertEqual(notes, [], (i, transient))
                    st = load_state(sdir, self.tr, {})
                    self.assertTrue(st[3], (i, transient))
                    self.assertEqual(st[2], [], (i, transient))  # consumed exactly once
                    # the same text once more as the final transcript record on a new turn: the spent
                    # entry never excuses it
                    notes2, report2 = [], []
                    self.write([self.asst(missing)], "a")
                    r2 = evaluate({"transcript_path": self.tr, "stop_hook_active": False},
                                  self.now, self.start, sdir, notes2, report2)
                    self.assertIsNotNone(r2, (i, transient))
                    self.assertTrue(any("your final message" in v for v in report2), (i, transient))

        def test_pre_boundary_record_never_consumes_pending(self):
            # the defect: the earlier recovery reconciled against a SECOND scan from the
            # recovered boundary while the final-message machinery still read the from-0 scan, so an
            # identical historical record BEFORE the recovered boundary consumed the pending hash and
            # the saved list went empty; the eventual actual arrival was then reported again. A hash is
            # consumed only by a record past the stored boundary within the one adopted snapshot, for
            # the field omitted, explicitly true and explicitly false alike
            bad = "[2026-09-23T20:00Z] still wrong"
            real_load = load_state
            for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                sdir = os.path.join(self.tmp, f"sd-gb{i}")
                self.write([self.user("go"), self.asst(bad)])
                self.assertEqual(self.run_ev(sdir, bad)[0], "block", i)  # reported; boundary advances
                self.assertEqual(load_state(sdir, self.tr, {})[2], [], i)  # in the transcript: no pending
                # the same text again as the supplied final, NOT appended: seeds its pending hash
                self.assertEqual(self.run_ev(sdir, bad)[0], "block", i)
                st1 = load_state(sdir, self.tr, {})
                self.assertTrue(st1[3], i)
                self.assertEqual(st1[2], [_sha(bad)], i)  # the pending hash at stake
                fails = []

                def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                    fails.append(1)
                    globals()["load_state"] = real_load
                    return 0, None, [], False
                payload = {"transcript_path": self.tr}
                payload.update(field)
                globals()["load_state"] = transient_load
                try:
                    r = evaluate(dict(payload), self.now, self.start, sdir)
                finally:
                    globals()["load_state"] = real_load
                self.assertIsNone(r, i)  # no record past the boundary: nothing to check
                self.assertTrue(fails, i)  # the state load was attempted and actually failed
                off, tl, pend, ok = load_state(sdir, self.tr, {})
                self.assertTrue(ok, i)
                # the identical record BEFORE the recovered boundary consumed nothing: the pair survives
                self.assertEqual((off, tl, pend), (st1[0], st1[1], [_sha(bad)]), i)
                # the actual late arrival is excused exactly once, like the no-fault path
                kind, _ = self.run_ev(sdir, "Done.", append=[self.asst(bad), self.asst("Done.")])
                self.assertEqual(kind, "pass", i)
                self.assertEqual(load_state(sdir, self.tr, {})[2], [], i)  # consumed exactly once

        def test_arrival_between_scans_consumed_and_covered_together(self):
            # the defect: the earlier recovery consumed hashes against its OWN second scan
            # while the first scan boundary was saved, so an arrival appended between the two scans was
            # consumed yet left PAST the saved boundary and re-reported at the next Stop. The pair now
            # comes from ONE snapshot: an arrival is either consumed AND covered by the saved boundary,
            # or neither, for the field omitted, explicitly true and explicitly false alike
            bad = "[2026-09-23T20:00Z] still wrong"
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load, real_tm = load_state, turn_messages
            for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                sdir = os.path.join(self.tmp, f"sd-gc{i}")
                self.write([self.user("go"), self.asst(bad)])
                self.assertEqual(self.run_ev(sdir, missing)[0], "block", i)  # block 1, pending seeded
                self.write([self.asst("Done.")], "a")  # a clean final past the stored boundary
                fails, scans = [], []

                def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                    fails.append(1)
                    globals()["load_state"] = real_load
                    return 0, None, [], False

                def appending_tm(*a, **k):  # the pending message lands between the scans
                    scans.append(1)
                    out = real_tm(*a, **k)
                    if len(scans) == 1:
                        self.write([self.asst(missing)], "a")
                    return out
                payload = {"transcript_path": self.tr, "last_assistant_message": "Done."}
                payload.update(field)
                globals()["load_state"] = transient_load
                globals()["turn_messages"] = appending_tm
                try:
                    r = evaluate(dict(payload), self.now, self.start, sdir)
                finally:
                    globals()["load_state"] = real_load
                    globals()["turn_messages"] = real_tm
                self.assertIsNone(r, i)  # the final message is clean
                self.assertTrue(fails, i)  # the state load was attempted and actually failed
                self.assertGreaterEqual(len(scans), 2, i)  # the append really sat between the scans
                off, tl, pend, ok = load_state(sdir, self.tr, {})
                self.assertTrue(ok, i)
                t = turn_messages(self.tr)
                # consumed AND covered together: the saved boundary includes the arrival whose hash the
                # reconciliation consumed
                self.assertEqual((off, tl, pend), (t["end"], t["tail"], []), i)
                kind, _ = self.run_ev(sdir, "Done 2.", append=[self.asst("Done 2.")])
                self.assertEqual(kind, "pass", i)  # never reported again

        def test_unreadable_rescan_keeps_the_stored_pair(self):
            # the defect: a recovery rescan that is UNREADABLE (the transcript vanished
            # between the two reads) contributed nothing, and the readable first scan still saved the
            # empty loaded list with its own boundary, silently destroying a recoverable pair. A
            # reconciliation that cannot be performed now keeps the stored (boundary, pending) pair
            # exactly as it was, never an empty list, for the field omitted, explicitly true and
            # explicitly false alike
            bad = "[2026-09-23T20:00Z] still wrong"
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load, real_tm = load_state, turn_messages
            for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                sdir = os.path.join(self.tmp, f"sd-gd{i}")
                self.write([self.user("go"), self.asst(bad)])
                self.assertEqual(self.run_ev(sdir, missing)[0], "block", i)  # block 1, pending seeded
                st0 = load_state(sdir, self.tr, {})
                self.assertTrue(st0[3], i)
                self.assertEqual(st0[2], [_sha(missing)], i)
                self.write([self.asst("Done.")], "a")
                fails, scans, hidden = [], [], self.tr + ".hidden"

                def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                    fails.append(1)
                    globals()["load_state"] = real_load
                    return 0, None, [], False

                def hiding_tm(*a, **k):  # the transcript is renamed around the SECOND read only
                    scans.append(1)
                    if len(scans) != 2:
                        return real_tm(*a, **k)
                    os.rename(self.tr, hidden)
                    try:
                        return real_tm(*a, **k)
                    finally:
                        os.rename(hidden, self.tr)
                payload = {"transcript_path": self.tr, "last_assistant_message": "Done."}
                payload.update(field)
                globals()["load_state"] = transient_load
                globals()["turn_messages"] = hiding_tm
                try:
                    r = evaluate(dict(payload), self.now, self.start, sdir)
                finally:
                    globals()["load_state"] = real_load
                    globals()["turn_messages"] = real_tm
                self.assertIsNone(r, i)  # the final message is clean
                self.assertTrue(fails, i)  # the state load was attempted and actually failed
                self.assertGreaterEqual(len(scans), 2, i)  # the rescan ran, and ran unreadable
                off, tl, pend, ok = load_state(sdir, self.tr, {})
                self.assertTrue(ok, i)
                self.assertEqual((off, tl, pend), (st0[0], st0[1], st0[2]), i)  # kept EXACTLY as stored
                self.write([self.asst(missing)], "a")  # the reported message finally arrives
                self.assertEqual(self.run_ev(sdir, "Done.")[0], "pass", i)  # excused once, not refused
                self.assertEqual(load_state(sdir, self.tr, {})[2], [], i)  # consumed exactly once

        def test_residual_reread_still_unreadable_loses_every_entry(self):
            # the readable-branch residual is PLURAL: a state still
            # unreadable at the re-read under the lock keeps the empty loaded list, so EVERY stored
            # pending entry can be lost, and EACH late-arriving already-reported message those entries
            # excused is reported once more; a RESIDUAL contract test (green at the pin by design, like
            # the capacity test), pinning the disclosed loss at two entries, not the singular wording
            miss1 = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            miss2 = "[2026-09-23T22:00Z] also reported and also not yet in the transcript"
            real_load = load_state
            sdir = os.path.join(self.tmp, "sd-ge")
            self.write([self.user("go")])
            self.assertEqual(self.run_ev(sdir, miss1)[0], "block")  # block 1, first pending hash
            self.assertEqual(self.run_ev(sdir, miss2)[0], "block")  # block 2, second pending hash
            self.assertEqual(load_state(sdir, self.tr, {})[2], [_sha(miss1), _sha(miss2)])
            self.write([self.asst("Done.")], "a")
            fails = []

            def failing_load(*a, **k):  # EVERY state read of this Stop fails; restored only afterwards
                fails.append(1)
                return 0, None, [], False
            globals()["load_state"] = failing_load
            try:
                r = evaluate({"transcript_path": self.tr, "last_assistant_message": "Done."},
                             self.now, self.start, sdir)
            finally:
                globals()["load_state"] = real_load
            self.assertIsNone(r)  # the final message is clean
            self.assertGreaterEqual(len(fails), 2)  # the load AND the re-read under the lock failed
            self.assertEqual(load_state(sdir, self.tr, {})[2], [])  # every stored entry is lost
            # BOTH excused messages arrive late: each one is reported once more, the disclosed cost
            self.write([self.asst(miss1), self.asst(miss2), self.asst("Done 2.")], "a")
            notes, report = [], []
            r = evaluate({"transcript_path": self.tr, "last_assistant_message": "Done 2."},
                         self.now, self.start, sdir, notes, report=report)
            self.assertIsNone(r)  # the faulting Stop left the counter capped: reported, allowed
            self.assertTrue(notes and "block cap hit" in notes[0])
            self.assertEqual(sum("2026-09-23T21:00Z" in v for v in report), 1)  # the first, once more
            self.assertEqual(sum("2026-09-23T22:00Z" in v for v in report), 1)  # the second, once more

        def test_pending_counting_table(self):
            # the defect: the final-message paths asked only whether ANY earlier record of the
            # scan matched, not how many pending entries the text held, so with TWO entries of one text
            # and both arrivals in one scan the checked final left a duplicate allowance behind, and
            # that entry later excused a new verbatim repeat in silence. The rule is COUNTING, not
            # position: each pending entry excuses exactly one matching record, the entries are
            # consumed by the earliest matching records of the scan in order, every matching record
            # beyond the count is checked, and no entry the scan consumed is saved back. Each row runs
            # with the field omitted, explicitly true and explicitly false, with and without a
            # transient state-read fault, the final read from the transcript. Expected per
            # (k entries, m matching records): the final is excused exactly while k >= m (the entries
            # outnumber the m - 1 earlier matches), k - m entries survive for arrivals still to come,
            # earlier records beyond the count are reported on the readable-state legs, and a
            # follow-up verbatim repeat on a new turn is excused only by a surviving entry
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            bad = "[2026-09-23T20:00Z] still wrong"
            # (k, m, final excused, earlier records reported when readable, entries left)
            table = [
                (0, 1, False, 0, 0),  # nothing pending: the final is checked
                (0, 2, False, 1, 0),  # nothing pending: the earlier record and the final are checked
                (0, 3, False, 2, 0),  # nothing pending: both earlier records and the final are checked
                (1, 1, True, 0, 0),   # the one arrival is the final: excused once, nothing left
                (1, 2, False, 0, 0),  # arrival excused, the repeat final is checked, nothing left
                (1, 3, False, 1, 0),  # arrival excused, the second repeat and the final are checked
                (2, 1, True, 0, 1),   # first arrival excused; one entry survives for the second
                (2, 2, True, 0, 0),   # BOTH arrivals excused, both entries spent, nothing saved back
                (2, 3, False, 0, 0),  # both arrivals excused, the third record is a checked repeat
            ]
            real_load = load_state
            for k, m, excused, earlier, left in table:
                for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                    for transient in (False, True):
                        tag = (k, m, i, transient)
                        sdir = os.path.join(self.tmp, f"sd-ht{k}{m}{i}{int(transient)}")
                        if k:
                            self.write([self.user("go")])
                        else:  # no pending entry: the state and boundary come from an in-transcript block
                            self.write([self.user("go"), self.asst(bad)])
                            self.assertEqual(self.run_ev(sdir, bad)[0], "block", tag)
                        for _ in range(k):  # each refusal of the lagging text stores one entry
                            self.assertEqual(self.run_ev(sdir, missing)[0], "block", tag)
                        self.assertEqual(load_state(sdir, self.tr, {})[2], [_sha(missing)] * k, tag)
                        self.write([self.asst(missing)] * m, "a")  # m matching records in ONE scan
                        fails = []

                        def transient_load(*a, **kw):  # ONE unavailable read; the re-read recovers
                            fails.append(1)
                            globals()["load_state"] = real_load
                            return 0, None, [], False
                        payload = {"transcript_path": self.tr}
                        payload.update(field)
                        if transient:
                            globals()["load_state"] = transient_load
                        notes, report = [], []
                        try:
                            r = evaluate(dict(payload), self.now, self.start, sdir, notes, report)
                        finally:
                            globals()["load_state"] = real_load
                        if transient:
                            self.assertTrue(fails, tag)  # the state load actually failed
                        if excused:
                            self.assertIsNone(r, tag)  # within the count: the final is excused
                            self.assertEqual(report, [], tag)
                            self.assertEqual(notes, [], tag)
                        elif transient and i < 2:
                            self.assertIsNone(r, tag)  # the counter is unknown: fail open, loudly
                            self.assertTrue(notes and "block count unknown" in notes[0], tag)
                            self.assertTrue(any("your final message" in v for v in report), tag)
                        else:
                            self.assertIsNotNone(r, tag)  # beyond the count: the final is refused
                            self.assertTrue(any("your final message" in v for v in report), tag)
                        # after a state-read fault older messages are never re-checked (disclosed),
                        # so the earlier-record report discriminates only on the readable-state legs
                        self.assertEqual(sum("earlier message" in v for v in report),
                                         0 if transient else earlier, tag)
                        st = load_state(sdir, self.tr, {})
                        self.assertTrue(st[3], tag)
                        self.assertEqual(st[2], [_sha(missing)] * left, tag)  # consumed: never saved back
                        # a follow-up verbatim repeat on a new turn is excused only by a surviving
                        # entry (its own arrival, still owed), never by one the scan consumed
                        self.write([self.asst(missing)], "a")
                        notes2, report2 = [], []
                        r2 = evaluate({"transcript_path": self.tr, "stop_hook_active": False},
                                      self.now, self.start, sdir, notes2, report2)
                        if left:
                            self.assertIsNone(r2, tag)
                            self.assertEqual(report2, [], tag)
                        else:
                            self.assertIsNotNone(r2, tag)
                            self.assertTrue(any("your final message" in v for v in report2), tag)

        def test_supplied_final_duplicate_pending_spent_not_saved_back(self):
            # the defect, on the supplied-final path: with TWO entries of one text, the
            # arrived record and the re-submitted identical final in one scan spent only the arrival's
            # entry (one earlier record matched, so the final consumed nothing), the duplicate was
            # saved back, and it later excused a new verbatim repeat in silence. The re-submitted
            # final stays refused and spends the second entry, unexcused: nothing is saved back, so
            # the later repeat is reported, for the field omitted, explicitly true and explicitly
            # false alike, with and without a transient state-read fault
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load = load_state
            for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                for transient in (False, True):
                    sdir = os.path.join(self.tmp, f"sd-hs{i}{int(transient)}")
                    self.write([self.user("go")])
                    self.assertEqual(self.run_ev(sdir, missing)[0], "block", (i, transient))
                    self.assertEqual(self.run_ev(sdir, missing)[0], "block", (i, transient))
                    self.assertEqual(load_state(sdir, self.tr, {})[2], [_sha(missing)] * 2,
                                     (i, transient))
                    # BOTH arrivals land in one scan; the identical text returns as the final
                    self.write([self.asst(missing), self.asst(missing)], "a")
                    fails = []

                    def transient_load(*a, **k):  # ONE unavailable read; the re-read recovers
                        fails.append(1)
                        globals()["load_state"] = real_load
                        return 0, None, [], False
                    payload = {"transcript_path": self.tr, "last_assistant_message": missing}
                    payload.update(field)
                    if transient:
                        globals()["load_state"] = transient_load
                    notes, report = [], []
                    try:
                        r = evaluate(dict(payload), self.now, self.start, sdir, notes, report)
                    finally:
                        globals()["load_state"] = real_load
                    if transient:
                        self.assertTrue(fails, (i, transient))  # the state load actually failed
                    if transient and i < 2:
                        self.assertIsNone(r, (i, transient))  # the counter is unknown: fail open
                        self.assertTrue(notes and "block count unknown" in notes[0], (i, transient))
                    else:
                        self.assertIsNotNone(r, (i, transient))  # the re-submitted final is refused
                    self.assertTrue(any("your final message" in v for v in report), (i, transient))
                    st = load_state(sdir, self.tr, {})
                    self.assertTrue(st[3], (i, transient))
                    self.assertEqual(st[2], [], (i, transient))  # the duplicate is spent, never saved
                    # the same text once more as the final transcript record on a new turn: no entry
                    # is left to excuse it
                    self.write([self.asst(missing)], "a")
                    notes2, report2 = [], []
                    r2 = evaluate({"transcript_path": self.tr, "stop_hook_active": False},
                                  self.now, self.start, sdir, notes2, report2)
                    self.assertIsNotNone(r2, (i, transient))
                    self.assertTrue(any("your final message" in v for v in report2), (i, transient))

        def test_readable_reset_rescan_keeps_the_stored_pair(self):
            # the recovery guard requires the rescan NOT to read as reset: a READABLE rescan
            # whose stored boundary fails validation (the transcript now shorter than it, or the bytes
            # before it changed) is a failed reconciliation too, and the stored (boundary, tail,
            # pending) pair is kept exactly as stored, on a clean and on a violating Stop alike; only
            # the unreadable half of the guard was exercised before, so dropping the reset half
            # survived the suite (the adopted reset scan re-reads the old user message, drops the
            # nonempty pending list, and saves the rewritten file's own boundary over the stored pair)
            bad = "[2026-09-23T20:00Z] still wrong"
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load = load_state
            for i, field in enumerate(({}, {"stop_hook_active": True}, {"stop_hook_active": False})):
                for violating in (False, True):
                    sdir = os.path.join(self.tmp, f"sd-hr{i}{int(violating)}")
                    self.write([self.user("go"), self.asst(bad)])
                    self.assertEqual(self.run_ev(sdir, missing)[0], "block", (i, violating))
                    st0 = load_state(sdir, self.tr, {})
                    self.assertTrue(st0[3], (i, violating))
                    self.assertGreater(st0[0], 0, (i, violating))
                    self.assertEqual(st0[2], [_sha(missing)], (i, violating))
                    # the transcript is rewritten in place, READABLE but shorter than the stored
                    # boundary, so the rescan from that boundary reads as RESET
                    with open(self.tr, "w") as f:
                        f.write(json.dumps(self.user("hello again")) + "\n")
                    fails = []

                    def transient_load(*a, **k):  # ONE unavailable read; the re-read recovers
                        fails.append(1)
                        globals()["load_state"] = real_load
                        return 0, None, [], False
                    payload = {"transcript_path": self.tr,
                               "last_assistant_message": bad if violating else "Done."}
                    payload.update(field)
                    globals()["load_state"] = transient_load
                    notes, report = [], []
                    try:
                        r = evaluate(dict(payload), self.now, self.start, sdir, notes, report)
                    finally:
                        globals()["load_state"] = real_load
                    self.assertTrue(fails, (i, violating))  # the state load actually failed
                    if not violating:
                        self.assertIsNone(r, (i, violating))  # the final message is clean
                        self.assertEqual(report, [], (i, violating))
                    elif i < 2:
                        self.assertIsNone(r, (i, violating))  # the counter is unknown: fail open
                        self.assertTrue(notes and "block count unknown" in notes[0], (i, violating))
                        self.assertTrue(any("your final message" in v for v in report), (i, violating))
                    else:
                        self.assertIsNotNone(r, (i, violating))  # an explicit-false Stop still blocks
                    off, tl, pend, ok = load_state(sdir, self.tr, {})
                    self.assertTrue(ok, (i, violating))
                    # kept EXACTLY as stored: the boundary, the tail and the nonempty pending list
                    self.assertEqual((off, tl, pend), (st0[0], st0[1], st0[2]), (i, violating))

        def test_capped_and_fail_open_allows_store_no_pending_entry(self):
            # the defect: a pending entry was stored whenever the diagnosed final message was absent
            # from the transcript, on a capped or fail-open ALLOW too, so the entries could outnumber
            # the refusals delivered: three refusals and one capped allow of one lagging text stored
            # FOUR entries, and the fourth later excused, in silence, a record whose only refusal was
            # never delivered. Only an actual block stores an entry: the capped allow still warns, and
            # the unexcused fourth arrival is diagnosed again at its own Stop, still capped, never silent
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            sdir = os.path.join(self.tmp, "sd-ic")
            self.write([self.user("go")])
            kinds = [self.run_ev(sdir, missing)[0] for _ in range(BLOCK_CAP + 1)]
            self.assertEqual(kinds, ["block"] * BLOCK_CAP + ["cap"])
            # the capped allow stored NO entry beyond the three the refusals stored
            self.assertEqual(load_state(sdir, self.tr, {})[2], [_sha(missing)] * BLOCK_CAP)
            # every owed arrival and the unexcused fourth land in ONE scan: the three entries excuse
            # the three owed arrivals, and the fourth record, the final, is diagnosed and allowed at
            # the cap with the warning naming it, never passed over in silence
            self.write([self.asst(missing)] * (BLOCK_CAP + 1), "a")
            notes, report = [], []
            r = evaluate({"transcript_path": self.tr, "stop_hook_active": True},
                         self.now, self.start, sdir, notes, report)
            self.assertIsNone(r)
            self.assertTrue(notes and "block cap hit" in notes[0], notes)
            self.assertTrue(any("your final message" in v for v in report), report)
            st = load_state(sdir, self.tr, {})
            self.assertTrue(st[3])
            self.assertEqual(st[2], [])  # the spent entries were not saved back
            # the fail-open allow stores none either: one refusal stores one entry, then a transient
            # state-read fault at the next Stop (its counter unknown: fail open, loudly) supplies a
            # SECOND lagging text; only the refused text's entry is stored
            missing2 = "[2026-09-23T22:00Z] a second text not yet in the transcript"
            real_load = load_state
            sdir2 = os.path.join(self.tmp, "sd-io")
            self.write([self.user("go")])
            self.assertEqual(self.run_ev(sdir2, missing)[0], "block")
            fails = []

            def transient_load(*a, **k):  # ONE unavailable read; the re-read recovers
                fails.append(1)
                globals()["load_state"] = real_load
                return 0, None, [], False
            globals()["load_state"] = transient_load
            notes2, report2 = [], []
            try:
                r2 = evaluate({"transcript_path": self.tr, "last_assistant_message": missing2},
                              self.now, self.start, sdir2, notes2, report2)
            finally:
                globals()["load_state"] = real_load
            self.assertTrue(fails)  # the state load actually failed
            self.assertIsNone(r2)
            self.assertTrue(notes2 and "block count unknown" in notes2[0], notes2)
            self.assertTrue(any("your final message" in v for v in report2), report2)
            st2 = load_state(sdir2, self.tr, {})
            self.assertTrue(st2[3])
            self.assertEqual(st2[2], [_sha(missing)])  # the refused text's entry alone survives

        def test_unraised_block_save_stores_no_pending_entry(self):
            # the defect: a block whose save did not RAISE the stored counter (a writer ignoring the
            # lock recorded the value this block would write, between this Stop's load and its save)
            # still wrote its new late hash, then failed open as an unrecorded block, so an entry stood
            # for a refusal never delivered and later excused the arrival in silence. The entry is
            # written only with a raised counter: the allow stores none and the arrival is diagnosed at
            # the next Stop of the turn. The control (no other writer) blocks and stores the entry, so
            # the other writer alone makes the difference
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_tm = turn_messages

            def raising(*a, **k):  # between this Stop's load and its save, another writer records 2
                self.assertTrue(save_state(self.sdir, self.tr, 0, None, [], 2))
                return real_tm(*a, **k)

            for other_writer in (False, True):
                self.write([self.user("go")])
                self.seed(1)
                notes = []
                if other_writer:
                    globals()["turn_messages"] = raising
                try:
                    r = evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                                  "last_assistant_message": missing}, self.now, self.start, self.sdir, notes)
                finally:
                    globals()["turn_messages"] = real_tm
                extra = {}
                st = load_state(self.sdir, self.tr, extra)
                self.assertTrue(st[3], other_writer)
                self.assertEqual(extra["blocks"], 2, other_writer)
                if not other_writer:
                    self.assertTrue(r)  # the control: the raised save records the block and its entry
                    self.assertEqual(st[2], [_sha(missing)])
                    continue
                self.assertIsNone(r)  # the unraised save: the block fails open as an unrecorded one
                self.assertTrue(notes and "block count unknown" in notes[0], notes)
                self.assertEqual(st[2], [])  # no entry for the refusal never delivered
                # the arrival is read from the transcript and diagnosed (still under the cap: refused),
                # never passed over as the late arrival of a refusal that was not delivered
                self.write([self.asst(missing)], "a")
                notes, report = [], []
                r = evaluate({"transcript_path": self.tr, "stop_hook_active": True},
                             self.now, self.start, self.sdir, notes, report)
                self.assertTrue(r)
                self.assertTrue(any("your final message" in v for v in report), report)

        def unwritten_refusal(self, leg):
            """One Stop through main() refusing a final message not yet in the transcript, with stdout for
            `leg`: "written" (a working stream, the control), "none" (descriptor 1 closed at startup), or
            "failed" (every write raises). Returns (the refused text, the stored pending list, the stored
            counter, main()'s stdout text, the text of each write attempted on the "failed" stream)."""
            missing = "[2099-01-01T00:00Z] refused but not yet in the transcript"
            null = os.open(os.devnull, os.O_WRONLY)
            tried = []

            class Unwritable(io.StringIO):
                def write(self, s):
                    tried.append(s)
                    raise OSError("stdout write failed")

                def fileno(self):
                    return null  # the rescue in _emit_line points this descriptor at /dev/null

            try:
                self.write([self.user("go")])
                p = json.dumps({"transcript_path": self.tr, "hook_event_name": "Stop", "stop_hook_active": False,
                                "last_assistant_message": missing})
                old_err, sys.stderr = sys.stderr, io.StringIO()
                try:
                    rc, out = run_main(p, out={"written": io.StringIO, "none": lambda: None,
                                               "failed": Unwritable}[leg])
                finally:
                    sys.stderr = old_err
            finally:
                os.close(null)
            self.assertEqual(rc, 0)
            extra = {}
            st = load_state(default_state_dir(), self.tr, extra)
            self.assertTrue(st[3], leg)
            return missing, st[2], extra["blocks"], out, tried

        def test_unwritten_refusal_stores_no_pending_entry(self):
            # the defect: the block's save stored its late-arrival entry BEFORE main() wrote the block
            # decision, and _emit_line swallows a failed write, so a refusal that never reached stdout still
            # left an entry that later excused the arrival in silence. The block's save now only reserves
            # the raised counter, and the entry is committed after _emit_line reports a successful local
            # write; the written control stores it, so the failed write alone makes the difference
            for leg in ("written", "none", "failed"):
                missing, pending, blocks, out, tried = self.unwritten_refusal(leg)
                self.assertEqual(blocks, 1, leg)  # the counter is reserved whether or not the write succeeded
                if leg == "written":
                    self.assertEqual(json.loads(out)["decision"], "block")
                    self.assertEqual(pending, [_sha(missing)])
                    continue
                self.assertEqual(pending, [], leg)  # no entry for a refusal that was never written
                if leg == "failed":
                    # the block decision was attempted on the stream and that write failed, so the failed
                    # write is what left no entry (the stream's own text is always empty: it cannot show this)
                    self.assertEqual([json.loads(s)["decision"] for s in tried], ["block"])

        def test_unwritten_refusal_arrival_is_checked(self):
            # the arrival of a refused final whose refusal was never written is checked like any other record
            # (here refused again, under the cap), never passed over as the late arrival of a delivered
            # refusal; the written control's arrival is passed over once, as before
            for leg in ("written", "none", "failed"):
                missing = self.unwritten_refusal(leg)[0]
                self.write([self.asst(missing)], "a")
                p = json.dumps({"transcript_path": self.tr, "hook_event_name": "Stop", "stop_hook_active": True})
                old_err, sys.stderr = sys.stderr, io.StringIO()
                try:
                    rc, out = run_main(p)
                finally:
                    sys.stderr = old_err
                self.assertEqual(rc, 0)
                extra = {}
                self.assertTrue(load_state(default_state_dir(), self.tr, extra)[3])
                if leg == "written":
                    self.assertEqual(out, "")  # the delivered refusal's arrival: excused once
                    self.assertEqual(extra["blocks"], 1)
                    continue
                self.assertTrue(out, leg)  # never passed over in silence
                obj = json.loads(out)
                self.assertEqual(obj["decision"], "block", leg)
                self.assertIn("`2099-01-01T00:00Z`", obj["reason"], leg)
                self.assertEqual(extra["blocks"], 2, leg)

        def test_late_entry_commit_never_overwrites_a_changed_state(self):
            # the entry is committed after the write, in a second save that re-reads the state first and
            # stores nothing unless the boundary (offset and tail hash) and the counter are still the ones
            # this Stop saved, so it never writes an older boundary or a lower counter back. Between the
            # block's save and the commit a writer ignoring the lock changes ONE compared field (the counter
            # alone, the boundary alone, the tail alone at the same offset, or the offset alone, one byte past
            # or one byte short of the saved one, with the same tail) or, as before, the offset and the
            # counter together, keeping every other field, so each part of the comparison is needed on its
            # own: the intervening state stays exactly as written and no entry is added. The control (state
            # unchanged) stores the entry
            missing = "[2026-09-23T21:00Z] refused but not yet in the transcript"
            other_tail = _sha("the tail of different transcript bytes")
            for leg in ("unchanged", "offset and counter", "counter", "boundary", "tail", "offset past",
                        "offset short"):
                self.write([self.user("go")])
                self.seed(0)
                seen = []

                def emit(reason):
                    off, tail = load_state(self.sdir, self.tr)[:2]  # as this Stop's save wrote it, counter 1
                    new = {"unchanged": None, "offset and counter": (0, None, 3), "counter": (off, tail, 3),
                           "boundary": (0, None, 1), "tail": (off, other_tail, 1), "offset past": (off + 1, tail, 1),
                           "offset short": (off - 1, tail, 1)}[leg]
                    if new is not None:
                        self.assertTrue(save_state(self.sdir, self.tr, new[0], new[1], [], new[2]))
                    seen.append((off, tail, new))
                    return True
                r = evaluate({"transcript_path": self.tr, "stop_hook_active": False,
                              "last_assistant_message": missing}, self.now, self.start, self.sdir, emit=emit)
                self.assertTrue(r, leg)
                self.assertEqual(len(seen), 1, leg)
                off, tail, new = seen[0]
                self.assertGreater(off, 0, leg)  # the block saved a boundary past the user message
                self.assertNotEqual(tail, other_tail, leg)
                extra = {}
                st = load_state(self.sdir, self.tr, extra)
                self.assertTrue(st[3], leg)
                want = (off, tail, [_sha(missing)], 1) if new is None else (new[0], new[1], [], new[2])
                self.assertEqual((st[0], st[1], st[2], extra["blocks"]), want, leg)

        def test_late_entry_commit_keeps_the_reset_and_unknown_flags(self):
            # the commit rewrites the state with the entry added, so it must carry over the stored reset
            # flag and unknown marker, each cleared ONLY by an explicit false: writing either as False here
            # would erase it at a refusal inside the corrective loop, and a later user message read from the
            # transcript could then restart the count (the fail-open direction). Each flag alone, and the
            # control with neither; the stored entry shows that the commit ran
            missing = "[2026-09-23T21:00Z] refused but not yet in the transcript"
            for flags in ((False, False), (True, False), (False, True)):
                self.write([self.user("go")])
                self.assertTrue(save_state(self.sdir, self.tr, 0, None, [], 1, reset=flags[0], unknown=flags[1]))
                r = evaluate({"transcript_path": self.tr, "stop_hook_active": True,
                              "last_assistant_message": missing}, self.now, self.start, self.sdir,
                             emit=lambda reason: True)
                self.assertTrue(r, flags)
                extra = {}
                st = load_state(self.sdir, self.tr, extra)
                self.assertTrue(st[3], flags)
                self.assertEqual(st[2], [_sha(missing)], flags)
                self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (2,) + flags, flags)

        def test_late_entry_commit_keeps_an_uncompared_change(self):
            # only the boundary and the counter are compared before the commit: a writer ignoring the lock
            # that changed only the pending list, or only the reset and unknown flags, leaves them as it
            # wrote them, and the entry is added to that list
            missing = "[2026-09-23T21:00Z] refused but not yet in the transcript"
            other = _sha("an entry another writer stored")
            for leg in ("pending", "flags"):
                self.write([self.user("go")])
                self.seed(0)

                def emit(reason):
                    off, tail = load_state(self.sdir, self.tr)[:2]  # as this Stop's save wrote it, counter 1
                    self.assertTrue(save_state(self.sdir, self.tr, off, tail, [other] if leg == "pending" else [],
                                               1, reset=leg == "flags", unknown=leg == "flags"))
                    return True
                r = evaluate({"transcript_path": self.tr, "stop_hook_active": False,
                              "last_assistant_message": missing}, self.now, self.start, self.sdir, emit=emit)
                self.assertTrue(r, leg)
                extra = {}
                st = load_state(self.sdir, self.tr, extra)
                self.assertTrue(st[3], leg)
                self.assertEqual(st[2], ([other] if leg == "pending" else []) + [_sha(missing)], leg)
                self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]),
                                 (1, leg == "flags", leg == "flags"), leg)

        def test_unraised_save_warns_for_an_earlier_only_violation(self):
            # the defect: a block whose save did not RAISE the stored counter (another writer recorded the
            # value first) dropped the older messages' violations before the warning was built, so with a
            # clean final message an earlier-message-only violation was allowed with no warning at all. The
            # violations stay detected and the fail-open allow names them, while the counter stays at the
            # other writer's value and no entry is stored; the control (no other writer) blocks
            bad = "[2026-09-23T21:00Z] an earlier message ahead of the clock"
            clean = "all done"
            real_tm = turn_messages
            for other_writer in (False, True):
                sdir = os.path.join(self.tmp, f"state-earlier-{other_writer}")
                self.write([self.user("go")])
                self.assertTrue(save_state(sdir, self.tr, 0, None, [], 1))
                self.run_ev(sdir, clean)  # a clean Stop past the user message: the boundary moves past it
                off, tail = load_state(sdir, self.tr)[:2]
                self.assertGreater(off, 0)
                self.assertTrue(save_state(sdir, self.tr, off, tail, [], 1))
                self.write([self.asst(bad)], "a")

                def raising(*a, **k):  # between this Stop's load and its save, another writer records 2
                    self.assertTrue(save_state(sdir, self.tr, off, tail, [], 2))
                    return real_tm(*a, **k)
                if other_writer:
                    globals()["turn_messages"] = raising
                notes, report = [], []
                try:
                    r = evaluate({"transcript_path": self.tr, "hook_event_name": "Stop",
                                  "last_assistant_message": clean}, self.now, self.start, sdir, notes, report)
                finally:
                    globals()["turn_messages"] = real_tm
                extra = {}
                st = load_state(sdir, self.tr, extra)
                self.assertTrue(st[3], other_writer)
                self.assertEqual(extra["blocks"], 2, other_writer)
                self.assertTrue(any("earlier message 1 of 1" in v for v in report), (other_writer, report))
                if not other_writer:
                    self.assertTrue(r)  # the control: the raised save records the block
                    continue
                self.assertIsNone(r)
                self.assertEqual(len(notes), 1, notes)
                self.assertIn("block count unknown; ALLOWED, 1 UNRESOLVED", notes[0])
                self.assertIn("`2026-09-23T21:00Z`", notes[0])  # the warning names the violation
                self.assertEqual(st[2], [])  # no entry: no refusal was delivered

        def test_unpersisted_boundary_still_reports_earlier_violations(self):
            # an explicit-false Stop whose boundary save FAILS: the older messages' violations can no longer
            # block (only the final message may), but they are still reported. With a clean final message
            # the Stop is allowed with a warning that names them (before, it passed with no warning, and
            # without the allow it would block on an older message); with a violating final it is refused
            # and the report lists both. The controls save normally and block on the older message
            bad = "[2026-09-23T21:00Z] an earlier message ahead of the clock"
            wrong = "[2026-09-23T22:00Z] a final message ahead of the clock"
            real_save = save_state
            for failing in (False, True):
                for final in ("all done", wrong):
                    sdir = os.path.join(self.tmp, f"state-unpersisted-{failing}-{final == wrong}")
                    self.write([self.user("go"), self.asst(bad)])
                    self.assertTrue(save_state(sdir, self.tr, 0, None, [], 0))
                    if failing:
                        globals()["save_state"] = lambda *a, **k: False
                    notes, report = [], []
                    try:
                        r = evaluate({"transcript_path": self.tr, "hook_event_name": "Stop",
                                      "stop_hook_active": False, "last_assistant_message": final},
                                     self.now, self.start, sdir, notes, report)
                    finally:
                        globals()["save_state"] = real_save
                    case = (failing, final)
                    self.assertTrue(any("earlier message 1 of 1" in v for v in report), (case, report))
                    self.assertEqual(any("your final message" in v for v in report), final == wrong, case)
                    if not failing or final == wrong:
                        self.assertTrue(r, case)
                        self.assertEqual(notes, [], case)
                        if final == wrong:
                            # the emitted refusal names the final message's violation and counts the older one
                            self.assertIn("`2026-09-23T22:00Z`", r, case)
                            self.assertIn("; +1 more", r, case)
                        continue
                    self.assertIsNone(r)
                    self.assertEqual(len(notes), 1, notes)
                    self.assertIn("ALLOWED, 1 UNRESOLVED", notes[0])
                    self.assertIn("`2026-09-23T21:00Z`", notes[0])

        def test_open_stop_both_reads_failing_rereads_the_state(self):
            # the state re-read runs on EVERY Stop of the
            # both-unreadable branch whose state read failed, the fail-open VIOLATING Stop (cap
            # "open", not a new turn) included, but no vector exercised that leg on its own: a
            # revert of the widened re-read condition to the new-turn leg was caught only through
            # the clean faulting Stop. A transient state fault at a violating Stop keeps the stored
            # boundary and pending list and records the capped counter with the unknown marker
            bad = "[2026-09-23T20:00Z] still wrong"
            missing = "[2026-09-23T21:00Z] reported but not yet in the transcript"
            real_load = load_state
            sdir = os.path.join(self.tmp, "sd-fn")
            self.write([self.user("go"), self.asst(bad)])
            self.assertEqual(self.run_ev(sdir, missing)[0], "block")  # block 1, pending seeded
            off0, tl0, pend0, ok0 = load_state(sdir, self.tr, {})
            self.assertTrue(ok0)
            self.assertGreater(off0, 0)
            self.assertEqual(pend0, [_sha(missing)])
            os.remove(self.tr)  # the transcript is unreadable for the faulting Stop
            fails = []

            def transient_load(*a, **k):  # ONE unavailable read; the re-read under the lock recovers
                fails.append(1)
                globals()["load_state"] = real_load
                return 0, None, [], False
            globals()["load_state"] = transient_load
            try:
                kind, _ = self.run_ev(sdir, bad)  # a VIOLATING Stop: the unknown count fails open
            finally:
                globals()["load_state"] = real_load
            self.assertEqual(kind, "open")
            self.assertTrue(fails)  # the state load was attempted and actually failed
            extra = {}
            off, tl, pend, ok = load_state(sdir, self.tr, extra)
            self.assertTrue(ok)
            self.assertEqual((off, tl, pend), (off0, tl0, pend0))  # kept by the re-read
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]),
                             (BLOCK_CAP, False, True))

        def test_save_state_failed_unlink_is_best_effort_cleanup(self):
            # temporary-file CLEANUP is best effort, apart from the outcome: a
            # zero-progress write followed by a failed unlink still returns False with the previous
            # state byte-identical, and the one temp file left behind never shadows the state file
            # (only the atomic rename names it); earlier wording claimed every failure unlinked
            # it. A CONTRACT test: the behaviour it locks in already held
            # at the parent, so it is green there by design; it documents the cleanup contract and
            # guards no revert of the change made alongside it
            sdir = os.path.join(self.tmp, "sd-fj")
            self.write([self.user("go")])
            self.assertTrue(save_state(sdir, self.tr, 0, None, [], 2, reset=True))
            with open(self.key(sdir=sdir), "rb") as f:
                before = f.read()
            real_write, real_unlink = os.write, os.unlink

            def zero(fd, data):  # no progress at all: the write fails before the rename
                return 0

            def fail_unlink(*a, **k):  # ...and the cleanup unlink fails too
                raise OSError(5, "Input/output error")
            os.write, os.unlink = zero, fail_unlink
            try:
                r = save_state(sdir, self.tr, 0, None, [], 0)
            finally:
                os.write, os.unlink = real_write, real_unlink
            self.assertFalse(r)  # the failed write is never reported as persistence
            with open(self.key(sdir=sdir), "rb") as f:
                self.assertEqual(f.read(), before)  # the previous state byte-identical
            sub = os.path.dirname(self.key(sdir=sdir))
            left = [n for n in os.listdir(sub) if n.endswith(".tmp")]
            self.assertEqual(len(left), 1)  # best effort: the one temp file remains, beside the state
            extra = {}
            self.assertTrue(load_state(sdir, self.tr, extra)[3])
            self.assertEqual((extra["blocks"], extra["reset"]), (2, True))

        def test_save_state_owned_close_never_raises_after_commit(self):
            # the atomic rename is the COMMIT point. On a direct call without
            # `dfd` the state-directory descriptor is OWNED by save_state, and a close failure AFTER a
            # successful rename escaped as an OSError from a function documented never to raise, with
            # the state already replaced (no rollback is possible). The owned close is now handled
            # apart from the outcome: the committed save returns True and the failure is suppressed
            sdir = os.path.join(self.tmp, "sd-fk")
            self.write([self.user("go")])
            self.assertTrue(save_state(sdir, self.tr, 0, None, [], 1))
            real_close, real_osd, seen, fails = os.close, _open_state_dir, [], []

            def tracking_osd(*a, **k):  # record the OWNED state-directory descriptor
                fd = real_osd(*a, **k)
                seen.append(fd)
                return fd

            def failing_close(fd):  # the close of exactly that descriptor fails, after the rename
                if seen and fd == seen[-1]:
                    seen.pop()
                    real_close(fd)
                    fails.append(fd)
                    raise OSError(5, "Input/output error")
                return real_close(fd)
            globals()["_open_state_dir"] = tracking_osd
            os.close = failing_close
            try:
                r = save_state(sdir, self.tr, 9, "b" * 64, [], 2, unknown=True)
            finally:
                os.close = real_close
                globals()["_open_state_dir"] = real_osd
            self.assertTrue(r)  # the rename committed the state: the outcome stands
            self.assertTrue(fails)  # the owned close was attempted and actually failed
            extra = {}
            self.assertEqual(load_state(sdir, self.tr, extra), (9, "b" * 64, [], True))
            self.assertEqual((extra["blocks"], extra["reset"], extra["unknown"]), (2, False, True))

        # -- no wall-clock verdict (a 2.0 s ceiling failed at 2.53 s on a slower CI runner) --
        HANG_GUARD_TESTS = ()

        def test_no_wall_clock_verdict(self):
            """Residual (disclosed): the scan covers direct calls, imported aliases, and assigned aliases within a
            function, not values passed between functions, so a time figure handed to a helper that asserts on it
            is not flagged. Nor is a reading from a clock the scan does not name (os.times, date.today,
            time.localtime or gmtime, a third-party clock, a file's mtime), nor a time figure routed through an
            expression form the scan does not follow: an assignment expression (walrus), a dict literal, a
            container built by a comprehension or filled by a store into a subscript, a starred or mismatched
            unpacking, or any other routing; see _wall_clock_asserts."""
            # every assertion of this file is scanned (see _wall_clock_asserts): none bounds a time figure, a
            # ratio of two time figures excepted, outside the hang-guard tests named in HANG_GUARD_TESTS
            with open(os.path.abspath(__file__), encoding="utf-8") as f:
                src = f.read()
            self.assertEqual(_wall_clock_asserts(src, self.HANG_GUARD_TESTS), [])
            flagged = [name for name, _line in _wall_clock_asserts(src)]
            for name in self.HANG_GUARD_TESTS:  # an exemption names a real hang guard the scan would flag
                self.assertIn(name, flagged)
            # the forms a substring check missed are caught: a harness result, an elapsed name, a bare assert, a
            # for target, a time.time difference, and a comparison inside assertTrue
            bad = ("def test_a(self):\n    small, large = run_timed(code, HANG_TIMEOUT)\n"
                   "    self.assertLess(large, 2.0)\n"
                   "def test_b(self):\n    started = time.monotonic()\n    run()\n"
                   "    elapsed = time.monotonic() - started\n    self.assertLess(elapsed, 0.5)\n"
                   "def test_c(self):\n    t0 = time.perf_counter()\n    assert time.perf_counter() - t0 < 1\n"
                   "def test_d(self):\n    for name, (s, big) in run_timed(c, 9).items():\n"
                   "        self.assertTrue(big < 3, name)\n"
                   "def test_e(self):\n    t = time.time()\n    self.assertLessEqual(time.time() - t, 1)\n"
                   "def test_f(self):\n    def inner():\n        self.assertLess(growth_in_child(src, 9)[1], 1)\n")
            self.assertEqual([name for name, _line in _wall_clock_asserts(bad)],
                             ["test_a", "test_b", "test_c", "test_d", "test_e", "test_f"])
            # a ratio of two time figures, a time figure in the message only, and an exempt hang guard pass
            good = ("def test_g(self):\n    small, large = run_timed(code, HANG_TIMEOUT)\n"
                    "    self.assertLess(large / max(small, 1e-3), LINEAR_LIMIT, (small, large))\n"
                    "    self.assertTrue(large / small < 2, (small, large))\n"
                    "def test_h(self):\n    t0 = time.monotonic()\n    self.assertLess(time.monotonic() - t0, 30.0)\n")
            self.assertEqual(_wall_clock_asserts(good, ("test_h",)), [])
            self.assertEqual(_wall_clock_asserts(good), [("test_h", 7)])
            # a clock read through an alias (import-as, from-import, an assigned name) or a keyword operand is
            # caught; the same aliases used for a hang-guard timeout, a count, or a msg keyword are not
            bad, want, good = _wall_clock_alias_fixtures()
            self.assertEqual([name for name, _line in _wall_clock_asserts(bad)], want)
            self.assertEqual(_wall_clock_asserts(good), [])

        # -- sibling parity on a single-hook install --
        PARITY_TESTS = ("test_shared_lease_code_identical_to_clock_inject",
                        "test_shared_grammar_identical_to_sibling")
        PARITY_SIBLINGS = ("clock-inject.py", "future-stamp-write.py")

        def _parity_in_copy(self, siblings, value, dangling=False):
            """Copy this file (and `siblings`, found beside it) into a fresh directory, run ONLY the copy's
            sibling-parity tests in a child interpreter with AIQT_HOOKS_REQUIRE_SIBLINGS set to `value` (None:
            unset, whatever the caller has), and return ([rc, run, skipped, failures, errors], child stderr).
            With `dangling`, each sibling is a symlink to a missing target: it EXISTS but cannot be read."""
            base = "/dev/shm" if os.path.isdir("/dev/shm") else None
            d = tempfile.mkdtemp(prefix="sib.", dir=base)
            try:
                me = os.path.join(d, os.path.basename(os.path.abspath(__file__)))
                shutil.copyfile(os.path.abspath(__file__), me)
                for sib in siblings:
                    shutil.copyfile(_sibling_or_skip(sib), os.path.join(d, sib))
                if dangling:
                    for sib in self.PARITY_SIBLINGS:
                        os.symlink(os.path.join(d, "no-such-target"), os.path.join(d, sib))
                env = {k: v for k, v in os.environ.items() if k != "AIQT_HOOKS_REQUIRE_SIBLINGS"}
                if value is not None:
                    env["AIQT_HOOKS_REQUIRE_SIBLINGS"] = value
                code = ("import importlib.util as u, json, unittest\n"
                        "s = u.spec_from_file_location('m', %r)\n"
                        "m = u.module_from_spec(s)\n"
                        "s.loader.exec_module(m)\n"
                        "names = %r\n"
                        "unittest.TestLoader.loadTestsFromTestCase = lambda self, tc: unittest.TestSuite("
                        "tc(n) for n in names)\n"
                        "box, run = [], unittest.TextTestRunner.run\n"
                        "unittest.TextTestRunner.run = lambda self, t: box.append(run(self, t)) or box[-1]\n"
                        "rc = m._self_test()\n"
                        "r = box[0]\n"
                        "print(json.dumps([rc, r.testsRun, len(r.skipped), len(r.failures), len(r.errors)]))\n"
                        ) % (me, self.PARITY_TESTS)
                p = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", code], env=env, capture_output=True,
                                   text=True, timeout=120)
                self.assertTrue(p.stdout.strip(), p.stderr)
                return json.loads(p.stdout.strip().splitlines()[-1]), p.stderr
            finally:
                shutil.rmtree(d, ignore_errors=True)

        def test_sibling_parity_skips_alone_and_fails_when_required(self):
            # a single-hook install: each sibling-parity test is SKIPPED (not passed) with a message naming the
            # absent sibling, unless AIQT_HOOKS_REQUIRE_SIBLINGS=1, when the same absence FAILS it
            n = len(self.PARITY_TESTS)
            for value in (None, "0", ""):
                got, err = self._parity_in_copy((), value)
                self.assertEqual(got, [0, n, n, 0, 0], (value, err))
                for sib in self.PARITY_SIBLINGS:
                    self.assertIn(f"sibling hook {sib} is absent (a standalone install)", err)
            got, err = self._parity_in_copy((), "1")
            self.assertEqual(got, [1, n, 0, n, 0], err)
            self.assertIn("AIQT_HOOKS_REQUIRE_SIBLINGS=1 requires it", err)
            # a sibling that EXISTS but cannot be read fails (never skips), with or without the variable
            for value in (None, "1"):
                got, err = self._parity_in_copy((), value, dangling=True)
                self.assertEqual((got[0], got[1], got[2], got[3] + got[4]), (1, n, 0, n), (value, err))

        def test_sibling_parity_runs_and_passes_with_siblings_present(self):
            # with every sibling beside the copy the parity tests RUN and pass, whatever the variable says
            n = len(self.PARITY_TESTS)
            for value in (None, "1"):
                got, err = self._parity_in_copy(self.PARITY_SIBLINGS, value)
                self.assertEqual(got, [0, n, 0, 0, 0], (value, err))

    result = unittest.TextTestRunner(verbosity=2).run(unittest.TestLoader().loadTestsFromTestCase(T))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
