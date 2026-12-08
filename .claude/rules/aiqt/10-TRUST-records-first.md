---
corpus-id: recfst
origin: pack
family: aiqt
tier: 10
facet: TRUST
secondary: [INTEG]
slug: records-first
map-nist-airmf-broad: [GOVERN 1.4]
map-nist-ssdf-broad: [PW.1.2]
map-iso-42001-broad: [7.5.2, 7.5.3]
map-iso-23894-broad: [6.7]
---

# Records first

Every ruling and decision is recorded to the durable store the session it is made. The record, not the
conversation, is the source of truth: a decision that is not recorded did not happen.

A ruling that chooses an offered option is recorded with the option chosen exactly as offered, its label or
position included, and the maintainer's own words verbatim, however they were given, or a note that no words
were given when there were none; a reply in the maintainer's own words given instead of an option is recorded
verbatim, with the options that were offered. Any reading drawn from that verbatim record is kept apart and
labelled as interpretation; a brief or review that cites the ruling as evidence quotes the verbatim record and
may discuss a labelled interpretation; and a verbatim record alone does not make a ruling count, since the
decision-classification rule's test of the store it is recorded in still applies.

The assistant archives, deletes, moves out, acknowledges, marks handled or otherwise consumes a message in a
mailbox, queue or topic only after it has established, from evidence it cites in the record, such as the
store's configuration or its operator's written terms, that a durable store has every property set out below,
written that message's record to it and observed the write succeed, under consumer-follows-its-producer. In
the record the assistant names the message by the identifier the receiving system assigns to it, with every
qualifier, such as its server and account, its mailbox, queue or topic, any partition and that container's
generation, needed to name that message alone, never by a value the sender can set or by its sender, time or
other descriptive fields; it states that the message was processed and what was decided; and it writes the
acknowledgement exactly as it will issue it, its operation and its target. The assistant issues that
acknowledgement and no other, and only once it has established from the receiving system's current answer that
every qualifier its record holds is unchanged, and has read the record back from its store and found it
holding exactly what it wrote, the decision, operation and target included, judged against a copy kept apart
from that store, with any field the store adds of its own, such as a time of receipt, set aside; it makes both
checks immediately before the issue, with no other act of its own between them and the issue, and makes them
again after any wait, such as a retry's backoff; before a different or further acknowledgement for that
message, it writes a record of its own for it. The assistant issues only a form whose target names that one
message alone and that the receiving system cannot apply to any other message, even once a qualifier has
changed, judged by what that system does with the form, not by which qualifiers the form carries; it uses no
form whose scope covers any other message or is read from the current state of the mailbox, queue or topic,
and no receive that acknowledges on delivery, and any act of the assistant that consumes a message or marks it
handled, directly or through the receiving system or automation, is an acknowledgement under this paragraph.
The assistant keeps the record as an audit record, in a store where it can append the record and read it back
but cannot alter or erase it, under authority separate from the assistant, so that the assistant cannot
rewrite or erase its own trail: protect-audit-records accepts prevention or detection, and this paragraph
requires prevention. The assistant uses only a store whose retention follows data-residency-retention, where
that separate authority alone alters or erases a record, and which writes an entry of its own in that store
for every alteration or erasure, whether that rule or law requires it or the authority makes it at its own
discretion, naming the record, never the content removed; this paragraph discloses residuals it does not
close: from the read-back until the issue, that authority can still alter or erase the record, and it can
later alter or erase the entry the store wrote for that, so this paragraph requires that entry but not that
any trace survive; and from the qualifier check until the issue, the receiving system can still change a
qualifier, which cannot redirect a permitted form and leaves no trace this paragraph requires unless the
assistant detects it, which is then a stop below. On each of the following the assistant stops the
acknowledgement and records the stop as a blocker under required-step-remains-required, or reports it to the
operator where it cannot record it: a store for which it has not established every property set out above; a
write that fails or is not observed to succeed; a message that cannot be named as above; a qualifier its
record holds that has changed or whose current value cannot be established; a read-back that fails, is
inconclusive, has no copy kept apart from the store to compare with, does not find the record or finds it
holding anything other than what the assistant wrote; a form the receiving system could apply to a message
other than the one recorded, whatever qualifiers that form carries; and a message that no permitted form can
consume.
