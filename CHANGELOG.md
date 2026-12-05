# Changelog: AIQT Guardrails™

The user-facing changes for each public release.

## 1.0.5: The chat-assistant skill (2026-09-18)

- Added the AIQT skill for Claude and portable AIQT instructions for ChatGPT, Copilot and Gemini.

## Unreleased (toward 1.1.1)

- AGENTS.md generation and validation now require a valid priority-rule list and enforce its ordering.
- Renamed the Claude Code hooks plugin from aiqt-guardrails-hooks to aiqt-hooks, and packaged the chat skill as a Claude Code plugin of its own, aiqt. Both plugins are listed in one plugin marketplace named aiqt, and installing aiqt-hooks also installs aiqt. Adopters of the old aiqt-guardrails-hooks plugin must move to aiqt-hooks; the steps are in [INSTALL.md](https://github.com/jposluns/guardrails/blob/main/INSTALL.md).
- The aiqt-hooks plugin now flags duplicate AIQT skills in Claude Code at session start.
- Updated the cryptography guidance for post-quantum key exchange.
- Record an outcome for every finding before merging. A new validation tool checks that each finding has a recorded outcome.
