# Changelog: AIQT Guardrails™

The user-facing changes for each public release.

## 1.0.5: The chat-assistant skill (2026-09-18)

- Added the AIQT skill for Claude and portable AIQT instructions for ChatGPT, Copilot and Gemini.

## Unreleased (toward 1.1.1)

- AGENTS.md generation and validation now enforce the priority-rule ordering and require a valid priority-rule list (.aiqt/core/must-deliver.toml), so existing installations must include one.
- Renamed the Claude Code hooks plugin from aiqt-guardrails-hooks to aiqt-hooks, and packaged the chat skill as a Claude Code plugin of its own, aiqt. Both plugins are listed in one plugin marketplace named aiqt, and installing aiqt-hooks also installs aiqt. Existing installs of the old hooks plugin must move to aiqt-hooks; INSTALL.md in the repository gives the steps.
- The aiqt-hooks plugin now flags duplicate AIQT skills in Claude Code at session start.
- The cryptography guidance recommends, but does not require, hybrid post-quantum key exchange where supported, and also accepts pure ML-KEM key exchange. A home-grown combination of classical and post-quantum key material is never acceptable.
- Record an outcome for every finding before merging. A new validation tool checks that each finding has a recorded outcome.
