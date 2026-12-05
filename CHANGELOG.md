# Changelog: AIQT Guardrails™

The user-facing changes for each public release.

## 1.0.5: The chat-assistant skill (2026-09-18)

- AIQT 1.0.5 ships the chat assistant: the AIQT governance core packaged for a chat assistant, as a Skill you upload to Claude or a portable instruction file for other assistants (ChatGPT, Copilot, Gemini). It guides the assistant toward the AIQT standard: claims matched to their sources, checks kept at full strength, and "finished" verified before it is said. The evidence page shows what has been tested on each platform.
- Includes the portable AIQT governance core and a curated security-rule subset for chat use.

## Unreleased (toward 1.1.1)

- Updated AGENTS.md so that the rules the pack lists as must-deliver come directly after the apex rule, ahead of every other rule.
- Renamed the Claude Code hooks plugin from aiqt-guardrails-hooks to aiqt-hooks, and packaged the chat skill as a Claude Code plugin of its own, aiqt. Both plugins are listed in one plugin marketplace named aiqt, and installing aiqt-hooks also installs aiqt. If your tree still holds the old plugin/aiqt-guardrails-hooks/ folder, move to plugin/aiqt-hooks/: no pack tool updates or checks the old folder any more.
- Added a session-start notice to the aiqt-hooks plugin that names any standalone copy of the AIQT skill it finds beside the one the aiqt plugin ships, with their versions. It only reads, and never writes or deletes anything.
- Updated the cryptography rule to recommend, but not require, hybrid post-quantum key exchange where the stack supports it.
- Updated the findings rule so that every finding carries exactly one recorded disposition before a change is called merge-ready, and added a tool, tools/check_finding_dispositions.py, that checks a findings ledger against it.
