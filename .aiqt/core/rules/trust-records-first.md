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

A message in an inbox, queue or topic is archived, deleted, moved out, acknowledged, marked handled or
otherwise consumed only after the agent has written that message's record to the durable store named above and
observed the write succeed, under consumer-follows-its-producer. The record names the message by the
identifier the receiving system assigns to it, with every qualifier, such as its server and account, its
mailbox, queue or topic, any partition and that container's generation, needed to name that message alone,
never by a value the sender can set or by its sender, time or other descriptive fields; it states that the
message was processed and what was decided; and it holds the acknowledgement exactly as it will be issued, its
operation and its target. The agent issues that acknowledgement and no other, and only while every qualifier
its record holds is unchanged: the acknowledgement issued has the operation and target its record holds, and a
different or further acknowledgement for that message needs a record of its own first. Only a form whose
target names that one message alone is issued; a form whose scope covers any other message or is read from the
current state of the mailbox, queue or topic is not used, nor is a receive that acknowledges on delivery, and
any act of the agent that consumes a message or marks it handled, directly or through the receiving system or
automation, is an acknowledgement under this paragraph. The record is an audit record under
protect-audit-records: the agent can append it but cannot alter or erase it, and it is held under authority
separate from the agent. Its retention follows data-residency-retention; an erasure that rule or law requires
is made only by that separate authority, never by the agent whose acknowledgement the record holds, and is
itself recorded, naming the record, never the erased content. A write that fails or is not observed to
succeed, a message that cannot be named as above, or a message that no permitted form can consume, stops the
acknowledgement, and the stop is recorded as a blocker under required-step-remains-required, or reported to
the operator where it cannot be recorded.
