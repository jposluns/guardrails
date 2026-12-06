# Install AIQT Guardrails

This file gives developer install detail for AIQT Guardrails: the Claude Code plugins, Gemini CLI and
Python. For a chat assistant, use the skill or an instruction file instead: the
[install page](https://aiqt.ai/install/) links the skill, and the
[step-by-step page](https://aiqt.ai/install/details/) has a short guide for each assistant.

## Which package to install

| Package | For which assistant | What it contains |
| --- | --- | --- |
| The prompt below | A development assistant, such as Claude Code, Codex, Cursor or Copilot | Text you paste into the assistant. It asks the assistant for a plan to add the AIQT rules, hooks and checks that fit your project, and OPFiles by default, and to change nothing until you approve the plan. |
| The AIQT skill (zip download) | A chat assistant that accepts skills, such as Claude or ChatGPT | The chat skill: a zip of instructions holding AIQT's main principle, its four facets and its chat security rules. |
| The `aiqt` plugin | Claude Code | The same chat skill, installed as a Claude Code plugin. |
| The `aiqt-hooks` plugin | Claude Code | Enforcement hooks: programs that check some of the assistant's actions and block or warn. Installing it also installs `aiqt`. |

Do not install the AIQT skill on its own beside the `aiqt` plugin. In Claude Code, install one or the
other, not both.

## Start with the prompt

Paste this prompt into Claude Code, Codex, Antigravity CLI, Gemini CLI, Cursor, Copilot, or any other
development assistant:

```text
Install AIQT Guardrails in this project and walk me through adopting it. Read https://aiqt.ai/llms.txt and the repository https://github.com/jposluns/guardrails first. Propose an adoption plan: the AIQT rules, hooks, and checks that fit this project's languages and tools, and OPFiles (https://opfiles.ai/llms.txt) for the project's operational records unless I opt out. Before building any new guardrail, check whether jposluns/guardrails already has one that fits. Name every file you would create or change, and why. Change nothing until I approve the plan.
```

The assistant proposes a plan for you to approve first. The plan includes OPFiles (OPF) for your
project's records by default. OPF is optional: say so in your plan review and the adoption skips it. You
can add it later.

Google users: Gemini CLI eligibility changed for some Google plans, and those users are directed to
Antigravity CLI, whose command is `agy`. See the
[Gemini CLI notice](https://github.com/google-gemini/gemini-cli/discussions/27274).

## Claude Code plugins

A plugin is an add-on that Claude Code installs. A plugin marketplace is a list of plugins it can
install from. AIQT ships 2 Claude Code plugins in 1 plugin marketplace named `aiqt`:

- `aiqt` holds the AIQT skill.
- `aiqt-hooks` holds the Claude Code hooks. Installing it also installs `aiqt`.

Neither plugin holds the full AIQT rule set. For the AIQT rules, hooks and checks that fit your
project, paste [the prompt](#start-with-the-prompt) into Claude Code.

A hook is a Python program that Claude Code runs at set moments, such as before the assistant runs a
command or edits a file. The hooks run code on your machine, so they are opt-in: installing `aiqt-hooks`
is the opt-in. Install it only if you want them. The hooks need the Python version that
[Python](#python) gives.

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

Most hooks are on as soon as you install `aiqt-hooks`. You do not need to turn them on. One hook,
`console-prefix-pretool`, stays off until you turn it on (see below). Some hooks do nothing until your
project has a file or setting that the hook names.

- Most hooks block or warn, but only on the specific actions they are built to catch.
- Some act only in projects that have committed a file they read.
- A few only keep records or add context.

Each hook has written limits on what it catches. Its entry in
[the enforcement register](https://aiqt.ai/enforcement) gives its technical limits.

The hooks plugin also ships one hook that is off when you install it: `console-prefix-pretool`. Once
on, it checks that the assistant's recent text starts with a pattern you set. By default, the hook adds
an informational note. To enable it, edit your Claude Code settings file.
[Its entry in the enforcement register](https://aiqt.ai/enforcement#mechanism-hook-console-prefix-pretool)
says exactly what to add, and gives its technical limits.

To remove the hooks, uninstall the `aiqt-hooks` plugin in Claude Code, from the `aiqt` marketplace you
installed it from. That removes the hooks the plugin turns on. It does not remove an entry you added to
your settings file to turn on `console-prefix-pretool`: that entry is yours, not the plugin's, so delete
it yourself. Not yet checked: whether uninstalling `aiqt-hooks` also removes the `aiqt` plugin that came
with it. To remove the skill too, uninstall `aiqt` as well.

### If you also have the skill installed on its own

Do not install the AIQT skill on its own beside the `aiqt` plugin.

Also have the AIQT skill installed on its own, as a personal, project or organization skill? Claude Code
loads both copies, and you will see the skill twice. The plugin copy is the one named `/aiqt:aiqt`. The
other is your standalone copy. With `aiqt-hooks` installed, a notice at the start of each session names
each standalone copy it finds. Remove the standalone copy. If you keep it, the notice names it.

### Plugin manifests

The plugin manifests are `plugin/aiqt/.claude-plugin/plugin.json` and
`plugin/aiqt-hooks/.claude-plugin/plugin.json`. Read a plugin's current version in its manifest. In
this repository, `tools/gen_hooks.py` writes both manifests, and the plugin marketplace file
`.claude-plugin/marketplace.json`, from the `[plugin]` `version` in `.aiqt/core/hooks/manifest.toml`.
Of those three files, the generator writes only the `aiqt-hooks` manifest in an adopter's tree.
Both manifests give the licence Apache-2.0 and the repository https://github.com/jposluns/guardrails.
The `aiqt-hooks` manifest lists `aiqt` as a dependency.

### Moving from the old hooks plugin

The hooks plugin `aiqt-guardrails-hooks` is renamed `aiqt-hooks`, and its folder moves from
`plugin/aiqt-guardrails-hooks/` to `plugin/aiqt-hooks/`. `aiqt-hooks` no longer carries a copy of the
chat skill: the skill reaches you once, from the `aiqt` plugin. If you publish `aiqt-hooks` in a plugin
marketplace of your own, list `aiqt` in that same marketplace, since the dependency names it by its bare
name. The pack tools work with `plugin/aiqt-hooks/`. Follow the steps below to retire the old folder.

If your tree still holds `plugin/aiqt-guardrails-hooks/`, run these steps in this order.

1. Run `python3 tools/gen_hooks.py`. From the hooks source in `.aiqt/core/hooks/`, it creates
   `plugin/aiqt-hooks/` with `.claude-plugin/plugin.json`, `hooks/hooks.json` and
   `hooks/scripts/aiqt_hooks.py`.
2. If `plugin/aiqt-hooks/skills/` exists (an earlier version of `tools/gen_skill.py` wrote the chat
   skill there), remove it: `git rm -r plugin/aiqt-hooks/skills` if it is tracked, or
   `rm -r plugin/aiqt-hooks/skills` if it is not. `tools/gen_skill.py` no longer writes a copy there
   and never deletes one. Until the folder is gone, `python3 tools/gen_skill.py` exits 2 and
   `python3 tools/gen_skill.py --check` exits 1, each naming it. The adopter conformance suite also
   reports it as a failure, since a copy left there would load the skill a second time. Then run
   `python3 tools/gen_skill.py`.
3. Change any hook command, setting or plugin reference of your own that names the old folder or the
   old plugin name to `plugin/aiqt-hooks/` or `aiqt-hooks`.
4. Delete `plugin/aiqt-guardrails-hooks/`.

If you installed `aiqt-guardrails-hooks` as a plugin in Claude Code, move that install with these steps.

1. In Claude Code, uninstall the plugin `aiqt-guardrails-hooks` from the marketplace you installed it
   from. The `aiqt` marketplace does not list it: it lists only `aiqt` and `aiqt-hooks`.
2. Add the `aiqt` marketplace, then install `aiqt-hooks`. Installing it also installs `aiqt`.

   ```text
   /plugin marketplace add jposluns/guardrails
   /plugin install aiqt-hooks@aiqt
   ```

## Gemini CLI

Gemini CLI is one of the development assistants the prompt above is written for: paste the prompt into
the CLI your plan or key supports, and it proposes an adoption plan for you to approve first. Google
users, see the [notice above](#start-with-the-prompt).

For a Gemini CLI session, the repository ships `GEMINI.md`, the Gemini surface. It is one of the
generated adapters: `tools/gen_adapters.py` generates it from the same rule corpus as the Claude rules,
and CI checks it for drift.

Gemini in a browser, at gemini.google.com, is a chat assistant and uses a Gem with the full instruction
file pasted into it. The [step-by-step page](https://aiqt.ai/install/details/) has its guide.

## Python

AIQT's tools and hooks require Python 3.14 or newer. The chat skill needs no Python.

To work in a repository, clone this repository and read the governance core under `.aiqt/core/`. The
rules are plain Markdown, and the controls are Python scripts under `tools/` that you can read and run.
