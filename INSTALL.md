# Install AIQT Guardrails

This file gives developer install detail for AIQT Guardrails: the Claude Code plugins, Gemini CLI and
Python. For a chat assistant, use the skill or an instruction file instead: the
[install page](https://aiqt.ai/install/) links the skill, and the
[step-by-step page](https://aiqt.ai/install/details/) has a short guide for each assistant.

## Start with the prompt

Paste this prompt into Claude Code, Codex, Antigravity CLI, Gemini CLI, Cursor, Copilot, or any other
development assistant:

```text
Install AIQT Guardrails in this project and walk me through adopting it. Read https://aiqt.ai/llms.txt and the repository https://github.com/jposluns/guardrails first. Propose an adoption plan: the AIQT rules, hooks, and checks that fit this project's languages and tools, and OPFiles (https://opfiles.ai/llms.txt) for the project's operational records unless I opt out. Before building any new guardrail, check whether jposluns/guardrails already has one that fits. Name every file you would create or change, and why. Change nothing until I approve the plan.
```

The assistant proposes a plan for you to approve first. The plan includes OPFiles (OPF) for your
project's records by default. OPF is optional: say so in your plan review and the adoption skips it. You
can add it later.

## Claude Code plugins

A plugin is an add-on that Claude Code installs. A plugin marketplace is a list of plugins it can
install from. AIQT ships 2 Claude Code plugins in 1 plugin marketplace named `aiqt`:

- `aiqt` holds the AIQT skill.
- `aiqt-hooks` holds the Claude Code hooks. Installing it also installs `aiqt`.

A hook is a Python program that Claude Code runs at set moments, such as before the assistant runs a
command or edits a file. The hooks run code on your machine, so they are opt-in. Install `aiqt-hooks`
only if you want them.

### Install from the project repository

In Claude Code, type the first command below, then one of the 2 install commands.

```text
# Add the marketplace from the GitHub repository
/plugin marketplace add jposluns/guardrails

# The skill only
/plugin install aiqt@aiqt
# The skill and the hooks
/plugin install aiqt-hooks@aiqt
```

### What the hooks do

- Most hooks block or warn, but only on the specific actions they are built to catch.
- Some act only in projects that have committed a file they read.
- A few only keep records or add context.

Each hook has written limits on what it catches. Its entry in
[the enforcement register](https://aiqt.ai/enforcement) gives its technical limits.

One more hook, `console-prefix-pretool`, also ships in the hooks plugin. Installing the plugin does not
turn it on. Once on, it checks that the assistant's recent text starts with a pattern you set. By
default it only adds a note and does not block. Turning it on is not a switch: you edit a Claude Code
settings file by hand. Its entry in the enforcement register says exactly what to add, and gives its
technical limits.

### If you also have the skill installed on its own

Also have the AIQT skill installed on its own, as a personal, project or organization skill? Claude Code
loads both copies, and you will see the skill twice. The plugin copy is the one named `/aiqt:aiqt`. The
other is your standalone copy. You can remove the standalone copy, or keep it if you want it.

### Plugin manifests

Both plugin manifests (`plugin/aiqt/.claude-plugin/plugin.json` and
`plugin/aiqt-hooks/.claude-plugin/plugin.json`) give version 0.7.0, the licence Apache-2.0 and the
repository https://github.com/jposluns/guardrails. The `aiqt-hooks` manifest lists `aiqt` as a
dependency.

## Gemini CLI

Gemini CLI is one of the development assistants the prompt above is written for: paste the prompt into
it, and it proposes an adoption plan for you to approve first.

The Gemini surface is one of the generated adapters, generated from one source and drift-checked in CI.
The generated adapters, a guided install, and a setup doctor arrive with the 1.2.0 developer release,
in development.

Gemini in a browser, at gemini.google.com, is a chat assistant and uses a Gem with the full instruction
file pasted into it. The [step-by-step page](https://aiqt.ai/install/details/) has its guide.

## Python

AIQT's tools and hooks require Python 3.14 or newer. The chat skill needs no Python.

To work in a repository, clone this repository and read the governance core under `.aiqt/core/`. The
rules are plain Markdown, and the controls are Python scripts under `tools/` that you can read and run.
