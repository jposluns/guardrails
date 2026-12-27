#!/usr/bin/env python3
"""Generate the Claude Code enforcement-plugin surface from the hooks manifest.

The pack's mechanical-enforcement controls are declared in .aiqt/core/hooks/manifest.toml (one
[[hook]] per control) with the handler implementations beside it under .aiqt/core/hooks/scripts/.
This tool renders them into the shipped, NESTED plugin surface under plugin/aiqt-hooks/:
  plugin/aiqt-hooks/hooks/hooks.json             the plugin hook config
  plugin/aiqt-hooks/hooks/scripts/aiqt_hooks.py  the dispatcher, copied with its line endings normalized to LF
                                                 (read as text, so a CRLF or lone CR in the source is written
                                                 as LF: the copy is byte-identical to an LF source only)
  plugin/aiqt-hooks/.claude-plugin/plugin.json   the plugin manifest (with the [skill-plugin] table, it
                                                 declares a dependency on the skill plugin, in every tree)
  plugin/aiqt-hooks/LICENSE, .../NOTICE          the root LICENSE and NOTICE, copied byte for byte
  plugin/aiqt/LICENSE, .../NOTICE                the same two copies for the skill plugin
  .aiqt/LICENSE, .aiqt/NOTICE                    the same two copies for the .aiqt/ set
                                                 (all three pairs in the authoring tree only)
  plugin/aiqt/.claude-plugin/plugin.json         the skill plugin's manifest, from the [skill-plugin] table
                                                 (the authoring tree only; it carries no hooks key)
  plugin/aiqt/hooks/hooks.json, scripts/aiqt_core.py, core/aiqt-core.md
                                                 the skill plugin's core carrier: its only hooks (SessionStart
                                                 and SubagentStart), the script, and the text from the skill
                                                 source (the authoring tree only)
  .claude-plugin/marketplace.json               the repository's plugin marketplace, from the [marketplace]
                                                 table, listing exactly the two plugins (the authoring tree only)
  .claude/settings.json                          this repository's own project hook registration
                                                 (the authoring tree only, never an adopter tree)
NOT owned here: the skill plugin's skills/ tree (the chat skill, skills/aiqt/SKILL.md) is written,
orphan-scanned and drift-checked by tools/gen_skill.py alone, from the same bytes as
site/downloads/aiqt/SKILL.md. The hooks plugin carries no copy of the skill: it reaches the user through the
hooks plugin's dependency on the skill plugin, so the skill loads once from the plugins. This generator never
writes, compares, prunes or deletes anything under a skills/ tree, and build_desired() never lists one.
The plugin is nested (not the whole repo) so an adopter installs only the plugin, never the authoring
repo. The .aiqt/core/hooks/ tree is the single edit point; the generated surface is always
regenerated, never hand-edited, and plugin/aiqt-hooks/hooks/ is a RESERVED subtree (100%
generated, orphan-pruned) exactly like the .cursor/rules/aiqt-guardrails/ adapter: a regular file there that no render
names, or a real directory there holding no rendered file at any depth, is an orphan, and a symlink (to a directory or not) or another entry
that is not a regular file is refused (exit 2, cases 38l, 38o and 38p). The repository-local
.claude/settings.json is generated WHOLE (personal settings belong in .claude/settings.local.json): it
registers the PROJECT_HOOK_IDS controls for this repository's own Claude Code sessions, each matcher copied
from the manifest, so those controls run here without the plugin installed. run() renders it ONLY when the
generated tree carries the authoring marker .aiqt/authoring.toml (tracked here, never shipped), so an
adopter run never creates, overwrites or deletes an adopter's own .claude/settings.json; build_desired()
never renders it, because conformance.py C5 reuses build_desired() to judge an adopter install, which this
repository's project settings must not oblige. Validation is
fail-closed: every manifest `rules` entry must name a real corpus-id in .aiqt/core/rules/ (via
gen_rules.load_corpus), the event must be on the known-event whitelist, a tool event must carry a
compilable matcher and a non-tool event must not, `default` must be an allowed keyword with the
non-blocking `warn` legal only on a WARN_EVENTS event (PostToolUse, PostToolUseFailure,
UserPromptSubmit, Stop, SubagentStop, SessionStart, TeammateIdle), under an explicit bake stage, or for
a PreToolUse handler the dispatcher lists in NOTE_ONLY_PRETOOL_MODES (whose control must declare it),
the named handler must exist in the source script, and `residue` must be non-empty, so a typo can never
silently no-op an enforcement control.

Per-hook timeout and derived onFailure, OFF by default. A [[hook]] may author an optional integer
`timeout` (TIMEOUT_MIN to TIMEOUT_MAX seconds), and the [plugin] table may author
`claude-code-min-version` plus the render switch `on-failure-render`. While the switch is false or
absent (this repository's current setting), NEITHER an authored per-hook timeout NOR any onFailure key
is rendered, so the emitted hooks.json stays byte-identical to the pre-switch output. The switch ships
off because how a client older than 2.1.295 treats the unknown onFailure key in hooks.json is
unverified (it could ignore the key, warn, reject that entry, or reject the whole file, and the last
would silently disable every hook, a fail-open regression). With the switch on, every launcher renders
its configured timeout (the authored value, or TIMEOUT where none is authored), and exactly the
enforce-stage PreToolUse hooks whose default is "block" also render "onFailure": "block"; a warn hook
never carries onFailure, and no Stop, TeammateIdle or other non-PreToolUse hook ever carries it. With
the switch on, an authored timeout at or below the dispatcher's PreToolUse budget plus the margin its
deadline line reserves (PRETOOL_BUDGET_SECONDS + (HOOK_TIMEOUT_SECONDS - PRETOOL_BUDGET_SECONDS), both
read from the dispatcher, which is TIMEOUT because check_deadline holds the mirror to it) fails closed
(exit 2, naming the hook and the minimum), for a hook of any event, default or stage, so every
rendered AUTHORED timeout leaves the dispatcher more time past its budget than the margin its own
deadline design reserves. A hook that authors no timeout is the exception: it renders TIMEOUT, which is
exactly the budget plus the margin, the value an author may not write. Refusing an authored value above
the budget but not above budget plus margin (9 or 10 seconds today) is a chosen stricter policy, not a
mechanical need: today's 8-second budget is at least 1 second below those timeouts, no less than the
DEADLINE_MIN_MARGIN slack check_deadline accepts for the default timeout, so a PreToolUse hook can still
fail closed at the dispatcher's own deadline. While the switch is off an authored timeout is not
rendered, so only the TIMEOUT_MIN to TIMEOUT_MAX range applies.
  gen_hooks.py             regenerate the plugin surface
  gen_hooks.py --check     fail (exit 1) on drift; exit 2 on a malformed source or a read/write failure
  gen_hooks.py --self-test build synthetic trees and assert the generator's own fail-closed invariants
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: gen_hooks.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import ast
import hashlib
import json
import math
import os
import re
import shutil
import stat
import subprocess
import tomllib
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gen_common import repo_root, load_toml, unknown_args_refused  # noqa: E402
from _standards import dir_chain_or_absent, dir_or_absent, dir_present  # noqa: E402
from gen_rules import load_corpus  # noqa: E402
# The pack-version alignment rule shared with the chat skill: one first-version constant for both components.
from gen_skill import PACK_ALIGN_FIRST_VERSION, pack_alignment_problem, resolve_pack_version  # noqa: E402
# The core carrier text of the skill plugin: rendered by gen_skill from the same resolve() data as SKILL.md.
from gen_skill import CORE_END_FORMAT, CORE_MAX_CHARS, SKILL_SRC_PARTS, core_text  # noqa: E402

# The nested plugin surface, as repo-root-relative forward-slash paths. hooks/ under the plugin root is
# the reserved subtree (fully generated, orphan-scanned); .claude-plugin/ is NOT walked, only its
# plugin.json is managed, so a future hand-authored sibling stays out of reach of the prune.
PLUGIN_ROOT_PARTS = ("plugin", "aiqt-hooks")
PLUGIN_ROOT_REL = "/".join(PLUGIN_ROOT_PARTS)
HOOKS_SUBTREE_PARTS = PLUGIN_ROOT_PARTS + ("hooks",)
HOOKS_JSON_REL = PLUGIN_ROOT_REL + "/hooks/hooks.json"
SCRIPT_REL = PLUGIN_ROOT_REL + "/hooks/scripts/aiqt_hooks.py"
PLUGIN_JSON_REL = PLUGIN_ROOT_REL + "/.claude-plugin/plugin.json"
# The skill plugin and the marketplace (the maintainer's two-plugin decision of 2026-11-14: aiqt the skill and
# aiqt-hooks depending on it, in one marketplace named aiqt, the project name: the fleet distribution standard of
# 2026-11-15, section 1, and the maintainer's ruling of 2026-11-15, which supersedes the earlier name
# aiqt-guardrails; packaging_problems refuses a marketplace named other than the skill plugin). Both are rendered by run() only, and only in the
# authoring tree when the manifest carries the [skill-plugin] and [marketplace] tables, like the licence copies:
# build_desired() never carries them, so conformance.py C5 never requires them of an adopter, and an adopter
# tree never gets, loses or changes one. The skill plugin's manifest carries no hooks key, and the only hooks the
# skill plugin registers are its core carrier's (SKILL_CORE_RELS below, the owner's layout ruling of 2026-12-22):
# this generator writes exactly those three files under its hooks/ directory and refuses any other entry there;
# its skills/ tree is tools/gen_skill.py's. The
# marketplace's plugin sources are the plugin roots' paths relative to the repository root, never a branch, tag
# or commit. This is the relative-source layout; the hosted archive marketplace is a later change. The hooks
# plugin's dependency on the skill plugin is NOT authoring-only: build_desired() renders it in every tree whose
# manifest carries the [skill-plugin] table, an adopter tree included, and C5 requires it there (self-test case
# 38f). The hooks plugin carries no copy of the skill, so the dependency is the one route by which a user of the
# hooks plugin gets the skill; an adopter's hooks plugin without it would leave that user with no skill and no
# sign of it. An adopter who publishes the hooks plugin in a marketplace of their own therefore lists the skill
# plugin, under the [skill-plugin] name, in that same marketplace, since a bare dependency name resolves only
# there (the Claude Code plugin dependencies documentation, read 2026-11-29). How the CLI reports a dependency
# its marketplace cannot resolve has not been observed here.
SKILL_PLUGIN_ROOT_PARTS = ("plugin", "aiqt")
SKILL_PLUGIN_ROOT_REL = "/".join(SKILL_PLUGIN_ROOT_PARTS)
SKILL_PLUGIN_JSON_REL = SKILL_PLUGIN_ROOT_REL + "/.claude-plugin/plugin.json"
# The skill plugin's core carrier (the owner's layout ruling of 2026-12-22: the aiqt plugin carries the script
# that loads the always-on core, and the build check allows only this script and its two files). run() renders
# the three files in the authoring tree only, when the manifest carries the [skill-plugin] table and the tree
# holds the skill source (core_carrier_files); build_desired() never carries them, so conformance.py C5 never
# requires them of an adopter. hooks.json registers SessionStart with NO matcher, so the core is injected at
# startup, resume, clear, compact and fork (a measured live run found that startup text is gone after a
# compaction unless the hook fires again there; a resumed or forked session keeps the copy injected at its
# start, the hook fires again with source resume or fork, and on Claude Code 2.1.355 a resume and a fork with the
# same text added no second copy), and SubagentStart, whose additionalContext a live run of a test
# plugin on Claude Code 2.1.355 found in a general-purpose, an Explore and a plugin-defined subagent (other
# subagent kinds were not measured). Each launcher is python3 -I with the script and its mode and the sha256 of
# aiqt-core.md, which the script checks before it injects the text. aiqt-hooks emits no core, and it depends on aiqt, so an install
# of either plugin has the core printed once per hook firing. No [[hook]] entry describes it: the carrier is not an
# enforcement control, has no handler in aiqt_hooks.py, and is not counted on the site.
CORE_SCRIPT_NAME = "aiqt_core.py"
CORE_SCRIPT_SRC_PARTS = (".aiqt", "core", "hooks", "scripts", CORE_SCRIPT_NAME)
SKILL_HOOKS_JSON_REL = SKILL_PLUGIN_ROOT_REL + "/hooks/hooks.json"
SKILL_CORE_SCRIPT_REL = SKILL_PLUGIN_ROOT_REL + "/hooks/scripts/" + CORE_SCRIPT_NAME
SKILL_CORE_TEXT_REL = SKILL_PLUGIN_ROOT_REL + "/hooks/core/aiqt-core.md"
SKILL_CORE_RELS = (SKILL_HOOKS_JSON_REL, SKILL_CORE_SCRIPT_REL, SKILL_CORE_TEXT_REL)
CORE_EVENTS = (("SessionStart", "session"), ("SubagentStart", "subagent"))
MARKETPLACE_JSON_REL = ".claude-plugin/marketplace.json"
SKILL_PLUGIN_KEYS = ("name", "description")
MARKETPLACE_KEYS = ("name",)
# The plugin.json key the hooks plugin declares its dependency under, a list of plugin names. The form is
# documented: the Claude Code plugin manifest reference (Fields, dependencies) and its Plugin dependencies page
# give "dependencies" as an array whose entries may be bare plugin names, and a bare name resolves against the
# declaring plugin's own marketplace (read from the published documentation on 2026-11-28). One live run on
# Claude Code 2.1.355, with test plugins loaded from folders, saw the CLI read the field: the dependent plugin
# alone was listed as disabled with a "not installed" error, and with both loaded a session held both. A
# dependency installed from this repository's marketplace was observed, at user scope, on Claude Code 2.1.355;
# the pinned-CLI validation (a later change) is the standing test. It is one constant so a correction is one
# edit plus regeneration.
DEPENDENCIES_KEY = "dependencies"
SCRIPT_NAME = "aiqt_hooks.py"
# ${CLAUDE_PLUGIN_ROOT} resolves to the installed plugin dir, so the script path is relative to it
# regardless of where the plugin is nested in this authoring repo.
SCRIPT_PLUGIN_PATH = "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/" + SCRIPT_NAME
# The repository-local project registration (the dogfood wiring): this repository's own sessions load
# .claude/settings.json, so the controls listed here run without the plugin installed. Rendered by run()
# only, never by build_desired() (conformance.py C5 reuses that for an adopter install). $CLAUDE_PROJECT_DIR
# is the project root Claude Code sets when it spawns a hook command, double-quoted so a root holding a
# space stays one word; the script is the drift-gated plugin copy, which the plugin hooks/ tree entry of
# the gensrc registry protects (the source dispatcher is only a block entry there).
PROJECT_SETTINGS_REL = ".claude/settings.json"
PROJECT_HOOK_IDS = ("gensrc-edit-guard",)
PROJECT_SCRIPT_PATH = '"$CLAUDE_PROJECT_DIR"/' + SCRIPT_REL
# The authoring-tree test. Those project settings are this repository's dogfood wiring, but this tool ships to
# adopters, so run() renders them ONLY when the tree it generates carries this marker: a tracked file that the
# ownership map excludes from the release by an exact literal (gen_manifest.check_authoring_only refuses it a
# release class), so no release, pin or install puts it in an adopter tree. The test reads the generated tree
# itself, never an environment variable or the cwd, so the tree tested is the tree written. Without the
# marker (every adopter tree) .claude/settings.json is never created, overwritten or deleted. A present
# marker that is not a regular file of at most AUTHORING_MARKER_MAX_BYTES (the bound gensrc_guard applies,
# _GENSRC_MAX_BYTES, pinned by tools/selftest_aiqt_hooks.py) holding exactly AUTHORING_MARKER fails closed
# (exit 2), so damage to it here cannot silently drop the drift check. AUTHORING_ONLY_REL is the never-shipped
# roster: gen_gensrc and gen_manifest both read it from this file statically (gen_gensrc.read_authoring_roster),
# gen_gensrc scopes its registry entries "authoring", so gensrc_guard enforces them only where this marker is
# exact, and gen_manifest keeps them out of the release (with this roster as imported beside it, whatever a
# tree under check rosters). Keep it a tuple of literals, or of non-dunder names each bound exactly once, by
# one plain top-level assignment above it, to a str literal; any other binding fails closed.
AUTHORING_MARKER_REL = ".aiqt/authoring.toml"
AUTHORING_MARKER = {"format-version": 1, "role": "pack-authoring-repository"}
AUTHORING_MARKER_MAX_BYTES = 1_000_000
AUTHORING_ONLY_REL = (AUTHORING_MARKER_REL, PROJECT_SETTINGS_REL)
# The pack version file (generated from changelog.toml by tools/gen_changelog.py). From pack
# PACK_ALIGN_FIRST_VERSION (gen_skill) on, the [plugin] version must equal the pack version
# (check_plugin_version), in the authoring tree only, where this file is the pack version
# (gen_skill.resolve_pack_version, which reads and bounds it); an adopter tree is not re-checked. Between
# release cuts it reads X.Y.Z-dev, which the release-time rule does not judge (gen_skill.pack_alignment_problem).
# This generator never parses it itself.
PACK_VERSION_REL = "VERSION"
# The licence copies (Apache License 2.0 section 4(a) and 4(d)): a recipient of either vendored set, the nested
# plugin an adopter installs alone or the .aiqt/ set an adopter install creates, must receive a copy of the
# licence and of the NOTICE. Each LICENCE_FILES member at the repository root is copied BYTE FOR BYTE (read and
# compared as bytes, never decoded, so a line-ending or encoding change is drift) into each LICENCE_HOMES
# directory. run() renders them ONLY in the authoring tree (authoring_tree), because in an adopter tree the root
# LICENSE and NOTICE are the adopter's own: there the shipped copies are never written, compared or deleted.
# build_desired() never carries them, so conformance.py C5 does not oblige an adopter install to hold them. They
# sit outside the reserved hooks/ subtree and are never orphan-pruned. A root source that is absent or is not a
# regular file (a symlink is not followed) fails closed (exit 2).
LICENCE_FILES = ("LICENSE", "NOTICE")
LICENCE_HOMES = (PLUGIN_ROOT_REL, SKILL_PLUGIN_ROOT_REL, ".aiqt")
# The authoring-SCOPED roster: SHIPPED paths this tool generates and drift-checks ONLY in the authoring tree, the
# licence copies above (every LICENCE_HOMES x LICENCE_FILES path) plus the skill plugin's manifest, the
# marketplace file and the three core carrier files (self-test case 36 pins the equality). Unlike
# AUTHORING_ONLY_REL these ship: they keep their release class, because gen_manifest.check_authoring_only (the
# never-ship check) reads AUTHORING_ONLY_REL alone, so they are never on that roster. gen_gensrc reads this
# roster statically (read_authoring_roster with SCOPED_ROSTER_NAME) and scopes their registry entries
# "authoring", so gensrc_guard honours them only where the authoring marker is exact, matching run(), which
# never touches them in an adopter tree. gen_manifest.cross_check_exclusions exempts only scoped entries that are
# also on AUTHORING_ONLY_REL, so an EXACT [[exclusion]] literal for one of these copies is refused as
# swallowing a gensrc target. The same binding rules as AUTHORING_ONLY_REL apply: a tuple of str literals bound
# once by one plain top-level assignment.
AUTHORING_SCOPED_REL = (".aiqt/LICENSE", ".aiqt/NOTICE", "plugin/aiqt-hooks/LICENSE",
                        "plugin/aiqt-hooks/NOTICE", "plugin/aiqt/LICENSE", "plugin/aiqt/NOTICE",
                        "plugin/aiqt/.claude-plugin/plugin.json", ".claude-plugin/marketplace.json",
                        "plugin/aiqt/hooks/hooks.json", "plugin/aiqt/hooks/scripts/aiqt_core.py",
                        "plugin/aiqt/hooks/core/aiqt-core.md")

# The event whitelist, in the fixed render order (doc-confirmed event names, 2026-08-17; SessionStart
# and TeammateIdle re-confirmed against the hooks reference 2026-08-29). PostToolUseFailure, the tool
# event fired after a tool call that started and failed, is the name the preview .preview/clock-inject.py
# documents and registers; it was not re-confirmed against the hooks reference for this list. A typo'd
# event must fail closed here, never silently produce a hook no platform will fire.
KNOWN_EVENTS = ("PreToolUse", "PostToolUse", "PostToolUseFailure", "UserPromptSubmit", "Stop",
                "SubagentStop", "SessionStart", "TeammateIdle")
# these require a matcher; the others must omit it
TOOL_EVENTS = {"PreToolUse", "PostToolUse", "PostToolUseFailure"}
# A non-blocking "warn" default is legal on every event EXCEPT PreToolUse: on a PreToolUse control a
# silent non-decision would weaken an enforcement point, so warn there requires the explicit,
# recorded stage = "bake" posture below, or a handler the dispatcher names in NOTE_ONLY_PRETOOL_MODES: such
# a handler decides nothing but an allow or a note by default (its only blocking results are a miswired
# event and a deny the adopter explicitly opts into), and main() turns each of its error paths into a warning
# on exit 0, so "warn" is its truthful default (and the only one cross_check accepts for it).
# SessionStart cannot block at the platform (exit 2 only shows
# stderr, doc-confirmed 2026-08-29), so a SessionStart control MUST declare warn: a block/ask claim
# there would be an overclaim the platform cannot honour.
WARN_EVENTS = {"PostToolUse", "PostToolUseFailure", "UserPromptSubmit", "Stop", "SubagentStop",
               "SessionStart", "TeammateIdle"}
NONBLOCK_EVENTS = {"SessionStart"}  # the platform cannot block these: default must be "warn"
STAGES = {"bake", "enforce"}  # stage is optional authoring metadata; absent means "enforce"
NOTE_ONLY_NAME = "NOTE_ONLY_PRETOOL_MODES"  # the dispatcher's tuple of note-only PreToolUse handlers

HOOK_KEYS = {"id", "rules", "platform", "event", "matcher", "handler", "default", "class", "residue",
             "stage", "timeout", "registration"}
REQUIRED_HOOK_KEYS = HOOK_KEYS - {"matcher", "stage", "timeout", "registration"}
# Optional per-hook registration: "plugin" (absent means this) renders the control into the plugin hooks.json;
# "opt-in" keeps it out of hooks.json, so an adopter who has not turned it on starts no process for it, and its
# residue must say how the adopter registers it. An opt-in control is still validated, cross-checked and listed
# in the ledger like any other; only its plugin registration is withheld.
REGISTRATIONS = {"plugin", "opt-in"}
PLUGIN_KEYS = ("name", "version", "description", "author-name", "author-email", "homepage", "repository", "license")
# The fleet skill and plugin distribution standard (adopted 2026-11-15). Section 2:
# every plugin.json carries these fields (author rendered from author-name and author-email), so
# packaging_problems names a rendered plugin manifest missing one. Section 1: no plugin or marketplace name
# starts with one of RESERVED_NAME_PREFIXES (the plugins reference, name), refused by load_manifest and
# _check_packaging. The licence is an SPDX identifier, held here to the SPDX short-identifier shape (letters,
# digits, "-" and "."; SPDX_ID_RE): a shape check, not a lookup in the SPDX licence list, and a licence
# expression (MIT OR Apache-2.0) is refused. The repository is an https URL with no whitespace (REPOSITORY_RE).
STANDARD_PLUGIN_FIELDS = ("name", "version", "description", "author", "homepage", "repository", "license")
RESERVED_NAME_PREFIXES = ("claude-", "anthropic-", "anthropics-", "cc-plugin-")
SPDX_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]*\Z", re.ASCII)
REPOSITORY_RE = re.compile(r"https://[^\s/]+/\S+\Z")
# Optional [plugin] keys. claude-code-min-version records the oldest client version whose documented
# onFailure semantics the authored fields rely on; on-failure-render gates whether the per-hook timeout
# and the derived onFailure block are rendered at all (false or absent: the legacy byte-identical
# output, this repository's current posture; see the module docstring for why it ships off).
PLUGIN_OPTIONAL_KEYS = ("claude-code-min-version", "on-failure-render")
PLATFORMS = {"claude-code"}
DEFAULTS = {"block", "warn"}  # no-ask posture: "ask" is not a permitted default
CLASSES = {"a", "b", "c", "d"}
# Strict MAJOR.MINOR.PATCH, matched with .match so the string must hold the version and nothing else:
# [0-9] (never \d, which also matches other scripts' digits), no leading zero in a component, and \Z
# (never $, which also matches just before a trailing newline).
SEMVER_RE = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z")
ID_RE = re.compile(r"^[a-z][a-z0-9-]*$")     # a stable kebab-case control id
CID_RE = re.compile(r"^[a-z0-9]{6,}$")        # a corpus-id (matches gen_rules' own shape)
HANDLER_RE = re.compile(r"^[a-z][a-z0-9_]*$")
TIMEOUT = 10  # default seconds the platform gives each hook command; while on-failure-render is off,
# the one source of every hook's deadline (an authored per-hook timeout renders only with the switch on)
TIMEOUT_MIN, TIMEOUT_MAX = 1, 600  # the accepted range of an authored per-hook timeout, in seconds
# (with on-failure-render on, check_authored_timeouts also refuses one at or below the dispatcher's
# PreToolUse budget plus its margin)
# onFailure is DERIVED, never authored: with the on-failure-render switch on, "onFailure": "block" is
# rendered exactly when the event is in ONFAILURE_EVENTS, the default is "block" and the stage is
# "enforce"; never for a warn hook, and never on Stop or TeammateIdle, where the documented behaviour
# does not apply. The platform hooks documentation (the source of the 2.1.295 floor): "an onFailure:
# block setting (client 2.1.295 and later) turns a timeout, crash, bad exit or invalid JSON into a
# block"; without it, a timed-out PreToolUse command hook does not block the tool call.
ONFAILURE_EVENTS = ("PreToolUse",)
# The dispatcher mirrors TIMEOUT as HOOK_TIMEOUT_SECONDS and derives its PreToolUse deadline from that
# mirror as PRETOOL_BUDGET_SECONDS = HOOK_TIMEOUT_SECONDS - <margin>, so main() fails closed (exit 2) with
# a named reason before the platform's timeout. check_deadline refuses a mirror that differs from TIMEOUT,
# a margin under DEADLINE_MIN_MARGIN or one that leaves no positive budget, and any other binding of
# either name in the script. It returns that margin, from which check_authored_timeouts derives the
# floor an authored timeout must clear with the switch on (no second literal for it here).
DEADLINE_MIN_MARGIN = 1
_HOOK_TIMEOUT_LINE_RE = re.compile(r"^HOOK_TIMEOUT_SECONDS = (\d+)$", re.M | re.ASCII)
_PRETOOL_BUDGET_LINE_RE = re.compile(
    r"^PRETOOL_BUDGET_SECONDS = HOOK_TIMEOUT_SECONDS - (\d+(?:\.\d+)?)$", re.M | re.ASCII)

# Declares this generator's outputs for the gensrc registry (tools/gen_gensrc.py); additive metadata
# only, it does not affect what this generator produces. The sources are the content-bearing inputs only:
# the pack version source (VERSION in the authoring tree, gen_skill.resolve_pack_version)
# is read by the alignment check and changes no output byte, so neither generator declares it (gen_skill's
# GENSRC_OUTPUTS does not either).
GENSRC_OUTPUTS = (
    {"target": "plugin/aiqt-hooks/hooks/", "kind": "tree",
     "sources": (".aiqt/core/hooks/manifest.toml", ".aiqt/core/hooks/scripts/aiqt_hooks.py"),
     "regenerate": "python3 tools/gen_hooks.py"},
    {"target": "plugin/aiqt-hooks/.claude-plugin/plugin.json", "kind": "file",
     "sources": (".aiqt/core/hooks/manifest.toml", ".aiqt/core/hooks/scripts/aiqt_hooks.py"),
     "regenerate": "python3 tools/gen_hooks.py"},
    {"target": ".claude/settings.json", "kind": "file",
     "sources": (".aiqt/core/hooks/manifest.toml",),
     "regenerate": "python3 tools/gen_hooks.py"},
    {"target": "plugin/aiqt-hooks/LICENSE", "kind": "file",
     "sources": ("LICENSE",),
     "regenerate": "python3 tools/gen_hooks.py"},
    {"target": "plugin/aiqt-hooks/NOTICE", "kind": "file",
     "sources": ("NOTICE",),
     "regenerate": "python3 tools/gen_hooks.py"},
    {"target": "plugin/aiqt/LICENSE", "kind": "file",
     "sources": ("LICENSE",),
     "regenerate": "python3 tools/gen_hooks.py"},
    {"target": "plugin/aiqt/NOTICE", "kind": "file",
     "sources": ("NOTICE",),
     "regenerate": "python3 tools/gen_hooks.py"},
    {"target": "plugin/aiqt/.claude-plugin/plugin.json", "kind": "file",
     "sources": (".aiqt/core/hooks/manifest.toml",),
     "regenerate": "python3 tools/gen_hooks.py"},
    {"target": ".claude-plugin/marketplace.json", "kind": "file",
     "sources": (".aiqt/core/hooks/manifest.toml",),
     "regenerate": "python3 tools/gen_hooks.py"},
    {"target": ".aiqt/LICENSE", "kind": "file",
     "sources": ("LICENSE",),
     "regenerate": "python3 tools/gen_hooks.py"},
    {"target": ".aiqt/NOTICE", "kind": "file",
     "sources": ("NOTICE",),
     "regenerate": "python3 tools/gen_hooks.py"},
    {"target": "plugin/aiqt/hooks/hooks.json", "kind": "file",
     "sources": (".aiqt/core/skill/skill-source.md", ".aiqt/core/rules/", ".aiqt/core/hooks/manifest.toml"),
     "regenerate": "python3 tools/gen_hooks.py"},
    {"target": "plugin/aiqt/hooks/scripts/aiqt_core.py", "kind": "file",
     "sources": (".aiqt/core/hooks/scripts/aiqt_core.py",),
     "regenerate": "python3 tools/gen_hooks.py"},
    {"target": "plugin/aiqt/hooks/core/aiqt-core.md", "kind": "file",
     "sources": (".aiqt/core/skill/skill-source.md", ".aiqt/core/rules/", ".aiqt/core/hooks/manifest.toml"),
     "regenerate": "python3 tools/gen_hooks.py"},
)


def _exists(path):
    """Fail-closed existence probe (gen_adapters idiom): Path.exists() swallows EACCES on an
    unreadable parent (the nested plugin dirs each have one), which would mask a present-but-unreadable
    target as absent. Path.stat() raises on EACCES, so absent -> False and an unreadable parent ->
    OSError, which the caller's fail-closed try turns into exit 2."""
    try:
        path.stat()
    except FileNotFoundError:
        return False
    return True


def _leaf_exists(path):
    """_exists for a generated target or an orphan candidate, probed with os.lstat so a leaf symlink is never
    followed: a dangling symlink is not read as absent (Path.stat() raises FileNotFoundError through it), and no
    write goes through a symlink to the file it names. A leaf that is a symlink, dangling or not, is OSError,
    which the caller's fail-closed try turns into exit 2 (cannot evaluate). So is a leaf that is there but is not
    a regular file (a directory, a FIFO, a socket or a device): it is refused from the lstat alone, before any
    open, so a FIFO is never read (a read would block) and a directory orphan is never pruned (cases 38o).
    Absent -> False; an unreadable parent -> OSError, as _exists."""
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    if stat.S_ISLNK(st.st_mode):
        raise OSError("{} is a symlink; a generated target or orphan candidate is never followed (cannot "
                      "evaluate)".format(path))
    if not stat.S_ISREG(st.st_mode):
        raise OSError("{} is not a regular file; a generated target or orphan candidate that is a directory, FIFO, "
                      "socket or device is never read, written or deleted (cannot evaluate)".format(path))
    return True


def _lstat_present(path):
    """Whether path is there, by os.lstat, never followed: absent (FileNotFoundError) -> False; there, whatever
    it is -> True; any other error (an unreadable parent, a parent that is not a directory, a loop) -> OSError,
    which the caller's fail-closed try turns into exit 2, as _exists and _leaf_exists do. os.path.lexists is
    not used: it answers False for every OSError, so it would read an unreadable parent as absence."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        return False
    return True


def _shown(text):
    """text as run() prints it: a surrogate-escaped character (a path byte that is not UTF-8, as os.walk gives
    it) becomes its backslash escape, so a strict UTF-8 standard output prints the line and the exit stays the
    named one (1 for drift, 2 for a refusal), never a UnicodeEncodeError traceback."""
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def _req_str(table, key, where):
    value = table.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError("{}: field '{}' must be a non-empty string".format(where, key))
    return value


def _check_bridge(data, name):
    """Validate the optional [bridge] table of the parsed manifest data with the shared plugin-release parser
    (_plugin_release_model.parse_bridge, the one the plugin release builder uses), imported lazily so the table has
    one parser. Its bridge_reserved supplies the names a bridge plugin may not be: the skill plugin name
    SKILL_PLUGIN_NAME (aiqt) in every manifest, an adopter's included, any [skill-plugin] name, and the enforcement
    plugin (the [plugin] name) of this manifest. Any refusal, or a shared module that cannot be
    imported, is a ValueError (exit 2). Each bridge plugin name is then held to the [plugin] name's own rules here
    (parse_bridge alone also takes a leading digit and a reserved prefix): a kebab-case id by ID_RE and no
    RESERVED_NAME_PREFIXES member (case 40b, and 40d in an adopter tree). Returns the declared bridge plugins,
    sorted. No render reads them: run() renders the two-plugin marketplace only, so it refuses a declared table in
    the authoring tree (bridge_render_refusal)."""
    try:
        import _plugin_release_model  # noqa: PLC0415  lazy by design: only a manifest with a [bridge] table needs it
    except ImportError as exc:
        raise ValueError("{}: the [bridge] table cannot be validated: tools/_plugin_release_model.py cannot be "
                         "imported ({})".format(name, exc))
    try:
        bridges = _plugin_release_model.parse_bridge(data["bridge"], _plugin_release_model.bridge_reserved(data))
    except _plugin_release_model.BuildError as exc:
        raise ValueError("{}: {}".format(name, exc))
    for bridge in bridges:
        if not ID_RE.fullmatch(bridge):
            raise ValueError("{}: [bridge] plugins entry {!r} must match ^[a-z][a-z0-9-]*$ (kebab-case, the [plugin] "
                             "name form)".format(name, bridge))
        _check_reserved_name(bridge, "[bridge] plugins entry", name)
    return bridges


def bridge_render_refusal(path):
    """Why the authoring tree's render must refuse the hooks manifest at path, or None. This generator renders the
    repository marketplace with exactly the skill plugin and the [plugin] plugin (packaging_problems), while
    tools/build_plugin_release.py's preflight requires that marketplace to list every bridge plugin a [bridge] table
    declares: with a table declared no tree passes both checks. So a declared table is refused (exit 2) until this
    generator renders the bridge plugins, instead of a clean render the builder's --check then fails."""
    data = load_toml(path)
    if "bridge" not in data:
        return None
    bridges = _check_bridge(data, path.name)
    return ("{}: the [bridge] table declares {}, but this generator renders the two-plugin marketplace only and "
            "tools/build_plugin_release.py's preflight requires the repository marketplace to list each bridge "
            "plugin; a [bridge] table is refused in the authoring tree until its bridge plugins are rendered".format(
                path.name, ", ".join(bridges)))


def load_manifest(path):
    """Parse and fully validate the hooks manifest. Returns (plugin_table, hook_tables). Raises
    ValueError on any malformed field (tomllib.TOMLDecodeError subclasses ValueError) and OSError on
    an unreadable file; the caller's fail-closed try maps both to exit 2.

    Control identity is the freeform `id` (unique, kebab-case), NOT the corpus-id: one rule may back
    more than one control (cnsdif has a Stop layer and a PreToolUse diff-source layer), so the corpus
    linkage lives in `rules` (cross-checked against load_corpus) and `id` keys the control."""
    data = load_toml(path)
    extra = set(data) - {"plugin", "hook", "skill-plugin", "marketplace", "bridge"}
    if extra:
        raise ValueError("{}: unknown top-level key(s): {}".format(path.name, ", ".join(sorted(extra))))
    if "bridge" in data:
        _check_bridge(data, path.name)
    plugin = data.get("plugin")
    if not isinstance(plugin, dict):
        raise ValueError("{}: a [plugin] table is required".format(path.name))
    p_extra = set(plugin) - set(PLUGIN_KEYS) - set(PLUGIN_OPTIONAL_KEYS)
    if p_extra:
        raise ValueError("{}: unknown [plugin] key(s): {}".format(path.name, ", ".join(sorted(p_extra))))
    for key in PLUGIN_KEYS:
        _req_str(plugin, key, "{}: [plugin]".format(path.name))
    # The [plugin] name renders into plugin.json and the marketplace, so it is held to a kebab-case id by
    # fullmatch (adapted from #1114): a name holding a second command or a newline is refused, never rendered.
    if not ID_RE.fullmatch(plugin["name"]):
        raise ValueError("{}: [plugin] name must match ^[a-z][a-z0-9-]*$ (kebab-case)".format(path.name))
    _check_reserved_name(plugin["name"], "[plugin]", path.name)
    if not SPDX_ID_RE.match(plugin["license"]):
        raise ValueError("{}: [plugin] license must be one SPDX licence identifier (letters, digits, - and .), "
                         "got {!r}".format(path.name, plugin["license"]))
    if not REPOSITORY_RE.match(plugin["repository"]):
        raise ValueError("{}: [plugin] repository must be an https URL with no whitespace, got {!r}".format(
            path.name, plugin["repository"]))
    _check_packaging(data, plugin, path.name)
    if not SEMVER_RE.match(plugin["version"]):
        raise ValueError("{}: [plugin] version must be SemVer (MAJOR.MINOR.PATCH)".format(path.name))
    if "claude-code-min-version" in plugin:
        minver = plugin["claude-code-min-version"]
        if not isinstance(minver, str) or not SEMVER_RE.match(minver):
            raise ValueError("{}: [plugin] claude-code-min-version must be a SemVer string "
                             "(MAJOR.MINOR.PATCH)".format(path.name))
    if "on-failure-render" in plugin and not isinstance(plugin["on-failure-render"], bool):
        raise ValueError("{}: [plugin] on-failure-render must be a TOML boolean".format(path.name))
    hooks = data.get("hook")
    if not isinstance(hooks, list) or not hooks:
        raise ValueError("{}: at least one [[hook]] entry is required".format(path.name))
    seen_ids = set()
    seen_handlers = set()
    note_only = None  # read from the dispatcher beside the manifest only when a hook needs it
    for hook in hooks:
        if not isinstance(hook, dict):
            raise ValueError("{}: every [[hook]] must be a table".format(path.name))
        missing = REQUIRED_HOOK_KEYS - set(hook)
        if missing:
            raise ValueError("{}: [[hook]] missing key(s): {}".format(path.name, ", ".join(sorted(missing))))
        extra = set(hook) - HOOK_KEYS
        if extra:
            raise ValueError("{}: [[hook]] unknown key(s): {}".format(path.name, ", ".join(sorted(extra))))
        hid = _req_str(hook, "id", "{}: [[hook]]".format(path.name))
        where = "{}: [[hook]] {}".format(path.name, hid)
        if not ID_RE.fullmatch(hid):
            raise ValueError("{}: id must match ^[a-z][a-z0-9-]*$ (a kebab-case control id)".format(where))
        if hid in seen_ids:
            raise ValueError("{}: duplicate hook id".format(where))
        seen_ids.add(hid)
        rules = hook.get("rules")
        if not isinstance(rules, list) or not rules or not all(isinstance(r, str) and r for r in rules):
            raise ValueError("{}: rules must be a non-empty list of corpus-id strings".format(where))
        for rule in rules:
            if not CID_RE.fullmatch(rule):
                raise ValueError("{}: rules entry '{}' is not a corpus-id shape (^[a-z0-9]{{6,}}$)"
                                 .format(where, rule))
        if _req_str(hook, "platform", where) not in PLATFORMS:
            raise ValueError("{}: platform must be one of {}".format(where, "/".join(sorted(PLATFORMS))))
        event = _req_str(hook, "event", where)
        if event not in KNOWN_EVENTS:
            raise ValueError("{}: event '{}' is not a known hook event".format(where, event))
        if event in TOOL_EVENTS:
            matcher = _req_str(hook, "matcher", where)
            try:
                re.compile(matcher)
            except re.error as exc:
                raise ValueError("{}: matcher is not a valid regex: {}".format(where, exc))
        elif "matcher" in hook:
            raise ValueError("{}: matcher is forbidden on the non-tool event {}".format(where, event))
        handler = _req_str(hook, "handler", where)
        if not HANDLER_RE.fullmatch(handler):
            raise ValueError("{}: handler must be a python identifier".format(where))
        if handler in seen_handlers:
            raise ValueError("{}: duplicate handler '{}' (each control has its own)".format(where, handler))
        seen_handlers.add(handler)
        default = _req_str(hook, "default", where)
        if default not in DEFAULTS:
            raise ValueError("{}: default must be one of {}".format(where, "/".join(sorted(DEFAULTS))))
        stage = hook.get("stage", "enforce")
        if not isinstance(stage, str) or stage not in STAGES:
            raise ValueError("{}: stage must be one of {}".format(where, "/".join(sorted(STAGES))))
        if default == "warn" and event not in WARN_EVENTS and stage != "bake":
            if event == "PreToolUse" and note_only is None:
                note_only = note_only_modes(
                    (path.parent / "scripts" / SCRIPT_NAME).read_text(encoding="utf-8"))
            if event != "PreToolUse" or handler not in note_only:
                raise ValueError("{}: default 'warn' is legal only on a {} event, under an explicit "
                                 "stage = \"bake\" posture on PreToolUse, or for a PreToolUse handler the "
                                 "dispatcher lists in {}, not {}"
                                 .format(where, "/".join(sorted(WARN_EVENTS)), NOTE_ONLY_NAME, event))
        if event in NONBLOCK_EVENTS and default != "warn":
            raise ValueError("{}: event {} cannot block at the platform, so default must be 'warn' "
                             "(a block/ask claim there is an overclaim)".format(where, event))
        if "timeout" in hook:
            timeout = hook["timeout"]
            # bool is checked first: a TOML true parses as a Python bool, which is an int subclass and
            # would otherwise pass as 1, a silently wrong one-second deadline.
            if isinstance(timeout, bool) or not isinstance(timeout, int) or \
                    not TIMEOUT_MIN <= timeout <= TIMEOUT_MAX:
                raise ValueError("{}: timeout must be an integer from {} to {} seconds, got {!r}"
                                 .format(where, TIMEOUT_MIN, TIMEOUT_MAX, timeout))
        registration = hook.get("registration", "plugin")
        if not isinstance(registration, str) or registration not in REGISTRATIONS:
            raise ValueError("{}: registration must be one of {}, got {!r}".format(
                where, "/".join(sorted(REGISTRATIONS)), registration))
        if _req_str(hook, "class", where) not in CLASSES:
            raise ValueError("{}: class must be the EN-5 letter a/b/c/d".format(where))
        _req_str(hook, "residue", where)  # required, never empty: the control's honest coverage gap
    return plugin, hooks


def _check_reserved_name(value, table, name):
    """Refuse (ValueError, exit 2) a plugin or marketplace name that starts with a RESERVED_NAME_PREFIXES member
    (the fleet distribution standard, section 1, after the plugins reference on name)."""
    for prefix in RESERVED_NAME_PREFIXES:
        if value.startswith(prefix):
            raise ValueError("{}: {} name {!r} must not start with {!r} (a reserved prefix)".format(
                name, table, value, prefix))


def _check_packaging(data, plugin, name):
    """Validate the optional [skill-plugin] and [marketplace] tables of the parsed manifest data, fail-closed
    (ValueError, exit 2): each a table holding exactly its keys (SKILL_PLUGIN_KEYS, MARKETPLACE_KEYS) as
    non-empty strings, each name a kebab-case id by fullmatch, the skill plugin's name distinct from the
    [plugin] name, a [marketplace] only beside a [skill-plugin], so the marketplace always lists exactly the
    two plugins, and a [skill-plugin] only beside a [marketplace], so the authoring tree never renders the
    hooks plugin's dependency without the marketplace that resolves it, and run() always judges that dependency
    with packaging_problems. Returns (skill_plugin, marketplace), each None when absent."""
    tables = []
    for table, keys in (("skill-plugin", SKILL_PLUGIN_KEYS), ("marketplace", MARKETPLACE_KEYS)):
        if table not in data:
            tables.append(None)
            continue
        value = data[table]
        if not isinstance(value, dict):
            raise ValueError("{}: {} must be a table".format(name, table))
        t_extra = set(value) - set(keys)
        if t_extra:
            raise ValueError("{}: unknown [{}] key(s): {}".format(name, table, ", ".join(sorted(t_extra))))
        for key in keys:
            _req_str(value, key, "{}: [{}]".format(name, table))
        if not ID_RE.fullmatch(value["name"]):
            raise ValueError("{}: [{}] name must match ^[a-z][a-z0-9-]*$ (kebab-case)".format(name, table))
        _check_reserved_name(value["name"], "[{}]".format(table), name)
        tables.append(value)
    skill, market = tables
    if skill is not None and skill["name"] == plugin["name"]:
        raise ValueError("{}: [skill-plugin] name must differ from the [plugin] name".format(name))
    if market is not None and skill is None:
        raise ValueError("{}: a [marketplace] table needs a [skill-plugin] table (the marketplace lists "
                         "exactly the skill plugin and the hooks plugin)".format(name))
    if skill is not None and market is None:
        raise ValueError("{}: a [skill-plugin] table needs a [marketplace] table (the hooks plugin's dependency "
                         "on the skill plugin resolves only through that marketplace)".format(name))
    return skill, market


def load_packaging(path):
    """(plugin, skill_plugin, marketplace) from the hooks manifest at path: the validated [plugin] table and the
    optional [skill-plugin] and [marketplace] tables (each None when absent). Raises ValueError or OSError like
    load_manifest, which the caller maps to exit 2."""
    plugin, _hooks = load_manifest(path)
    skill, market = _check_packaging(load_toml(path), plugin, path.name)
    return plugin, skill, market


def cross_check(hooks, corpus_ids, script_text, name):
    """The manifest's outward references, fail-closed: every cited corpus-id exists in the loaded
    corpus (the check_mappings no-orphan pattern), and every named handler is defined in the source
    script, so a rename can never silently orphan an enforcement control. A handler the dispatcher lists in
    NOTE_ONLY_PRETOOL_MODES must be a PreToolUse control with default "warn", since main() never fails it
    closed on an error path; a "block" default there would claim a posture the dispatcher does not take."""
    note_only = note_only_modes(script_text)
    for hook in hooks:
        where = "{}: [[hook]] {}".format(name, hook["id"])
        for rule in hook["rules"]:
            if rule not in corpus_ids:
                raise ValueError("{}: rules entry '{}' is not a corpus-id in .aiqt/core/rules/"
                                 .format(where, rule))
        if not re.search(r"^def {}\(".format(re.escape(hook["handler"])), script_text, re.M):
            raise ValueError("{}: handler '{}' is not defined in scripts/{}"
                             .format(where, hook["handler"], SCRIPT_NAME))
        if hook["handler"] in note_only and (hook["event"] != "PreToolUse" or hook["default"] != "warn"):
            raise ValueError("{}: handler '{}' is in the dispatcher's {}, so its control must be a PreToolUse "
                             "hook with default 'warn'".format(where, hook["handler"], NOTE_ONLY_NAME))


def note_only_modes(script_text):
    """The handler names the dispatcher binds to NOTE_ONLY_PRETOOL_MODES, as a frozenset (empty when the
    script never binds the name). Fail closed (ValueError) unless the name's only binding in the parsed script
    (_name_bindings) is one module-level assignment of a tuple of string literals, so a computed value, a
    second binding or a copy of the line inside a string never stands in for it."""
    try:
        tree = ast.parse(script_text)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        raise ValueError("scripts/{}: cannot parse the dispatcher to read {} ({}: {})"
                         .format(SCRIPT_NAME, NOTE_ONLY_NAME, type(exc).__name__, exc))
    bindings = _name_bindings(tree, NOTE_ONLY_NAME)
    if not bindings:
        return frozenset()
    found = [node for node in tree.body if isinstance(node, ast.Assign) and len(node.targets) == 1
             and isinstance(node.targets[0], ast.Name) and node.targets[0].id == NOTE_ONLY_NAME]
    if (len(found) != 1 or bindings != [found[0].lineno] or not isinstance(found[0].value, ast.Tuple)
            or not all(isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                       for elt in found[0].value.elts)):
        raise ValueError("scripts/{}: {} must be bound only by one module-level tuple of string literals, "
                         "found bindings on lines {}".format(SCRIPT_NAME, NOTE_ONLY_NAME, bindings))
    return frozenset(elt.value for elt in found[0].value.elts)


def _name_bindings(tree, name):
    """The line of every binding of `name` the parse shows, wherever it sits: an assignment target of any
    form (plain, augmented, annotated, walrus, for, with, a tuple or starred element), a del, an import, an
    except or match capture, a def or class, a parameter of a function or lambda of any kind (positional,
    positional-only, keyword-only, *args or **kwargs), which shadows the module's name inside it, a type
    parameter (a TypeVar, ParamSpec or TypeVarTuple of a def, class or type alias), and a global or
    nonlocal declaration, which lets a function rebind the module's name. A write the parse cannot see (a
    star import, globals() or setattr) is outside it."""
    lines = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            bound = node.id == name and not isinstance(node.ctx, ast.Load)
        elif isinstance(node, ast.alias):
            bound = (node.asname or node.name.partition(".")[0]) == name
        elif isinstance(node, ast.arg):
            bound = node.arg == name
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            bound = name in node.names
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar, ast.FunctionDef,
                               ast.AsyncFunctionDef, ast.ClassDef, ast.TypeVar, ast.ParamSpec,
                               ast.TypeVarTuple)):
            bound = node.name == name
        elif isinstance(node, ast.MatchMapping):
            bound = node.rest == name
        else:
            continue
        if bound:
            lines.append(node.lineno)
    return sorted(lines)


def check_deadline(script_text):
    """Fail closed (ValueError) unless the dispatcher derives its PreToolUse deadline from TIMEOUT: exactly
    one `HOOK_TIMEOUT_SECONDS = <int>` line equal to TIMEOUT, and exactly one `PRETOOL_BUDGET_SECONDS =
    HOOK_TIMEOUT_SECONDS - <margin>` line whose margin is at least DEADLINE_MIN_MARGIN and below TIMEOUT,
    so the budget is positive and the refusal is written before the platform's timeout. Each of those lines
    must also be its name's only binding in the parsed script (_name_bindings), so no later assignment of
    another form, and no copy of the line inside a string, stands in for it. Returns the margin as an exact
    Fraction of its decimal text (the range test above keeps its float comparison unchanged), for
    check_authored_timeouts."""
    timeouts = list(_HOOK_TIMEOUT_LINE_RE.finditer(script_text))
    margins = list(_PRETOOL_BUDGET_LINE_RE.finditer(script_text))
    if len(timeouts) != 1 or int(timeouts[0].group(1)) != TIMEOUT:
        raise ValueError("scripts/{}: expected one line 'HOOK_TIMEOUT_SECONDS = {}' mirroring the hooks.json "
                         "timeout, found {}".format(SCRIPT_NAME, TIMEOUT,
                                                    [m.group(1) for m in timeouts] or "none"))
    if len(margins) != 1:
        raise ValueError("scripts/{}: expected one line 'PRETOOL_BUDGET_SECONDS = HOOK_TIMEOUT_SECONDS - "
                         "<margin>', found {}".format(SCRIPT_NAME, len(margins)))
    margin = float(margins[0].group(1))
    if not DEADLINE_MIN_MARGIN <= margin < TIMEOUT:
        raise ValueError("scripts/{}: the PreToolUse budget margin {:g} must be at least {} and below the "
                         "{}-second timeout".format(SCRIPT_NAME, margin, DEADLINE_MIN_MARGIN, TIMEOUT))
    try:
        tree = ast.parse(script_text)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        raise ValueError("scripts/{}: cannot parse the dispatcher to check its deadline bindings ({}: {})"
                         .format(SCRIPT_NAME, type(exc).__name__, exc))
    for name, match in (("HOOK_TIMEOUT_SECONDS", timeouts[0]), ("PRETOOL_BUDGET_SECONDS", margins[0])):
        line = script_text.count("\n", 0, match.start()) + 1
        bindings = _name_bindings(tree, name)
        if bindings != [line]:
            raise ValueError("scripts/{}: {} must be bound only by its line {}, found bindings on lines {}"
                             .format(SCRIPT_NAME, name, line, bindings or "none"))
    return Fraction(margins[0].group(1))


def check_authored_timeouts(hooks, margin, name):
    """Fail closed (ValueError) when, with the on-failure-render switch on, a hook authors a timeout at or
    below the dispatcher's PreToolUse budget plus its margin. margin is the dispatcher's own margin as
    check_deadline returns it, so its budget is PRETOOL_BUDGET_SECONDS = HOOK_TIMEOUT_SECONDS - margin
    (HOOK_TIMEOUT_SECONDS equals TIMEOUT, which check_deadline enforces). An authored timeout at or below
    that budget plus the same margin is refused, so an accepted AUTHORED timeout leaves the hook more time
    past its budget than the slack the dispatcher's own deadline line reserves. budget + margin is
    HOOK_TIMEOUT_SECONDS by construction, so authoring the default itself is refused too, while a hook
    that authors no timeout is not checked and renders TIMEOUT, exactly the budget plus the margin: the
    guarantee covers authored timeouts only. Refusing a value above the budget but not above budget plus
    margin (9 or 10 seconds today) is a chosen stricter policy, not a mechanical need: today's 8-second
    budget is at least 1 second below those timeouts, no less than the DEADLINE_MIN_MARGIN slack
    check_deadline accepts for the default timeout, so a PreToolUse hook can still fail closed at the
    dispatcher's own deadline. The rule covers a
    hook of any event, default or stage, the stricter reading: with the switch on every launcher renders
    its configured timeout (the authored value where one is authored), and a hook stopped by the platform
    loses any decision it has not yet written. The arithmetic is exact
    (Fraction), so no float rounding can move the boundary. The caller runs this only with the switch on;
    while it is off no authored timeout renders, and only load_manifest's TIMEOUT_MIN to TIMEOUT_MAX
    range applies."""
    budget = TIMEOUT - margin
    limit = budget + margin
    minimum = math.floor(limit) + 1
    for hook in hooks:
        if "timeout" in hook and hook["timeout"] <= limit:
            raise ValueError("{}: [[hook]] {}: timeout {} is at or below the dispatcher's PreToolUse budget "
                             "of {:g} seconds plus its {:g}-second margin ({:g} seconds); with "
                             "on-failure-render on, the minimum authored timeout is {}".format(
                                 name, hook["id"], hook["timeout"], float(budget), float(margin),
                                 float(limit), minimum))


def render_hooks_json(hooks, on_failure_render=False):
    """The plugin hooks.json, deterministic: events in KNOWN_EVENTS order, entries sorted by id,
    json.dumps(indent=2) plus a trailing newline. Shape per the doc-confirmed plugin schema:
    {description, hooks: {<Event>: [{matcher?, hooks: [{type, command, args, timeout}]}]}}; the command
    is python3 with the script path and handler as args (no shell string, so nothing is shell-quoted);
    matcher is omitted for non-tool events. Every launcher runs isolated: args[0] is "-I" (Python's
    isolated mode), placed before the script path, so a file written beside the dispatcher cannot
    shadow a standard-library import and silently neuter the hook. The generator asserts this invariant
    in its --self-test, and the check_python_launcher_isolation gate re-checks the rendered surface.
    With on_failure_render false (the default, and this repository's current [plugin] setting) the
    output is byte-identical to the pre-switch render: every launcher carries the default TIMEOUT and
    no onFailure key, whatever a hook authors. With it true, each launcher carries its configured
    timeout, and exactly the enforce-stage PreToolUse hooks whose default is "block" also carry
    "onFailure": "block" (never a warn hook, never any other event). This function renders what it is
    given; build_desired runs check_authored_timeouts first, so the generator never renders an authored
    timeout at or below the dispatcher's budget plus its margin (a hook that authors none renders
    TIMEOUT, which equals that sum). A control with registration "opt-in" is never rendered here: the
    adopter registers it, so an adopter who has not turned it on starts no process for it."""
    events = {}
    for hook in sorted(hooks, key=lambda h: (KNOWN_EVENTS.index(h["event"]), h["id"])):
        if hook.get("registration", "plugin") == "opt-in":
            continue
        entry = {}
        if "matcher" in hook:
            entry["matcher"] = hook["matcher"]
        launcher = {"type": "command",
                    "command": "python3",
                    "args": ["-I", SCRIPT_PLUGIN_PATH, hook["handler"]],
                    "timeout": TIMEOUT}
        if on_failure_render:
            launcher["timeout"] = hook.get("timeout", TIMEOUT)
            if (hook["event"] in ONFAILURE_EVENTS and hook["default"] == "block"
                    and hook.get("stage", "enforce") == "enforce"):
                launcher["onFailure"] = "block"
        entry["hooks"] = [launcher]
        events.setdefault(hook["event"], []).append(entry)
    obj = {"description": "AIQT Guardrails mechanical-enforcement hooks, generated from "
                          ".aiqt/core/hooks/manifest.toml by tools/gen_hooks.py; do not hand-edit.",
           "hooks": events}
    return json.dumps(obj, indent=2) + "\n"


def render_plugin_json(plugin, depends=()):
    """The hooks plugin's plugin.json. With depends (the skill plugin's name, when the manifest carries a
    [skill-plugin] table, in every tree; build_desired decides) it also declares that dependency
    under DEPENDENCIES_KEY, as a list of plugin names; without it the bytes are the pre-dependency render. Every
    render carries the STANDARD_PLUGIN_FIELDS, repository and license included, in that order."""
    obj = {"name": plugin["name"],
           "version": plugin["version"],
           "description": plugin["description"],
           "author": {"name": plugin["author-name"], "email": plugin["author-email"]},
           "homepage": plugin["homepage"],
           "repository": plugin["repository"],
           "license": plugin["license"]}
    if depends:
        obj[DEPENDENCIES_KEY] = list(depends)
    return json.dumps(obj, indent=2) + "\n"


def render_skill_plugin_json(plugin, skill):
    """The skill plugin's plugin.json: the [skill-plugin] name and description, with the [plugin] version,
    author, homepage, repository and license, so both plugins carry one version (check_plugin_version covers
    both) and the STANDARD_PLUGIN_FIELDS. No hooks key and no dependency: the only hooks the skill plugin registers
    are its core carrier's, from its default hooks/hooks.json (render_skill_hooks_json)."""
    obj = {"name": skill["name"],
           "version": plugin["version"],
           "description": skill["description"],
           "author": {"name": plugin["author-name"], "email": plugin["author-email"]},
           "homepage": plugin["homepage"],
           "repository": plugin["repository"],
           "license": plugin["license"]}
    return json.dumps(obj, indent=2) + "\n"


def render_skill_hooks_json(core_sha256):
    """The skill plugin's hooks/hooks.json, the core carrier's registration, deterministic: one entry per
    CORE_EVENTS event, none with a matcher (so SessionStart fires on every source), each with exactly one
    launcher in the render_hooks_json form: python3 with "-I" first, the script by its plugin path, the mode and
    core_sha256, and the default TIMEOUT. No onFailure key: the carrier never blocks."""
    events = {}
    for event, mode in CORE_EVENTS:
        events[event] = [{"hooks": [{"type": "command",
                                     "command": "python3",
                                     "args": ["-I", "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/" + CORE_SCRIPT_NAME,
                                              mode, core_sha256],
                                     "timeout": TIMEOUT}]}]
    obj = {"description": "AIQT Guardrails always-on core of the aiqt plugin: one script that reads "
                          "hooks/core/aiqt-core.md and prints it as context. Generated by tools/gen_hooks.py; "
                          "do not hand-edit.",
           "hooks": events}
    return json.dumps(obj, indent=2) + "\n"


def core_carrier_files(root, plugin):
    """{rel: text} of the three core carrier files for the tree at root: the text (gen_skill.core_text, with the
    [plugin] version), the script copied from its source with LF line ends (an empty, blank or absent source
    fails closed), and hooks.json carrying the text's sha256. Raises ValueError or OSError (exit 2 in run())."""
    text = core_text(root, plugin["version"])
    script = root.joinpath(*CORE_SCRIPT_SRC_PARTS).read_text(encoding="utf-8")
    if not script.strip():
        raise ValueError("{} is empty or blank".format("/".join(CORE_SCRIPT_SRC_PARTS)))
    script = script.replace("\r\n", "\n").replace("\r", "\n")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return {SKILL_CORE_TEXT_REL: text, SKILL_CORE_SCRIPT_REL: script,
            SKILL_HOOKS_JSON_REL: render_skill_hooks_json(digest)}


def render_marketplace_json(plugin, skill, market):
    """The repository's .claude-plugin/marketplace.json (adapted from #1114 to the two-plugin layout),
    deterministic: the marketplace name, the owner from the [plugin] author, and exactly two plugin entries,
    the skill plugin and then the hooks plugin, each with its name, its plugin root's path relative to the
    repository root as the source, its description and the one plugin version. No branch, tag, ref or commit
    is ever rendered."""
    entries = []
    for name, root_rel, description in ((skill["name"], SKILL_PLUGIN_ROOT_REL, skill["description"]),
                                        (plugin["name"], PLUGIN_ROOT_REL, plugin["description"])):
        entries.append({"name": name, "source": "./" + root_rel, "description": description,
                        "version": plugin["version"]})
    obj = {"name": market["name"],
           "owner": {"name": plugin["author-name"], "email": plugin["author-email"]},
           "plugins": entries}
    return json.dumps(obj, indent=2) + "\n"


def packaging_problems(desired, skill_name):
    """Every way the rendered packaging in desired ({rel: content}, run()'s desired set) breaks the ruled
    two-plugin layout, as a list of messages (empty when it holds). Checked: the marketplace lists exactly two
    plugin identities, the skill plugin and the hooks plugin, each once; each entry's source is a "./" path
    relative to the repository root that resolves to a plugin root whose .claude-plugin/plugin.json this run
    renders, with the entry's name; the hooks plugin's DEPENDENCIES_KEY is exactly [skill_name] and that name
    is a marketplace entry; the skill plugin's plugin.json carries no hooks key and no desired path lies under
    its hooks/ directory but the core carrier's (SKILL_CORE_RELS). From the fleet distribution standard of 2026-11-15: the marketplace is named as the
    skill plugin, the project name (section 1; aiqt here), and each of the two plugin manifests carries every
    STANDARD_PLUGIN_FIELDS member as a non-empty value (section 2). A JSON document that does not parse is itself
    a problem."""
    problems = []
    try:
        market = json.loads(desired[MARKETPLACE_JSON_REL])
        entries = market["plugins"]
        names = [entry["name"] for entry in entries]
        market_name = market["name"]
    except (KeyError, TypeError, ValueError) as exc:
        return ["{}: not a readable marketplace ({!r})".format(MARKETPLACE_JSON_REL, exc)]
    if market_name != skill_name:
        problems.append("{}: the marketplace name {!r} must be the project name, the skill plugin's {!r}".format(
            MARKETPLACE_JSON_REL, market_name, skill_name))
    for rel in (SKILL_PLUGIN_JSON_REL, PLUGIN_JSON_REL):
        try:
            doc = json.loads(desired[rel])
        except (KeyError, TypeError, ValueError):
            continue  # an unreadable manifest is named below
        missing = [field for field in STANDARD_PLUGIN_FIELDS
                   if not isinstance(doc, dict) or doc.get(field) in (None, "", {}, [])]
        if missing:
            problems.append("{}: the plugin manifest lacks the standard field(s) {}".format(
                rel, ", ".join(missing)))
    hooks_name = None
    try:
        hooks_doc = json.loads(desired[PLUGIN_JSON_REL])
        hooks_name = hooks_doc.get("name")
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        problems.append("{}: not a readable plugin manifest ({!r})".format(PLUGIN_JSON_REL, exc))
        hooks_doc = {}
    expected = sorted({n for n in (skill_name, hooks_name) if isinstance(n, str)})
    if len(expected) != 2 or sorted(str(n) for n in names) != expected:
        problems.append("{}: expected exactly the two plugins {!r}, got {!r}".format(
            MARKETPLACE_JSON_REL, expected, names))
    for entry in entries:
        source = entry.get("source") if isinstance(entry, dict) else None
        if not isinstance(source, str) or not source.startswith("./") or ".." in source.split("/"):
            problems.append("{}: plugin {!r} source {!r} is not a ./ path inside the repository".format(
                MARKETPLACE_JSON_REL, entry.get("name") if isinstance(entry, dict) else entry, source))
            continue
        manifest_rel = source[2:].rstrip("/") + "/.claude-plugin/plugin.json"
        try:
            target_name = json.loads(desired[manifest_rel]).get("name")
        except (KeyError, TypeError, ValueError, AttributeError):
            problems.append("{}: plugin {!r} source {!r} does not resolve to a plugin root this generator "
                            "renders ({} is not rendered)".format(MARKETPLACE_JSON_REL, entry.get("name"),
                                                                    source, manifest_rel))
            continue
        if target_name != entry.get("name"):
            problems.append("{}: plugin {!r} source {!r} resolves to the plugin {!r}".format(
                MARKETPLACE_JSON_REL, entry.get("name"), source, target_name))
    depends = hooks_doc.get(DEPENDENCIES_KEY) if isinstance(hooks_doc, dict) else None
    if depends != [skill_name] or skill_name not in names:
        problems.append("{}: the {} {!r} must be exactly [{!r}], a plugin the marketplace lists".format(
            PLUGIN_JSON_REL, DEPENDENCIES_KEY, depends, skill_name))
    try:
        skill_doc = json.loads(desired[SKILL_PLUGIN_JSON_REL])
    except (KeyError, TypeError, ValueError) as exc:
        problems.append("{}: not a readable plugin manifest ({!r})".format(SKILL_PLUGIN_JSON_REL, exc))
        skill_doc = {}
    if not isinstance(skill_doc, dict) or "hooks" in skill_doc:
        problems.append("{}: the skill plugin's manifest must carry no hooks key".format(SKILL_PLUGIN_JSON_REL))
    hooks_prefix = SKILL_PLUGIN_ROOT_REL + "/hooks/"
    for rel in sorted(desired):
        if rel.startswith(hooks_prefix) and rel not in SKILL_CORE_RELS:
            problems.append("{}: the skill plugin may render only its core carrier ({}), but {} is rendered".format(
                SKILL_PLUGIN_ROOT_REL, ", ".join(SKILL_CORE_RELS), rel))
    return problems


def version_alignment_problems(desired, pack_version, source=PACK_VERSION_REL):
    """Every way the rendered packaging in desired breaks the unified version (packaging change 6, checks N1 and
    N2), as a list of messages (empty when it holds). Judged on what this run renders, like packaging_problems, so
    a renderer that stops carrying the one [plugin] version into a file is caught even when the hooks plugin's
    source version (check_plugin_version) is right. N1: the skill plugin's plugin.json version equals the pack
    version from PACK_ALIGN_FIRST_VERSION on (gen_skill.pack_alignment_problem, the same release-time rule as the
    chat skill and the hooks plugin: a development pack version X.Y.Z-dev is not judged). N2: every marketplace
    entry that carries a version equals the version of the plugin.json its "./" source resolves to, in every tree
    state (a consistency of two rendered files, not a pack alignment), and from PACK_ALIGN_FIRST_VERSION on equals
    the pack version (the same release-time rule). An entry with no version is not judged; an entry whose source
    resolves to no rendered plugin.json is named by packaging_problems, and here too. pack_version None raises
    ValueError (pack_alignment_problem: the rule cannot be evaluated), so the caller passes the version
    resolve_pack_version read in the authoring tree, the one tree that renders these files."""
    problems = []
    try:
        skill_version = json.loads(desired[SKILL_PLUGIN_JSON_REL])["version"]
    except (KeyError, TypeError, ValueError) as exc:
        problems.append("{}: no readable plugin version ({!r})".format(SKILL_PLUGIN_JSON_REL, exc))
    else:
        problem = pack_alignment_problem("skill plugin", skill_version, pack_version, source=source)
        if problem is not None:
            problems.append("{}: {}".format(SKILL_PLUGIN_JSON_REL, problem))
    try:
        entries = json.loads(desired[MARKETPLACE_JSON_REL])["plugins"]
        if not isinstance(entries, list):
            raise TypeError("plugins is not a list")
    except (KeyError, TypeError, ValueError) as exc:
        problems.append("{}: no readable plugin entries ({!r})".format(MARKETPLACE_JSON_REL, exc))
        return problems
    for entry in entries:
        if not isinstance(entry, dict) or "version" not in entry:
            continue
        name, version, entry_source = entry.get("name"), entry["version"], entry.get("source")
        try:
            manifest_rel = entry_source[2:].rstrip("/") + "/.claude-plugin/plugin.json"
            if not entry_source.startswith("./"):
                raise ValueError("not a ./ source")
            target_version = json.loads(desired[manifest_rel])["version"]
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            problems.append("{}: plugin {!r} version {!r} cannot be compared: its source {!r} resolves to no "
                            "rendered plugin version ({!r})".format(MARKETPLACE_JSON_REL, name, version,
                                                                    entry_source, exc))
            continue
        if version != target_version:
            problems.append("{}: plugin {!r} version {!r} differs from its {} version {!r}".format(
                MARKETPLACE_JSON_REL, name, version, manifest_rel, target_version))
        problem = pack_alignment_problem("marketplace entry {!r}".format(name), version, pack_version,
                                         source=source)
        if problem is not None:
            problems.append("{}: {}".format(MARKETPLACE_JSON_REL, problem))
    return problems


def render_project_settings(hooks, ids=PROJECT_HOOK_IDS):
    """The repository-local .claude/settings.json, deterministic and generated whole: the controls named in
    ids, in the render_hooks_json order (events in KNOWN_EVENTS order, entries sorted by id), each with its
    matcher COPIED from the manifest so the project wiring cannot drift from the declared scope. The
    settings form carries a shell-string command, not command + args, so the launcher is spelled
    `python3 -I <script> <handler>` (isolated, as check_python_launcher_isolation requires). Raises
    ValueError when an id names no manifest control, so a renamed control fails closed (exit 2) instead of
    silently dropping the project wiring. This render is OUTSIDE the [plugin] on-failure-render switch:
    every launcher carries the default TIMEOUT and never an onFailure key, whatever the switch or an
    authored per-hook timeout says (both apply only to the plugin hooks.json render)."""
    known = {hook["id"]: hook for hook in hooks}
    missing = [hid for hid in ids if hid not in known]
    if missing:
        raise ValueError("{}: project hook id(s) not in the manifest: {}".format(
            PROJECT_SETTINGS_REL, ", ".join(missing)))
    events = {}
    for hook in sorted((known[hid] for hid in ids),
                       key=lambda h: (KNOWN_EVENTS.index(h["event"]), h["id"])):
        entry = {}
        if "matcher" in hook:
            entry["matcher"] = hook["matcher"]
        entry["hooks"] = [{"type": "command",
                           "command": "python3 -I {} {}".format(PROJECT_SCRIPT_PATH, hook["handler"]),
                           "timeout": TIMEOUT}]
        events.setdefault(hook["event"], []).append(entry)
    return json.dumps({"hooks": events}, indent=2) + "\n"


def authoring_tree(root):
    """True when root is the pack authoring repository: AUTHORING_MARKER_REL is a regular file of at most
    AUTHORING_MARKER_MAX_BYTES holding exactly AUTHORING_MARKER (format-version the integer 1, never the bool
    true). False when it is absent (an adopter tree). Raises ValueError on a marker that is present but is not
    a regular file (a symlink is not followed; a directory, FIFO, ...; lstat is probed before the open, so a
    stationary FIFO never blocks), is over the bound, is not UTF-8 TOML, or holds anything else, and OSError on
    an unreadable path; the caller maps both to exit 2. The bound and every refusal match gensrc_guard
    (_gensrc_authoring_marker), so the two never disagree on which tree is the authoring tree."""
    path = root / AUTHORING_MARKER_REL
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("{}: the authoring marker must be a regular file".format(AUTHORING_MARKER_REL))
    with open(path, "rb") as handle:
        raw = handle.read(AUTHORING_MARKER_MAX_BYTES + 1)
    if len(raw) > AUTHORING_MARKER_MAX_BYTES:
        raise ValueError("{}: the authoring marker exceeds the {}-byte bound".format(
            AUTHORING_MARKER_REL, AUTHORING_MARKER_MAX_BYTES))
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except ValueError as exc:  # UnicodeDecodeError, TOMLDecodeError and an oversized integer
        raise ValueError("{}: the authoring marker is not readable UTF-8 TOML ({})".format(
            AUTHORING_MARKER_REL, exc)) from exc
    except (RecursionError, MemoryError) as exc:
        raise ValueError("{}: the authoring marker nests too deeply to parse ({})".format(
            AUTHORING_MARKER_REL, exc)) from exc
    # type() as well as equality: the TOML bool true == 1 in Python, and gensrc_guard (which honours an
    # authoring-scoped registry entry on this same marker) reads exactly the integer.
    if data != AUTHORING_MARKER or type(data.get("format-version")) is not int:
        raise ValueError("{}: the authoring marker must hold exactly {!r}".format(
            AUTHORING_MARKER_REL, AUTHORING_MARKER))
    return True


def check_plugin_version(root, plugin, name):
    """Fail closed (ValueError) when the [plugin] version differs from the pack version from
    PACK_ALIGN_FIRST_VERSION on (gen_skill.pack_alignment_problem, the same rule and first version as the chat
    skill). The rule is a release-time rule of the authoring repository: gen_skill.resolve_pack_version, the one
    reader both generators share, applies it only in the authoring tree (authoring_tree), where the root VERSION
    is the pack version; an adopter tree is not re-checked (None: its own root VERSION and its installed
    .aiqt/manifest.toml are never read for the rule). In the authoring tree an absent VERSION cannot be evaluated
    (exit 2), so deleting VERSION never turns the rule off, and a symlinked, hard-linked, non-regular, oversized
    or malformed VERSION is exit 2 too. Deleting the marker does not turn it off where the git index tracks the
    marker (exit 2, gen_skill.authoring_marker_tracked); outside a git work tree, or with the marker also
    untracked, a deleted marker reads as an adopter tree (the residual resolve_pack_version discloses). The
    comparison is against the SOURCE value, before render_plugin_json, so a plugin.json that faithfully mirrors
    a wrong manifest version still fails --check. Below the first version the plugin stays independently
    versioned (0.5.0 under pack 1.0.5 builds). Between release cuts the authoring VERSION is the planned next
    version with the fixed development suffix (X.Y.Z-dev, which gen_skill.parse_pack_version admits and no
    other suffix): the release-time rule does not judge it, so the plugin stays independently versioned on main,
    and the rule re-arms when the cut makes VERSION a bare X.Y.Z. The [plugin] version, and so plugin.json, stays
    a bare MAJOR.MINOR.PATCH (load_manifest)."""
    resolved = resolve_pack_version(root)
    if resolved is None:
        return
    problem = pack_alignment_problem("hooks plugin", plugin["version"], resolved[0], source=resolved[1])
    if problem is not None:
        raise ValueError("{}: [plugin] {}; set [plugin] version in .aiqt/core/hooks/manifest.toml and "
                         "regenerate".format(name, problem))


def licence_copies(root):
    """The licence copies for the authoring tree at root: {rel: bytes}, each LICENCE_FILES member read as
    bytes from the repository root and keyed under every LICENCE_HOMES directory. Raises ValueError on a
    source that is absent or is not a regular file (lstat first, so a symlink is never followed and a FIFO
    never blocks; the open is O_NOFOLLOW and re-checked with fstat), and OSError on an unreadable one; the
    caller maps both to exit 2."""
    out = {}
    for name in LICENCE_FILES:
        path = root / name
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            raise ValueError("{}: the licence source is absent; the vendored copies cannot be "
                             "generated (cannot evaluate)".format(name)) from None
        if not stat.S_ISREG(st.st_mode):
            raise ValueError("{}: the licence source must be a regular file (a symlink is not "
                             "followed)".format(name))
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with open(fd, "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise ValueError("{}: the licence source must be a regular file".format(name))
            data = handle.read()
        for home in LICENCE_HOMES:
            out[home + "/" + name] = data
    return out


def build_desired(root, src_dir):
    """The desired generated surface for an install rooted at root: {rel: content}. Raises ValueError
    or OSError on any malformed or unreadable input (the caller maps both to exit 2). Parameterized
    on root so conformance.py can reuse it under --root (the C5 check) without calling main(). From pack
    PACK_ALIGN_FIRST_VERSION on, the [plugin] version must equal the pack version (check_plugin_version): the
    root VERSION, in the authoring tree only; an adopter's install is not re-checked. The hooks plugin.json
    declares the dependency on the [skill-plugin] whenever the manifest carries that table, in the authoring tree
    and an adopter tree alike: the hooks plugin carries no copy of the skill, so the dependency is how its user
    gets one."""
    manifest_path = src_dir / "manifest.toml"
    script_src = src_dir / "scripts" / SCRIPT_NAME
    if not _exists(manifest_path):
        raise ValueError("{} exists but holds no manifest.toml".format(src_dir))
    plugin, hooks = load_manifest(manifest_path)
    _plugin, skill, _market = load_packaging(manifest_path)
    check_plugin_version(root, plugin, manifest_path.name)
    rules_dir = root / ".aiqt" / "core" / "rules"
    # dir_or_absent (not is_dir): a corpus that is there but cannot be read as a directory (a
    # regular file, or a symlink that is dangling, whose target is not a directory or resolves outside the
    # root) is never read; a symlink to a directory inside the root is read.
    # dir_present, bound beneath root, then judges every component above it the same way.
    _present, problem = dir_or_absent(rules_dir, root)
    if problem is not None:
        raise ValueError("cannot validate manifest rules ids: {} {} (cannot evaluate)".format(rules_dir, problem))
    if not dir_present(rules_dir, root=root):
        raise ValueError("cannot validate manifest rules ids: no {} to load".format(rules_dir))
    corpus_ids = {str(fm["corpus-id"]) for _src, fm, _rel in load_corpus(rules_dir)}
    script_text = script_src.read_text(encoding="utf-8")  # FileNotFoundError -> OSError, fail-closed
    if not script_text.strip():
        raise ValueError("{} is empty".format(script_src))
    cross_check(hooks, corpus_ids, script_text, manifest_path.name)
    margin = check_deadline(script_text)
    if plugin.get("on-failure-render", False):
        check_authored_timeouts(hooks, margin, manifest_path.name)
    return {HOOKS_JSON_REL: render_hooks_json(hooks, plugin.get("on-failure-render", False)),
            SCRIPT_REL: script_text,
            PLUGIN_JSON_REL: render_plugin_json(plugin, (skill["name"],) if skill is not None else ())}


def skill_hooks_strays(root, skill_hooks_dir, desired):
    """The sorted repository-relative paths under the skill plugin's hooks/ directory that are not the core
    carrier as rendered in desired: the directory itself when it is a symlink or not a directory, or when desired
    holds no carrier file at all (so an existing hooks/ directory, an empty one included, is refused as main
    refused it); every subdirectory that is a symlink or holds no desired carrier file (an empty one included);
    every file entry that is not a SKILL_CORE_RELS member in desired, or is not a regular file (a symlink, a
    FIFO, a socket or a device). Where a carrier is rendered, an empty hooks/ directory, or one that lacks some
    carrier files, is no stray: run() writes the missing files. It reads names and lstat results only, never a
    file's contents. An unlistable directory raises OSError (exit 2 in run())."""
    rel_dir = skill_hooks_dir.relative_to(root).as_posix()
    if not stat.S_ISDIR(os.lstat(skill_hooks_dir).st_mode):
        return [rel_dir]
    carrier = {rel for rel in desired if rel in SKILL_CORE_RELS}
    strays = [] if carrier else [rel_dir]

    def _raise(exc):
        raise exc
    for dirpath, dirnames, filenames in os.walk(skill_hooks_dir, onerror=_raise):
        for dn in sorted(dirnames):
            d = Path(dirpath) / dn
            drel = d.relative_to(root).as_posix()
            if stat.S_ISLNK(os.lstat(d).st_mode) or not any(rel.startswith(drel + "/") for rel in carrier):
                strays.append(drel)
        for fn in sorted(filenames):
            f = Path(dirpath) / fn
            rel = f.relative_to(root).as_posix()
            if rel not in carrier or not stat.S_ISREG(os.lstat(f).st_mode):
                strays.append(rel)
    return sorted(strays)


def run(root, check, project_ids=PROJECT_HOOK_IDS):
    """Reconcile the generated plugin surface under root; the gen_cursor.py reconcile idiom. With the hooks
    source present AND root the authoring tree (authoring_tree), the repository-local PROJECT_SETTINGS_REL
    registering project_ids is reconciled too, outside build_desired() so conformance.py C5 never requires
    it of an adopter. In any other tree it is not in the desired set, so it is never written or compared,
    and it is never pruned: .claude/ is not a reserved subtree. The self-test's synthetic manifests carry
    no project control, so its plugin-surface cases pass project_ids=(). In the authoring tree the licence
    copies (licence_copies) are reconciled too, whatever project_ids holds, compared and written as bytes; in
    any other tree they are never written, compared or deleted. The same holds for the skill plugin's manifest,
    the marketplace file and the three core carrier files (SKILL_CORE_RELS), each rendered only where the hooks
    manifest carries its table and, for the carrier, the tree holds the skill source."""
    src_dir = root / ".aiqt" / "core" / "hooks"
    desired = {}
    authoring = False
    skill = None
    pack = None
    try:
        # dir_or_absent (not is_dir) inside the try: an unreadable .aiqt/ parent, or a source path that
        # is there but cannot be read as a directory, must fail closed as exit 2, not read as an absent
        # manifest (which would prune the whole surface as orphans). A symlink to a directory inside the
        # root is read.
        # Then dir_present, bound beneath root, judges every component above it the same way, so
        # a .aiqt that is dangling, not a directory or a symlink resolving outside the root fails
        # closed too, never read as an absent manifest.
        _present, problem = dir_or_absent(src_dir, root)
        if problem is not None:
            print(_shown("error: {} {} (cannot evaluate)".format(src_dir, problem)))
            return 2
        # The authoring test does not depend on the hooks source: with the source directory removed from the
        # authoring tree, the skill plugin manifest and the marketplace file it rendered are still reconciled
        # below as orphans: named under --check, and pruned by a write run once the skill plugin's hooks/ folder
        # is gone (until then that run is refused below, exit 2).
        authoring = authoring_tree(root)
        if dir_present(src_dir, root=root):
            desired = build_desired(root, src_dir)
            if authoring:
                if project_ids:
                    _plugin, hooks = load_manifest(src_dir / "manifest.toml")
                    desired[PROJECT_SETTINGS_REL] = render_project_settings(hooks, project_ids)
                desired.update(licence_copies(root))
                # A declared [bridge] table is refused in the authoring tree whether or not the manifest carries the
                # packaging tables: without a [marketplace] no repository marketplace lists the bridge plugins either,
                # so the builder's preflight could not pass (case 40c).
                refusal = bridge_render_refusal(src_dir / "manifest.toml")
                if refusal is not None:
                    raise ValueError(refusal)
                # The skill plugin manifest and the marketplace, in the authoring tree only and only when the
                # manifest carries their tables (load_packaging: a [marketplace] needs a [skill-plugin]).
                plugin, skill, market = load_packaging(src_dir / "manifest.toml")
                if skill is not None:
                    desired[SKILL_PLUGIN_JSON_REL] = render_skill_plugin_json(plugin, skill)
                    # The core carrier, where the tree holds the skill source it is drawn from (the authoring
                    # repository does; a tree without it renders none, and any file under the skill plugin's
                    # hooks/ is then refused below). gen_skill --check fails closed on an absent skill source.
                    # _lstat_present: only absence reads as absent; an unreadable parent is exit 2 (case 41j).
                    if _lstat_present(root.joinpath(*SKILL_SRC_PARTS)):
                        desired.update(core_carrier_files(root, plugin))
                if market is not None:
                    desired[MARKETPLACE_JSON_REL] = render_marketplace_json(plugin, skill, market)
                    # The pack version the unified-version checks (version_alignment_problems) compare with,
                    # read by the one reader both generators share; an unreadable VERSION is exit 2 here.
                    pack = resolve_pack_version(root)
    except (ValueError, OSError) as exc:
        print(_shown("error: {}".format(exc)))
        return 2
    # The ruled two-plugin layout, judged on what this run renders (packaging_problems), before anything is
    # written: a rendered marketplace that breaks it fails closed (exit 2) in both modes, whatever the disk holds.
    if MARKETPLACE_JSON_REL in desired:
        problems = packaging_problems(desired, skill["name"])
        if problems:
            print(_shown("error: the two-plugin layout does not hold: " + "; ".join(problems)))
            return 2
        # The unified version (checks N1 and N2), judged the same way: exit 2 in both modes, nothing written.
        try:
            if pack is None:
                raise ValueError("the pack version for the unified-version checks was not read; fail-closed")
            problems = version_alignment_problems(desired, pack[0], pack[1])
        except ValueError as exc:
            print(_shown("error: {}".format(exc)))
            return 2
        if problems:
            print(_shown("error: the unified version does not hold: " + "; ".join(problems)))
            return 2
    # Reconcile even when src_dir is absent (desired empty) so orphaned generated files are never
    # concealed. Fail-closed throughout: an unreadable target (_leaf_exists / read_bytes), an unreadable
    # plugin hooks/ dir at any depth (os.walk(onerror=raise), never rglob, which silently skips an
    # unlistable subdir) or a symlinked directory under hooks/ becomes a clean exit 2, not a traceback or a
    # concealed orphan.
    drift = []

    def _raise(exc):
        raise exc
    try:
        # dir_chain_or_absent (not is_dir, dir_present or dir_or_absent), before the first read, write or delete:
        # the plugin root, its reserved hooks/ subtree and the directory holding each target (hooks/scripts/,
        # .claude-plugin/ whether or not plugin.json is desired, and .claude/ for the project settings) are judged
        # at every component under the root, so one at any depth that is there but cannot be read as a directory
        # (a regular file, or a symlink that is dangling, whose target is not a directory or resolves outside the
        # root) is exit 2 with nothing written or deleted, never followed out of the repository, and an unreadable
        # parent raises (exit 2 below), never skipping the orphan scan. A symlink to a directory inside the root is
        # read here; below hooks/ (hooks/scripts/ included) the orphan scan then refuses it (exit 2, case 38p),
        # whether or not a target lies beneath it. A directory absent here can only be created below, holding
        # desired files alone. The orphan scan deletes only in the directories os.walk enters below the probed
        # hooks/, and every directory entry it lists is a real directory, a symlink one being refused first.
        hooks_dir = root.joinpath(*HOOKS_SUBTREE_PARTS)
        plugin_json = root / PLUGIN_JSON_REL
        # In the authoring tree the skill plugin manifest and the marketplace file are reconciled (rendered or,
        # once undeclared, pruned as orphans), so their directories are judged too, with the skill plugin's
        # hooks/ directory, which may hold only the core carrier files this run renders (SKILL_CORE_RELS).
        authored = ((root / SKILL_PLUGIN_JSON_REL, root / MARKETPLACE_JSON_REL) if authoring else ())
        skill_hooks_dir = root.joinpath(*SKILL_PLUGIN_ROOT_PARTS, "hooks")
        probed = {}
        for path in (root.joinpath(*PLUGIN_ROOT_PARTS), hooks_dir, plugin_json.parent,
                     *(p.parent for p in authored), *((skill_hooks_dir,) if authoring else ()),
                     *sorted({(root / rel).parent for rel in desired})):
            probed[path], problem = dir_chain_or_absent(path, root)
            if problem is not None:
                print(_shown("error: {} {} (cannot evaluate)".format(path, problem)))
                return 2
        # The skill plugin's hooks/ directory may hold the core carrier files this run renders (SKILL_CORE_RELS,
        # each in desired) and the two directories they sit in, and nothing else: any other file, any other or
        # empty directory, a symlink in place of the directory, of a subdirectory or of a file, and a file that is
        # not regular register or could register hooks the ruled layout does not allow. With no carrier rendered
        # (no [skill-plugin] table, or no skill source in the tree) the directory itself, even empty, and every
        # entry in it are such strays. This generator never deletes a stray, so it is named in both modes: under
        # --check as drift (exit 1), unless the target pass below refuses a carrier path first (a symlink or a
        # non-regular entry in place of a carrier file, exit 2); in a normal run as a refusal (exit 2) before any
        # write or delete. The probe above has already refused a hooks/ path it cannot judge, so
        # _lstat_present here sees only absence or presence.
        if authoring and (probed[skill_hooks_dir] or _lstat_present(skill_hooks_dir)):
            strays = skill_hooks_strays(root, skill_hooks_dir, desired)
            if strays:
                msg = ("{}/hooks: not part of the skill plugin's core carrier ({}); remove it (git rm if "
                       "tracked)".format(SKILL_PLUGIN_ROOT_REL, ", ".join(strays)))
                if not check:
                    print(_shown("error: " + msg))
                    return 2
                drift.append(msg)
        # Every target and every orphan candidate is judged here, before the first write or delete. A target is
        # read: a leaf symlink, a leaf that is not a regular file, a target that cannot be read and a non-UTF-8 str
        # target are refused. An orphan candidate is judged by lstat alone and never read: a leaf symlink, a leaf
        # that is not a regular file, an unlistable hooks/ subdirectory and a symlinked directory under hooks/ are
        # refused, while a regular orphan whose contents this user cannot read is still drift and, in a write run,
        # is deleted when its directory permits. Each refusal is exit 2 with every target keeping its bytes (in the
        # target pass, cases 38j and 38o; in the orphan scan, cases 38k, 38l, 38o and 38p), never a refusal after
        # earlier targets were rewritten. The writes and deletes below act only on what this pass found.
        writes = []
        for rel, content in sorted(desired.items()):
            target = root / rel
            # Every target is compared and written as bytes: a bytes value (a licence copy) as itself, a str
            # value as its UTF-8 encoding. No newline translation on read or write, so a CRLF or lone CR on
            # disk is drift (self-test case 38i) and a write on any platform puts down exactly the LF render.
            # A str target that is not valid UTF-8 still fails closed (exit 2, the UnicodeDecodeError below).
            data = content if isinstance(content, bytes) else content.encode("utf-8")
            current = target.read_bytes() if _leaf_exists(target) else None
            if current is not None and not isinstance(content, bytes):
                current.decode("utf-8")
            if current != data:
                drift.append(rel)
                writes.append((target, data))
        # Orphan scan, scoped to the RESERVED plugin hooks/ subtree (100% generated) plus the one
        # managed .claude-plugin/plugin.json and, in the authoring tree, the skill plugin manifest and the
        # marketplace file; this scan walks no other directory, and nothing else is ever deleted. The writes below
        # only create desired files, so walking before them finds the same orphans.
        deletes = []
        orphan_dirs = []
        if probed[hooks_dir]:
            for dirpath, dirnames, filenames in os.walk(hooks_dir, onerror=_raise):
                # Every directory entry os.walk lists is judged too (case 38p), whether or not this run renders a
                # file beneath it. One that is a symlink (to a directory: os.walk lists every other symlink among
                # the files) is OSError, exit 2 before any write or delete, inside the root or outside it, whatever
                # the desired set holds: os.walk would not follow it, so its contents could be neither reconciled
                # nor pruned. A real directory that holds no desired file at any depth (an empty one included) is an
                # orphan directory: drift under --check, and removed by a write run once the orphans in it are gone.
                dirnames.sort()
                for dn in dirnames:
                    d = Path(dirpath) / dn
                    if stat.S_ISLNK(os.lstat(d).st_mode):
                        raise OSError("{} is a symlink to a directory under the reserved {} subtree; it is never "
                                      "followed (cannot evaluate)".format(d, "/".join(HOOKS_SUBTREE_PARTS)))
                    drel = d.relative_to(root).as_posix()
                    if not any(rel.startswith(drel + "/") for rel in desired):
                        drift.append("orphan directory " + drel)
                        orphan_dirs.append(d)
                for fn in sorted(filenames):
                    f = Path(dirpath) / fn
                    # as_posix(), not str(): desired keys are forward-slash rel paths, so a backslash
                    # from str() on Windows would flag every generated file as an orphan.
                    rel = f.relative_to(root).as_posix()
                    # A file entry os.walk lists (a symlink to anything but a directory, dangling included, is
                    # listed among the files, and so is a FIFO, a socket or a device) is probed with _leaf_exists
                    # like the other orphan candidates, so a symlink orphan (case 38l) or one that is not a regular
                    # file (case 38o) is exit 2 here, before any write or delete, never pruned. Directory entries are
                    # judged above.
                    if rel not in desired and _leaf_exists(f):
                        drift.append("orphan " + rel)
                        deletes.append(f)
        if PLUGIN_JSON_REL not in desired and _leaf_exists(plugin_json):
            drift.append("orphan " + PLUGIN_JSON_REL)
            deletes.append(plugin_json)
        # In the authoring tree a skill plugin manifest or marketplace file the manifest no longer declares is an
        # orphan; in any other tree neither is ever read, written or deleted.
        for path in authored:
            rel = path.relative_to(root).as_posix()
            if rel not in desired and _leaf_exists(path):
                drift.append("orphan " + rel)
                deletes.append(path)
        if not check:
            for target, data in writes:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            for path in deletes:
                path.unlink()
            # os.walk listed each orphan directory after its parent, so the reversed list removes the deepest first.
            for path in reversed(orphan_dirs):
                os.rmdir(path)
    except (OSError, ValueError) as exc:
        # ValueError catches UnicodeDecodeError from the strict decode of a non-utf-8 str target during the
        # drift comparison; fail closed (exit 2), never a traceback. Every line run() prints that carries a path,
        # a problem text or an exception text goes through _shown, so a path byte that is not UTF-8 is printed as
        # its backslash escape (the drift line and this one, case 38m; six others, case 38n; the skill plugin
        # hooks/ refusal, which names stray paths, case 41k); the one line built from constants alone (the
        # regenerate hint below) is printed as it is.
        print(_shown("error: {}".format(exc)))
        return 2
    if check and drift:
        print(_shown("drift: " + "; ".join(drift)))
        print("run tools/gen_hooks.py to regenerate")
        return 1
    return 0


def main():
    args = sys.argv[1:]
    if unknown_args_refused(args, "gen_hooks.py [--check | --self-test]"):
        return 2
    if "--self-test" in args:
        # The whole self-test runs inside the fixture git lifecycle, so the code under test
        # (gen_skill.authoring_marker_tracked's git ls-files, which strips GIT_* and so drops the scrub's config
        # pins) reads no caller HOME, XDG or system git configuration either.
        from _git_fixture_env import fixture_git_lifecycle
        with fixture_git_lifecycle():
            return self_test_main()
    return run(repo_root(), "--check" in args)


# --- self-test ----------------------------------------------------------------------------------------
# Proves the generator's own fail-closed invariants against synthetic trees (the conformance.py
# pattern), so gen_hooks never becomes an ungated generator:
#   1. a conformant manifest generates, and regeneration is drift-clean,
#  1b. every rendered launcher runs isolated: args[0] == "-I", before the script path,
#   2. drift in hooks.json (and an orphan under the plugin hooks/) is caught (exit 1),
#   3. an unknown corpus-id in the manifest fails closed (exit 2),
#   4. an empty residue fails closed (exit 2),
#   5. an unreadable .aiqt/core/hooks/ fails closed (exit 2), never an all-absent clean,
#  5b. a .aiqt/core/hooks that is not a directory fails closed (exit 2), the generated surface kept,
#  5c. a .aiqt/core/hooks symlinked to a directory inside the root is read; one that is dangling, to a
#      regular file, or to a directory outside the root fails closed (exit 2), the generated surface kept,
#  5d. a .aiqt/core/rules symlinked to a directory inside the root is read; one symlinked to the corpus
#      outside the root fails closed (exit 2), the generated surface kept,
#  5e. the plugin root or its hooks/ symlinked outside the root fails closed (exit 2) in write mode with
#      nothing written or deleted there; symlinked inside the root, it is read and reconciled,
#  5f. so does plugin/ above the plugin root, hooks/scripts/, .claude-plugin/ (its plugin.json an orphan) and,
#      in the authoring tree, .claude/; each symlinked inside the root is read and reconciled, except
#      hooks/scripts/, which is refused there too (exit 2, nothing written: case 38p),
#   6. a bad/unknown event fails closed (exit 2),
#   7. an uncompilable matcher regex fails closed (exit 2),
#   8. a named handler not defined in the source script fails closed (exit 2),
#   9. a missing handler script fails closed (exit 2),
#  10. an unreadable manifest fails closed (exit 2),
#  11. the FULL "warn" default policy, table-driven across every KNOWN_EVENTS event: warn is REJECTED
#      (exit 2) on every non-warn event and ACCEPTED (clean generate + drift-clean) on every WARN_EVENTS
#      event (PostToolUse, PostToolUseFailure, UserPromptSubmit, Stop, SubagentStop, SessionStart and
#      TeammateIdle),
# 11b. PostToolUseFailure, spelled literally rather than read from the event sets: a warn hook on it with an
#      all-tools matcher generates drift-clean and renders between PostToolUse and UserPromptSubmit, and the
#      same hook with no matcher fails closed (exit 2), as on any tool event,
#  12. render byte-identity: an otherwise-identical Stop hook renders the SAME hooks.json bytes whether
#      its default is "block" or "warn" (default is authoring metadata, never rendered into output),
#  13. a malformed/unknown default keyword fails closed (exit 2): the default whitelist.
#  14. 'warn' on PreToolUse is legal under stage = "bake" and fails closed (exit 2) without it,
# 14b. 'warn' on PreToolUse is also legal for a handler the dispatcher lists in NOTE_ONLY_PRETOOL_MODES, and
#      fails closed (exit 2) for any other handler; a listed handler that declares "block", and a list that
#      is not one module-level tuple of string literals, fail closed too.
#  15. a SessionStart control declaring 'block' fails closed (exit 2): the platform cannot block there.
#  16. the repository-local .claude/settings.json renders exactly one PreToolUse group for the project
#      control, its matcher copied from the manifest and its launcher the exact isolated shell string,
#  17. drift in (or deletion of) that file fails the check (exit 1): it is in run()'s desired set,
#  18. build_desired() never carries it (conformance.py C5 reuses build_desired for an adopter install),
#  19. a manifest without the project control fails closed (exit 2) under run()'s default project ids,
#  20. an adopter-shaped tree (no authoring marker) never creates, overwrites or deletes .claude/settings.json,
#      in write or check mode, whatever the cwd, while its plugin surface still generates,
#  21. a present marker that is not exactly the authoring marker (other content, a bool format-version,
#      unparseable, a directory, a symlink, a FIFO, empty, non-UTF-8, one byte over the size bound) fails
#      closed (exit 2) and renders no project settings, while a valid marker of exactly the bound renders them;
#      a marker fixture the loop cannot plant (os.symlink or os.mkfifo failing, or os.mkfifo absent) is
#      a NAMED NOT RUN failure (exit 1), never a skipped PASS, and the FIFO case runs in a bounded child
#      so a regression that blocks opening the FIFO is a reported failure, never a hang,
#  22. the NOT RUN discipline is red on revert: a child interpreter whose os.symlink refuses must still
#      exit nonzero naming the unplanted fixture; the child skips its own cases 22 and 23 through the
#      explicit self_test_main(_nested=True) argument, never through inherited environment,
#  23. the bad-marker handler stays narrow: an ordinary write failure inside a planter propagates as
#      itself, never as a NOT RUN unplantable-fixture diagnosis, red on widening the handler to OSError,
#  24. a timed-out bounded child is killed with its whole process group where one was created: a
#      shortened-bound parent starts a grandchild in the same group, the grandchild is confirmed
#      started, and after the timeout kill the grandchild is gone and the child TMPDIR removed
#      (red with group creation disabled or with the group kill removed; skipped, named in the
#      PASS NOTE, only where the platform has no os.killpg, and the PASS proof clause then drops
#      its group-kill sentence too),
#  25. an OSError raised by communicate while the child is alive still kills and REAPS the child
#      (its exit status collected into Popen.returncode: gone-or-zombie alone is not a reap),
#      removes the child TMPDIR and re-raises, never falling through to the unbounded wait in
#      Popen.__exit__,
#  26. the same discipline for a KeyboardInterrupt raised while the child is alive,
#  27. a SECONDARY failure inside the staged cleanup (a persistent drain error, a kill error, an
#      exhausted bounded reap, a close error on either pipe, a non-timeout wait failure, a
#      non-timeout drain error FOLLOWED by a non-timeout wait failure, a close failure whose
#      own __str__ or __repr__ raises, whose render returns a raising str subclass, or whose
#      __str__ raises while its __repr__ returns such a subclass (the repr fallback is
#      normalized too), a leftover-removal error whose own render raises, and a SPAWN failure
#      whose render raises, driven through the real launch diagnostic) never replaces the
#      original exception: the original still re-raises, the secondary failure is a NAMED
#      failure entry (rendered through a guarded helper that returns an exact built-in str,
#      with a constant fallback), the child is reaped (or its unreaped state named) with the
#      child TMPDIR removed, a child whose exit status was already collected is not signalled
#      again by the staged cleanup (the returncode gate NARROWS, not eliminates, the reused-pid
#      hazard), and the case's own rescue of a deliberately-unreaped child is verified
#      STRUCTURALLY: the injected rescue faults are recorded apart from genuine rescue and
#      final-collection failures (recognized by exception identity, never by message text), a
#      genuine rescue or final-collection failure is never discarded by the expected-error
#      filter, each rescue and final-collection kill and wait runs under its own guard
#      against ANY exception (a RuntimeError or KeyboardInterrupt from the final kill
#      included), so the bounded final wait still runs when its kill raises, every rescue and
#      final-collection wait must carry timeout=10, and after the filter a recorded child
#      without a collected returncode is a named failure, so the case can never PASS with a
#      live child,
#  28. _rmtree_verified never follows a symlink out of the tree it removes (a directory symlink
#      inside the tree pointing at an OUTSIDE directory leaves that directory's mode unchanged;
#      the symlink is unlinked, never chmodded through), and treats only a confirmed absence
#      (FileNotFoundError from lstat) as removed: any other verification error is a named
#      failure, never a silent success. A ROOT that is a symlink is never walked, also
#      when its unlink fails: the retry walk requires an lstat-confirmed directory, and an
#      unremovable root link is a named failure with the outside tree untouched.
#      Confinement holds up to the disclosed replacement race between an entry's lstat
#      classification and the chmod or walk that follows (stated at the helper).
#  29. the suite's OWN final cleanup: a fault in the final removal of the suite temporary tree never replaces
#      an escaping ORIGINAL exception and never skips printing the named failures (the removal fault is named
#      in the escaping-failure block, and the ORIGINAL stays the last traceback line),
#  30. the PreToolUse deadline derives from TIMEOUT: a script whose HOOK_TIMEOUT_SECONDS differs from
#      TIMEOUT, that lacks either deadline line, or that binds either name a second time (in any form, or
#      with the budget line only inside a string) fails closed (exit 2), while reading the budget is
#      accepted, and the margin is accepted from DEADLINE_MIN_MARGIN up to just below TIMEOUT and refused
#      just outside either end. It runs in a nested suite too (outside the `if not _nested` block),
#  31. the optional per-hook `timeout` validates fail-closed: accepted only as an integer from
#      TIMEOUT_MIN to TIMEOUT_MAX (each end tested just inside, exactly at, and just outside), with a
#      bool, a string and a float each refused (exit 2); a non-boolean [plugin] on-failure-render is
#      refused, and the version strings are strict MAJOR.MINOR.PATCH: a claude-code-min-version that is
#      a non-string, misses a component, carries a trailing newline, a leading zero or non-ASCII digits
#      is refused while "0.0.0" is accepted, and a leading-zero `version` is refused through the same
#      regex,
#  32. with on-failure-render false, and separately with the key ABSENT (its own tree, so a regression
#      that treats only an explicit false as off is caught), an authored per-hook timeout and the
#      optional [plugin] keys change NOTHING: hooks.json renders byte-identical to a tree authoring
#      none of them, with no onFailure key anywhere, and that baseline render is itself pinned to
#      spelled-out expected bytes, so a shared rendering regression cannot hide in a both-sides
#      comparison,
#  33. with on-failure-render true, EVERY launcher renders its configured timeout (the authored value,
#      or TIMEOUT where none is authored) and exactly the enforce-stage PreToolUse block hooks also
#      render "onFailure": "block": an implicit-enforce and an explicit-enforce block hook carry it,
#      while a bake-stage PreToolUse block hook, a PreToolUse warn (bake) hook, a Stop block hook and a
#      TeammateIdle block hook each render their authored timeout WITHOUT it (so the stage clause is
#      discriminated independently of the default clause); the contract records key PRESENCE, never
#      get(), so an explicit JSON null cannot pass as an absent key, and it is shown discriminating
#      against a mutant output that drops the key, one that resets every timeout and one that writes
#      the explicit null; each clause of the render predicate (event, default, stage) is also
#      discriminated by direct render-level vectors, including PreToolUse warn + enforce, the
#      combination load_manifest refuses end-to-end,
#  34. the project .claude/settings.json render is OUTSIDE the switch: with on-failure-render true and
#      authored per-hook timeouts it stays byte-identical to a project tree authoring neither (always
#      the default timeout, never an onFailure key), while the same tree's hooks.json shows the switch
#      applied, so the case cannot pass with a switch that silently failed to apply,
#  35. with on-failure-render true, an authored timeout at or below the dispatcher's PreToolUse budget
#      plus the margin its deadline line reserves fails closed (exit 2, the refusal naming the hook and
#      the minimum), tested just below, exactly at and just above the boundary on a PreToolUse and a
#      Stop hook, and with a stub margin of 3.5 (the boundary holds and the refusal names the budget and
#      margin read from the stub); a warn hook, a bake-stage block hook and a second hook are each
#      refused just below it and generate just above it, so the rule cannot narrow to the onFailure
#      predicate or to the first hook; with the switch false or absent the below, at and above values
#      still generate and render the default timeout.
#  36. the licence copies: an authoring tree generates LICENSE and NOTICE under both plugin roots and under .aiqt/
#      byte-identical to the root sources (a CRLF, non-ASCII NOTICE fixture included) and --check is clean; each
#      copy missing, differing by one byte, or with its line ends flipped fails --check (exit 1) and a write
#      run restores it; a root source that is absent or a symlink fails closed (exit 2); build_desired() never
#      carries them; and an adopter-shaped tree (no marker) never creates, overwrites or deletes them.
#  37. the plugin version follows the pack version from PACK_ALIGN_FIRST_VERSION (pinned literally as 1.1.1)
#      on: a tree generated clean at VERSION 1.0.5, whose plugin.json therefore mirrors its manifest version,
#      fails closed (exit 2, in --check and a normal run, nothing written) once VERSION reads 1.1.1 or 1.2.0;
#      the equal twins generate and check clean with that version in plugin.json; VERSION 1.0.5 leaves the
#      plugin independent (main before the 1.1.1 cut); an absent VERSION cannot be evaluated (exit 2 in both
#      modes, nothing written, build_desired refuses it); a malformed, oversized, symlinked, hard-linked,
#      directory or FIFO VERSION fails closed (exit 2; a non-regular one is refused as an input, never git
#      rm); and build_desired itself refuses the differing tree (conformance.py C5 reuses it). Those legs run
#      in authoring trees. 37b: an adopter tree (no marker) is not re-checked: with or without an installed
#      .aiqt/manifest.toml (at 1.0.5, 1.1.1 or unparseable) and whatever its own VERSION, it generates and checks
#      clean; an authoring repository whose git-tracked marker was deleted is exit 2, its never-tracked twin
#      passes. 37c: no GENSRC_OUTPUTS entry declares the pack version source. 37d: a development VERSION
#      (1.2.0-dev) in an authoring tree leaves the plugin at 0.1.0 independent (generate and --check clean, plugin.json
#      at 0.1.0); the same tree at 1.2.0 (the cut) is exit 2 naming both versions; at 1.2.0-rc1, or any other
#      suffix, it is exit 2 naming the grammar; nothing is written by a refused run.
#  38. the two-plugin layout (_packaging_failures): the marketplace and the skill plugin manifest render to
#      spelled-out bytes in the authoring tree only, the hooks plugin manifest declares the dependency there
#      and in an adopter tree alike, and packaging_problems names a third, missing or duplicate plugin, an
#      unresolved, escaping or crossed source, a wrong or missing dependency, and in the skill plugin a hooks key
#      or a rendered hooks/ path outside the core carrier; run() fails closed on any such problem; hand edits and
#      CRLF line ends are drift, a hooks/ directory under the root of a skill plugin with no core carrier is
#      drift or a refusal, malformed tables (a [skill-plugin] without a [marketplace] included) exit 2,
#      undeclared files are orphans, and this repository's manifest renders
#      exactly aiqt and aiqt-hooks in the marketplace aiqt. Under the fleet distribution standard of 2026-11-15:
#      the marketplace is named as the skill plugin, both plugin manifests carry name, version, description,
#      author, homepage, repository and an SPDX license, and no plugin or marketplace name starts with claude-,
#      anthropic-, anthropics- or cc-plugin-.
#  39. the unified version (_version_alignment_failures; packaging change 6, checks N1 and N2 with the N5
#      fixtures at pack 1.1.1): version_alignment_problems names the skill plugin at 1.1.0 and a marketplace entry
#      at 1.1.0 under pack 1.1.1, judges neither under 1.1.1-dev, names an entry differing from its plugin.json in
#      every tree state, and cannot evaluate pack None; run() fails closed (exit 2, both modes, nothing written)
#      on a render it refuses, on a skill plugin rendered at 1.1.0 and on the hooks plugin at 0.7.0 under VERSION
#      1.1.1, and generates clean at 1.1.1 and at 1.1.1-dev.
#  40. the [bridge] table (_bridge_failures; packaging PR 2): parsed by _plugin_release_model.parse_bridge; absent,
#      the authoring packaging tree renders unchanged with a clean --check; a well-formed declared table is refused
#      there (exit 2, both modes, nothing written: bridge_render_refusal, since the two-plugin marketplace render
#      and the builder's preflight cannot both pass); and a malformed table, or one naming the [plugin] or
#      [skill-plugin] name as a bridge plugin, or a bridge plugin name with a reserved prefix or a leading digit, is
#      exit 2 in both modes, load_manifest naming the [bridge] reason; in an adopter tree (40d) a well-formed table
#      is accepted and not read (exit 0, both modes) and a malformed one, a reserved-prefix bridge plugin name and a
#      digit-leading one are exit 2.
#  41. the skill plugin's core carrier (_core_carrier_failures): an authoring tree with a [skill-plugin] table and
#      a skill source renders exactly the three carrier files, clean on --check; a hand edit of each is drift that
#      a write run restores; beside them another file, a folder, an empty folder or a FIFO, and a symlink in place
#      of the hooks/ folder, of a subfolder or of a file, is refused (--check exit 1 or 2, a write run exit 2, the
#      entry kept); with no [skill-plugin] table the three files, and an empty hooks/ folder, are refused too,
#      while an empty one where the carrier is rendered is drift that a write run fills; skill_hooks_strays names a
#      FIFO in place of a carrier file; an unreadable folder above the skill source is exit 2 in both modes, and a
#      stray whose name is not UTF-8 is printed escaped; an adopter tree gets none of the three and keeps three
#      planted ones; packaging_problems accepts the three and names another rendered path under that hooks/; and an
#      empty or blank script source fails closed, while one with CRLF and a lone CR renders with LF line ends. In a
#      tree that renders the carrier (any other is named in the PASS NOTE), its hooks.json registers SessionStart
#      and SubagentStart with the digest of the rendered text, which is within CORE_MAX_CHARS with its end line; the
#      script, run with those arguments, prints that text at each start and changes nothing in its plugin folder; a
#      damaged core file or a bad argument is exit 0 with a NOT loaded report, a standard input left open is not
#      waited on, and a closed, abandoned or full stdout is exit 1.
# Every vector that removes the entries its own faults caused (cases 20b, 21b, 27 and 28)
# does so by PROVENANCE, never by message text: each named entry from the staged cleanup,
# the removal and absence helpers and the launch diagnostic carries its stage and the
# exception object that originated it, each injected fault is recorded as it fires, and an
# entry is removed ONLY when it was recorded at a stage the vector declares AND its origin
# IS one of those recorded objects. A genuine failure whose text carries an injected token
# stays a failure (case 27's genuine-token vector and case 28's vector (e) hold this).

_APEX = """---
corpus-id: apex01
origin: pack
family: aiqt
apex: true
slug: project-integrity
---
# Project integrity

The apex rule for the self-test corpus.
"""

_RULE = """---
corpus-id: tsthk1
origin: pack
family: aiqt
tier: 10
facet: TRUST
slug: selftest-hook-rule
---
# A self-test hook rule

A rule for the gen_hooks self-test corpus.
"""

_SCRIPT_DEADLINE = "HOOK_TIMEOUT_SECONDS = {timeout}\nPRETOOL_BUDGET_SECONDS = HOOK_TIMEOUT_SECONDS - {margin}\n"
_SCRIPT = """#!/usr/bin/env python3
# self-test dispatcher stub
""" + _SCRIPT_DEADLINE.format(timeout=TIMEOUT, margin="2.0") + """def test_handler(data):
    return (0, None, None)
"""

_MANIFEST = """[plugin]
name = "aiqt-selftest-hooks"
version = "0.1.0"
description = "Self-test plugin."
author-name = "Self Test"
author-email = "selftest@example.invalid"
homepage = "https://example.invalid"
repository = "https://example.invalid/selftest"
license = "Apache-2.0"

[[hook]]
id = "selftest-control"
rules = ["{cid}"]
platform = "claude-code"
event = "PreToolUse"
matcher = "Bash"
handler = "test_handler"
default = "block"
class = "b"
residue = "{residue}"
"""


def _build_tree(base, cid="tsthk1", residue="A self-test control catches nothing real."):
    src = base / ".aiqt" / "core"
    (src / "rules" / "aiqt").mkdir(parents=True)
    (src / "rules" / "aiqt" / "00-project-integrity.md").write_text(_APEX, encoding="utf-8")
    (src / "rules" / "aiqt" / "selftest-hook-rule.md").write_text(_RULE, encoding="utf-8")
    (src / "hooks" / "scripts").mkdir(parents=True)
    (src / "hooks" / "scripts" / SCRIPT_NAME).write_text(_SCRIPT, encoding="utf-8")
    (src / "hooks" / "manifest.toml").write_text(
        _MANIFEST.format(cid=cid, residue=residue), encoding="utf-8")
    # The root VERSION is a declared input of the plugin/pack alignment rule in a tree given the authoring marker
    # (an absent one is exit 2 there), so every synthetic tree carries one below PACK_ALIGN_FIRST_VERSION, where
    # the plugin stays independent (the state of main before the 1.1.1 cut). A tree without the marker (an
    # adopter's) is not re-checked and never reads it. No installed .aiqt/manifest.toml is written: the rule never
    # reads one. Case 37 overwrites or removes VERSION and plants a manifest where a leg needs one.
    (base / PACK_VERSION_REL).write_bytes(b"1.0.5\n")


def _write_installed_manifest(base, release_version):
    """The header of the installed pack manifest tools/gen_manifest.py writes, recording release_version (case
    37b plants one in adopter trees to show the alignment rule never reads it)."""
    (base / ".aiqt" / "manifest.toml").write_text(
        "# generated by tools/gen_manifest.py; do not hand-edit (VER-CORE 4.1)\nformat-version = 1\n"
        "release-version = \"{}\"\ngenesis = false\n".format(release_version), encoding="utf-8")


# A second control appended to the synthetic manifest for the project-settings cases. Its matcher differs
# from the real manifest's gensrc matcher, so a renderer that hard-codes the matcher fails case 16.
_PROJECT_HOOK = """
[[hook]]
id = "gensrc-edit-guard"
rules = ["tsthk1"]
platform = "claude-code"
event = "PreToolUse"
matcher = "Edit|Bash"
handler = "gensrc_guard"
default = "block"
class = "c"
residue = "A self-test project control catches nothing real."
"""

_PROJECT_HANDLER = """
def gensrc_guard(data):
    return (0, None, None)
"""


# The authoring marker, spelled literally (never built from AUTHORING_MARKER), so a renamed key or role fails.
_MARKER_TEXT = 'format-version = 1\nrole = "pack-authoring-repository"\n'
# The marker size bound, spelled literally like _MARKER_TEXT (gensrc_guard _GENSRC_MAX_BYTES, which
# tools/selftest_aiqt_hooks.py pins AUTHORING_MARKER_MAX_BYTES to), and the valid marker padded by a TOML comment
# to exactly `size` bytes.
_MARKER_BOUND = 1_000_000


def _padded_marker(size):
    return _MARKER_TEXT + "#" + "x" * (size - len(_MARKER_TEXT) - 2) + "\n"


#   The root licence sources an authoring tree copies (case 36). The NOTICE fixture carries CRLF line ends and a
# non-ASCII character, so a copy that decoded, normalized or re-encoded the bytes would differ.
_LICENCE_FIXTURES = {"LICENSE": b"Self-test licence text\nsecond line\n",
                     "NOTICE": b"Self-test NOTICE\r\nTrademark\xe2\x84\xa2 line\r\n"}


def _write_marker(base, text=_MARKER_TEXT):
    (base / ".aiqt" / "authoring.toml").write_text(text, encoding="utf-8")
    # An authoring tree renders the licence copies from the root sources, so every marker fixture carries them.
    for name, data in _LICENCE_FIXTURES.items():
        (base / name).write_bytes(data)


def _build_project_tree(base, authoring=True):
    _build_tree(base)
    src = base / ".aiqt" / "core" / "hooks"
    for path, tail in ((src / "manifest.toml", _PROJECT_HOOK), (src / "scripts" / SCRIPT_NAME, _PROJECT_HANDLER)):
        path.write_text(path.read_text(encoding="utf-8") + tail, encoding="utf-8")
    if authoring:
        _write_marker(base)


# Case 38: the two-plugin layout. The tables appended to the synthetic manifest, and the bytes they must render,
# spelled out (never built from the render functions), so a changed key, order, source or dependency fails.
# The marketplace is named as the skill plugin (the project name, standard section 1), which packaging_problems
# requires.
_PACKAGING_TAIL = ('\n[skill-plugin]\nname = "selftest-skill"\ndescription = "Self-test skill plugin."\n'
                   '\n[marketplace]\nname = "selftest-skill"\n')
_WANT_MARKETPLACE = (
    '{\n  "name": "selftest-skill",\n  "owner": {\n    "name": "Self Test",\n'
    '    "email": "selftest@example.invalid"\n  },\n  "plugins": [\n    {\n'
    '      "name": "selftest-skill",\n      "source": "./plugin/aiqt",\n'
    '      "description": "Self-test skill plugin.",\n      "version": "0.1.0"\n    },\n    {\n'
    '      "name": "aiqt-selftest-hooks",\n      "source": "./plugin/aiqt-hooks",\n'
    '      "description": "Self-test plugin.",\n      "version": "0.1.0"\n    }\n  ]\n}\n')
_WANT_SKILL_PLUGIN = (
    '{\n  "name": "selftest-skill",\n  "version": "0.1.0",\n  "description": "Self-test skill plugin.",\n'
    '  "author": {\n    "name": "Self Test",\n    "email": "selftest@example.invalid"\n  },\n'
    '  "homepage": "https://example.invalid",\n  "repository": "https://example.invalid/selftest",\n'
    '  "license": "Apache-2.0"\n}\n')
_WANT_DEPENDENCY = ('  "homepage": "https://example.invalid",\n  "repository": "https://example.invalid/selftest",\n'
                    '  "license": "Apache-2.0",\n  "dependencies": [\n    "selftest-skill"\n  ]\n}\n')


def _tree_bytes(base, skip):
    """{relative path: bytes} of every regular file under base, minus the relative paths in skip."""
    out = {}
    for dirpath, _dirs, files in os.walk(base):
        for f in files:
            full = Path(dirpath) / f
            rel = full.relative_to(base).as_posix()
            if rel not in skip and full.is_file() and not full.is_symlink():
                out[rel] = full.read_bytes()
    return out


_BRIDGE_TAIL = '\n[bridge]\nplugins = ["aiqt-hooks"]\n'


def _bridge_failures(tmp, run_project):
    """Self-test case 40, the hooks manifest's [bridge] table (packaging PR 2), parsed by
    _plugin_release_model.parse_bridge. 40a: an authoring packaging tree with the table absent generates clean and
    --check is clean; with a well-formed table declared, both modes are exit 2 naming the refusal and nothing is
    written, since this generator renders the two-plugin marketplace only and the builder's preflight requires it to
    list each bridge plugin (bridge_render_refusal). 40b: a malformed table, or one naming the [plugin] name (the
    enforcement plugin) or the [skill-plugin] name as a bridge plugin, or a bridge plugin name with a reserved prefix
    or a leading digit, is exit 2 in both modes, and load_manifest names the [bridge] reason (not an unknown
    top-level key). 40c: an authoring tree declaring the table without the [skill-plugin] and [marketplace] tables is
    refused the same way (exit 2, nothing written). 40d: in an adopter tree a well-formed table is accepted unread
    (exit 0, both modes), and a malformed one, a reserved-prefix bridge plugin name and a digit-leading one are exit
    2."""
    import io
    from contextlib import redirect_stdout
    failures = []
    manifest_rel = ".aiqt/core/hooks/manifest.toml"
    refused = "a [bridge] table is refused in the authoring tree until its bridge plugins are rendered"
    for label, tail in (("absent", ""), ("declared", _BRIDGE_TAIL)):
        base = tmp / ("bridge-" + label)
        base.mkdir()
        _build_project_tree(base)
        manifest = base / manifest_rel
        manifest.write_text(manifest.read_text(encoding="utf-8") + _PACKAGING_TAIL + tail, encoding="utf-8")
        if not tail:
            if run_project(base, check=False) != 0 or run_project(base, check=True) != 0:
                failures.append("40a: a packaging tree with no [bridge] table expected a clean generate and a clean "
                                "--check")
            continue
        before = _tree_bytes(base, set())
        for check in (True, False):
            out = io.StringIO()
            with redirect_stdout(out):
                rc = run(base, check)
            if rc != 2 or refused not in out.getvalue():
                failures.append("40a: a declared [bridge] table in an authoring packaging tree expected exit 2 naming "
                                "the refusal (check={}; exit {}: {!r})".format(check, rc, out.getvalue()[-300:]))
        if _tree_bytes(base, set()) != before:
            failures.append("40a: a refused [bridge] table must write nothing")
    # 40c: an authoring tree whose manifest declares a [bridge] table without the packaging tables is refused too
    # (exit 2 naming the refusal, nothing written), never a clean render with no marketplace listing the bridge.
    base = tmp / "bridge-no-packaging"
    base.mkdir()
    _build_project_tree(base)
    manifest = base / manifest_rel
    manifest.write_text(manifest.read_text(encoding="utf-8") + _BRIDGE_TAIL, encoding="utf-8")
    before = _tree_bytes(base, set())
    for check in (True, False):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = run(base, check)
        if rc != 2 or refused not in out.getvalue():
            failures.append("40c: a declared [bridge] table in an authoring tree with no packaging tables expected exit "
                            "2 naming the refusal (check={}; exit {}: {!r})".format(check, rc, out.getvalue()[-300:]))
    if _tree_bytes(base, set()) != before:
        failures.append("40c: a refused [bridge] table must write nothing")
    base = tmp / "bridge-declared"
    manifest = base / manifest_rel
    plain = manifest.read_text(encoding="utf-8")[:-len(_BRIDGE_TAIL)]
    for label, tail, reason in (
            ("not a table", None, "[bridge] is not a table"),
            ("no plugins", "\n[bridge]\n", "[bridge] plugins must be a non-empty array"),
            ("empty plugins", "\n[bridge]\nplugins = []\n", "[bridge] plugins must be a non-empty array"),
            ("a non-kebab name", '\n[bridge]\nplugins = ["Aiqt_Hooks"]\n', "is not a bridge plugin name"),
            ("a repeated name", '\n[bridge]\nplugins = ["aiqt-hooks", "aiqt-hooks"]\n', "more than once"),
            ("an unknown key", '\n[bridge]\nplugins = ["aiqt-hooks"]\nfilter = true\n',
             "[bridge] has unknown key(s): filter"),
            ("the [plugin] name", '\n[bridge]\nplugins = ["aiqt-selftest-hooks"]\n',
             "[bridge] plugins entry 'aiqt-selftest-hooks' is the enforcement plugin ([plugin] name)"),
            ("the [skill-plugin] name", '\n[bridge]\nplugins = ["aiqt-hooks", "selftest-skill"]\n',
             "[bridge] plugins entry 'selftest-skill' is the skill plugin"),
            # changed (red without _check_bridge's own name checks; parse_bridge takes both): a reserved prefix and
            # a leading digit, refused as the [plugin] name is.
            ("a reserved-prefix name", '\n[bridge]\nplugins = ["claude-hooks"]\n',
             "[bridge] plugins entry name 'claude-hooks' must not start with 'claude-'"),
            ("a digit-leading name", '\n[bridge]\nplugins = ["9hooks"]\n',
             "[bridge] plugins entry '9hooks' must match ^[a-z][a-z0-9-]*$")):
        # A top-level bridge key that is not a table goes first, before any table header.
        text = 'bridge = "aiqt-hooks"\n' + plain if tail is None else plain + tail
        manifest.write_text(text, encoding="utf-8")
        for check in (True, False):
            if run_project(base, check=check) != 2:
                failures.append("40b: a malformed [bridge] table ({}) expected exit 2 (check={})".format(label, check))
        try:
            load_manifest(manifest)
            failures.append("40b: load_manifest must refuse a malformed [bridge] table ({})".format(label))
        except ValueError as exc:
            if reason not in str(exc):
                failures.append("40b: load_manifest must name {!r} for {} (got {!r})".format(reason, label, str(exc)))
    manifest.write_text(plain + _BRIDGE_TAIL, encoding="utf-8")
    # 40d (coverage of the authoring-tree scope; red with "bridge" not an accepted top-level key): in an adopter tree
    # (no authoring marker) a well-formed [bridge] table is validated by load_manifest and is otherwise not read, so
    # a generate and --check are exit 0; a malformed one is still exit 2 there.
    adopter = tmp / "bridge-adopter"
    adopter.mkdir()
    _build_project_tree(adopter, authoring=False)
    adopter_manifest = adopter / manifest_rel
    adopter_plain = adopter_manifest.read_text(encoding="utf-8")
    adopter_manifest.write_text(adopter_plain + _BRIDGE_TAIL, encoding="utf-8")
    if run_project(adopter, check=False) != 0 or run_project(adopter, check=True) != 0:
        failures.append("40d: a well-formed [bridge] table in an adopter tree expected a clean generate and a clean "
                        "--check")
    # changed (red without _check_bridge's own name checks): a reserved-prefix or digit-leading bridge plugin name
    # was a clean generate there (exit 0); now it is exit 2 like any malformed table.
    for tail in ("\n[bridge]\nplugins = []\n", '\n[bridge]\nplugins = ["anthropic-hooks"]\n',
                 '\n[bridge]\nplugins = ["9hooks"]\n'):
        adopter_manifest.write_text(adopter_plain + tail, encoding="utf-8")
        for check in (True, False):
            if run_project(adopter, check=check) != 2:
                failures.append("40d: a malformed [bridge] table ({!r}) in an adopter tree expected exit 2 "
                                "(check={})".format(tail.strip(), check))
    return failures


_CORE_STUB_TEXT = "Self-test core text.\n"


def _core_stub(root, plugin):
    """A stand-in for core_carrier_files in the case 41 run() rows: the synthetic trees carry no skill corpus."""
    return {SKILL_CORE_TEXT_REL: _CORE_STUB_TEXT, SKILL_CORE_SCRIPT_REL: "# self-test core script\n",
            SKILL_HOOKS_JSON_REL: render_skill_hooks_json(hashlib.sha256(_CORE_STUB_TEXT.encode()).hexdigest())}


def _json_keys(obj):
    """Every key at any depth of a parsed JSON value."""
    if isinstance(obj, dict):
        return set(obj) | set().union(*(_json_keys(v) for v in obj.values()))
    if isinstance(obj, list):
        return set().union(set(), *(_json_keys(v) for v in obj))
    return set()


# Seconds the script gets with a standard input left open (case 41i): interpreter start measured at about 0.02 s
# on a loaded host, well under this, and this well under the 10-second hook timeout.
CORE_STDIN_BOUND = 2


def _core_carrier_failures(tmp, run_project, skipped):
    """Self-test case 41, the skill plugin's core carrier and the narrowed refusal under its hooks/.
    41a: an authoring tree with the [skill-plugin] table and a skill source renders exactly SKILL_CORE_RELS, clean
    on --check. 41b: a hand edit of each of the three is --check drift (exit 1) and a write run restores it.
    41c: beside the three, another file, another folder, an empty folder, a FIFO, a symlink in place of the hooks/
    folder, of a subfolder and of a file are each refused: --check non-zero (1, or 2 where the probe already
    refuses the symlinked path), a write run exit 2, the entry kept; removed, --check is 0 again. 41d: the three
    in a tree whose manifest has no [skill-plugin] table are refused the same way, and so is an empty hooks/
    folder there (--check exit 1, a write run exit 2 writing nothing, each naming the folder); where the carrier
    is rendered, an empty hooks/ folder is --check drift (exit 1) that a write run fills; and skill_hooks_strays
    names a FIFO in place of a carrier file. 41j: an unreadable folder above the skill source is exit 2 in both
    modes, nothing written (named in the PASS NOTE when run as root). 41k: a stray whose name holds a byte that
    is not UTF-8 is a write run exit 2 printing its backslash escape. 41e: an adopter tree renders
    none of the three and leaves three planted ones alone. 41f: packaging_problems lets the three through and
    names any other rendered path under the skill plugin's hooks/. 41g to 41i run where the tree says it renders
    the carrier (the authoring marker, a [skill-plugin] table and a skill source); there a missing hooks.json,
    script or text is a failure by name, and any other tree is named in the PASS NOTE. 41g: this repository's rendered
    hooks.json registers SessionStart and SubagentStart, each one entry with no matcher and exactly one handler, "-I" first,
    no onFailure, and the digest of the rendered aiqt-core.md as the fourth argument; that text is within 8,000
    characters with its end line. 41h: python3, the command 41g requires, with the arguments of each rendered
    entry, with a folder holding a copy of the plugin's hooks/ folder in place of ${CLAUDE_PLUGIN_ROOT}, run for
    each SessionStart source and for SubagentStart: exit 0, the event's name, the text plus its end line, no
    systemMessage and no decision, permissionDecision, continue or stopReason key, and the copied folder is byte for byte as it was.
    41i: a missing, altered, over-long,
    non-UTF-8 or non-regular core file and bad arguments each give exit 0, a systemMessage beginning
    "AIQT core NOT loaded:" and naming the reason, a context line beginning "The AIQT Guardrails core was not
    loaded:", never the text or its end marker, and no decision, permissionDecision, continue or stopReason key; a standard input whose writer stays open gives
    exit 0 with the text within CORE_STDIN_BOUND seconds (the script never reads it); a closed stdout, a stdout
    pipe whose reader has gone, and a full stdout (/dev/full) with and without a failing stderr are each exit
    1, never another code; where the platform has no /dev/full those two rows are named in the PASS NOTE.
    41h and 41i run the python3 on PATH, which must be Python 3.14 or newer: with an older one they fail by name
    (the script's floor exits 2), and the PASS line notes the need; they are never skipped for it. 41c's FIFO
    entry and 41d's FIFO row are named in the PASS NOTE where the platform has no os.mkfifo. 41l: see
    _core_carrier_source_failures. A sub-case that raises is a named failure, and the failures named before it
    are kept."""
    failures = []
    real_stub = globals()["core_carrier_files"]
    globals()["core_carrier_files"] = _core_stub
    try:
        _core_carrier_tree_failures(tmp, run_project, failures, skipped)
    except Exception as exc:
        failures.append("41a-41f: stopped by {}: {}".format(type(exc).__name__, exc))
    finally:
        globals()["core_carrier_files"] = real_stub
    try:
        _core_carrier_source_failures(tmp, failures)
    except Exception as exc:
        failures.append("41l: stopped by {}: {}".format(type(exc).__name__, exc))
    try:
        _core_carrier_real_failures(tmp, failures, skipped)
    except Exception as exc:
        failures.append("41g-41i: stopped by {}: {}".format(type(exc).__name__, exc))
    return failures


def _core_carrier_tree_failures(tmp, run_project, failures, skipped):
    base = tmp / "core-carrier"
    base.mkdir()
    _build_project_tree(base)
    manifest = base / ".aiqt" / "core" / "hooks" / "manifest.toml"
    plain = manifest.read_text(encoding="utf-8")
    manifest.write_text(plain + _PACKAGING_TAIL, encoding="utf-8")
    (base / Path(*SKILL_SRC_PARTS)).parent.mkdir(parents=True)
    (base / Path(*SKILL_SRC_PARTS)).write_text("self-test skill source\n", encoding="utf-8")
    want = _core_stub(base, None)
    hooks_dir = base / SKILL_PLUGIN_ROOT_REL / "hooks"

    def on_disk():
        return {rel: (base / rel).read_text(encoding="utf-8") for rel in SKILL_CORE_RELS if (base / rel).is_file()}

    # 41a.
    if run_project(base, check=False) != 0 or run_project(base, check=True) != 0 or on_disk() != want:
        failures.append("41a: an authoring tree with a skill source expected exactly the three carrier files, clean")
    # 41b.
    for rel in SKILL_CORE_RELS:
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(want[rel] + " ", encoding="utf-8")
        if run_project(base, check=True) != 1:
            failures.append("41b: a hand-edited {} expected --check exit 1".format(rel))
        if run_project(base, check=False) != 0 or run_project(base, check=True) != 0 or on_disk() != want:
            failures.append("41b: a write run after a hand-edited {} expected it restored".format(rel))

    # 41c.
    def plant_file():
        (hooks_dir / "extra.json").write_text('{"hooks": {}}\n', encoding="utf-8")
        return hooks_dir / "extra.json"

    def plant_folder():
        (hooks_dir / "other").mkdir()
        (hooks_dir / "other" / "x.json").write_text("{}\n", encoding="utf-8")
        return hooks_dir / "other"

    def plant_empty():
        (hooks_dir / "empty").mkdir()
        return hooks_dir / "empty"

    def plant_fifo():
        os.mkfifo(hooks_dir / "core" / "pipe")
        return hooks_dir / "core" / "pipe"

    def plant_dir_link():
        os.rename(hooks_dir, base / "hooks-real")
        os.symlink(base / "hooks-real", hooks_dir)
        return hooks_dir

    def plant_subdir_link():
        os.rename(hooks_dir / "core", base / "core-real")
        os.symlink(base / "core-real", hooks_dir / "core")
        return hooks_dir / "core"

    def plant_file_link():
        target = base / "text-copy.md"
        target.write_text(want[SKILL_CORE_TEXT_REL], encoding="utf-8")
        (base / SKILL_CORE_TEXT_REL).unlink()
        os.symlink(target, base / SKILL_CORE_TEXT_REL)
        return base / SKILL_CORE_TEXT_REL

    def undo(path):
        if os.path.islink(path):
            os.unlink(path)
            for moved, home in ((base / "hooks-real", hooks_dir), (base / "core-real", hooks_dir / "core")):
                if moved.exists() and not os.path.lexists(home):
                    os.rename(moved, home)
        elif path.is_dir():
            shutil.rmtree(path)
        else:
            os.unlink(path)

    plants = [("another file", plant_file), ("another folder", plant_folder), ("an empty folder", plant_empty),
              ("a symlink in place of the hooks/ folder", plant_dir_link),
              ("a symlink in place of a subfolder", plant_subdir_link),
              ("a symlink in place of a file", plant_file_link)]
    if hasattr(os, "mkfifo"):
        plants.append(("a FIFO", plant_fifo))
    else:
        skipped.append("41c fifo-beside-the-carrier no-mkfifo-on-this-platform")
    for label, plant in plants:
        path = plant()
        if run_project(base, check=True) not in (1, 2):
            failures.append("41c: {} expected --check exit 1 or 2".format(label))
        if run_project(base, check=False) != 2 or not os.path.lexists(path):
            failures.append("41c: {} expected a write run exit 2, the entry kept".format(label))
        undo(path)
        if os.path.lexists(base / "text-copy.md"):
            os.unlink(base / "text-copy.md")
            run_project(base, check=False)
        if run_project(base, check=True) != 0:
            failures.append("41c: {} removed expected --check exit 0".format(label))

    # 41d. No [skill-plugin] table: the three are strays.
    bare = tmp / "core-carrier-bare"
    bare.mkdir()
    _build_project_tree(bare)
    for rel, text in want.items():
        (bare / rel).parent.mkdir(parents=True, exist_ok=True)
        (bare / rel).write_text(text, encoding="utf-8")
    if run_project(bare, check=True) != 1:
        failures.append("41d: the three with no [skill-plugin] table expected --check exit 1")
    if run_project(bare, check=False) != 2 or any(not (bare / rel).is_file() for rel in want):
        failures.append("41d: the three with no [skill-plugin] table expected a write run exit 2, kept")
    # 41d, the empty folder: no carrier rendered and an empty hooks/ folder is refused by name, as on main.
    import io
    from contextlib import redirect_stdout

    def run_said(root, check):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = run(root, check)
        return rc, buf.getvalue()
    bare_hooks = bare / SKILL_PLUGIN_ROOT_REL / "hooks"
    shutil.rmtree(bare_hooks)
    bare_hooks.mkdir()
    folder = SKILL_PLUGIN_ROOT_REL + "/hooks"
    rc, said = run_said(bare, True)
    if rc != 1 or "(" + folder not in said:
        failures.append("41d: an empty hooks/ folder with no carrier rendered expected --check exit 1 naming it, "
                        "got rc {}".format(rc))
    rc, said = run_said(bare, False)
    if rc != 2 or not bare_hooks.is_dir() or any(bare_hooks.iterdir()) or "(" + folder not in said:
        failures.append("41d: an empty hooks/ folder with no carrier rendered expected a write run exit 2 naming "
                        "it, nothing written, got rc {}".format(rc))
    # 41d, beside it: with a carrier rendered, an empty hooks/ folder is no stray, and a write run fills it.
    shutil.rmtree(hooks_dir)
    hooks_dir.mkdir()
    if run_project(base, check=True) != 1 or run_project(base, check=False) != 0 or on_disk() != want:
        failures.append("41d: an empty hooks/ folder with a carrier rendered expected --check exit 1 and a write "
                        "run that renders the three")
    # 41d, the regular-file test alone: a carrier path that is a FIFO. The function's own answer is judged, since
    # run() would refuse the same path again in its target pass (exit 2).
    if hasattr(os, "mkfifo"):
        os.unlink(base / SKILL_CORE_TEXT_REL)
        os.mkfifo(base / SKILL_CORE_TEXT_REL)
        try:
            got = skill_hooks_strays(base, hooks_dir, want)
        finally:
            os.unlink(base / SKILL_CORE_TEXT_REL)
            (base / SKILL_CORE_TEXT_REL).write_text(want[SKILL_CORE_TEXT_REL], encoding="utf-8")
        if got != [SKILL_CORE_TEXT_REL]:
            failures.append("41d: a FIFO in place of a carrier file expected skill_hooks_strays to name it, "
                            "got {!r}".format(got))
    else:
        skipped.append("41d carrier-path-fifo no-mkfifo-on-this-platform")
    # 41j. An unreadable folder above the skill source is exit 2 in both modes, never read as an absent source.
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        skipped.append("41j unreadable-skill-source running-as-root-reads-a-mode-000-folder")
    else:
        locked = tmp / "core-carrier-locked"
        locked.mkdir()
        _build_project_tree(locked)
        lm = locked / ".aiqt" / "core" / "hooks" / "manifest.toml"
        lm.write_text(lm.read_text(encoding="utf-8") + _PACKAGING_TAIL, encoding="utf-8")
        src_parent = (locked / Path(*SKILL_SRC_PARTS)).parent
        src_parent.mkdir(parents=True)
        (locked / Path(*SKILL_SRC_PARTS)).write_text("self-test skill source\n", encoding="utf-8")
        os.chmod(src_parent, 0)
        try:
            got = (run_project(locked, check=True), run_project(locked, check=False))
        finally:
            os.chmod(src_parent, 0o755)
        if got != (2, 2) or os.path.lexists(locked / SKILL_PLUGIN_ROOT_REL / "hooks"):
            failures.append("41j: an unreadable folder above the skill source expected exit 2 in both modes and "
                            "nothing written, got {!r}".format(got))
    # 41k. A stray whose name holds a byte that is not UTF-8 is printed as its backslash escape.
    if os.path.supports_unicode_filenames or sys.platform == "darwin":
        skipped.append("41k non-utf8-stray-name filesystem-refuses-such-names")
    else:
        odd = os.fsencode(str(hooks_dir)) + b"/odd-\xff.json"
        with open(odd, "wb") as fh:
            fh.write(b"{}\n")
        try:
            rc, said = run_said(base, False)
        finally:
            os.unlink(odd)
        if rc != 2 or "odd-\\udcff.json" not in said:
            failures.append("41k: a stray named with a non-UTF-8 byte expected exit 2 and its backslash escape, "
                            "got rc {}".format(rc))

    # 41e. An adopter tree (no authoring marker).
    adopter = tmp / "core-carrier-adopter"
    adopter.mkdir()
    _build_project_tree(adopter, authoring=False)
    am = adopter / ".aiqt" / "core" / "hooks" / "manifest.toml"
    am.write_text(am.read_text(encoding="utf-8") + _PACKAGING_TAIL, encoding="utf-8")
    (adopter / Path(*SKILL_SRC_PARTS)).parent.mkdir(parents=True)
    (adopter / Path(*SKILL_SRC_PARTS)).write_text("self-test skill source\n", encoding="utf-8")
    if run_project(adopter, check=False) != 0 or any((adopter / rel).exists() for rel in want):
        failures.append("41e: an adopter tree expected none of the three rendered")
    for rel, text in want.items():
        (adopter / rel).parent.mkdir(parents=True, exist_ok=True)
        (adopter / rel).write_text(text + "adopter's own\n", encoding="utf-8")
    if run_project(adopter, check=True) != 0 or run_project(adopter, check=False) != 0 or any(
            (adopter / rel).read_text(encoding="utf-8") != want[rel] + "adopter's own\n" for rel in want):
        failures.append("41e: an adopter tree expected three planted files left alone")

    # 41f. The rendered set of the 41a tree, as run() judges it.
    rels = (MARKETPLACE_JSON_REL, PLUGIN_JSON_REL, SKILL_PLUGIN_JSON_REL) + SKILL_CORE_RELS
    absent = [rel for rel in rels if not (base / rel).is_file()]
    if absent:
        failures.append("41f: the 41a tree lacks the rendered {!r}".format(absent))
        return failures
    rendered = {rel: (base / rel).read_text(encoding="utf-8") for rel in rels}
    if packaging_problems(rendered, "selftest-skill"):
        failures.append("41f: the three carrier files expected no packaging problem, got {!r}".format(
            packaging_problems(rendered, "selftest-skill")))
    rendered[SKILL_PLUGIN_ROOT_REL + "/hooks/other.json"] = "{}"
    if not [p for p in packaging_problems(rendered, "selftest-skill") if "hooks/other.json" in p]:
        failures.append("41f: another rendered path under the skill plugin's hooks/ expected a named problem")
    return failures


def _core_carrier_source_failures(tmp, failures):
    """Self-test case 41l: the real core_carrier_files on script sources of its own. Each row writes its own
    tree under tmp (core-src-empty, core-src-blank, core-src-crlf) holding only the script source at
    CORE_SCRIPT_SRC_PARTS; those trees carry no skill corpus, so core_text is stood in for by _CORE_STUB_TEXT
    while the rows run and put back after. An empty source and a source of only blanks and line ends are each a
    ValueError naming the source; a source with CRLF and a lone CR renders a script with LF line ends only, the
    text unchanged, and hooks.json carrying the sha256 of the text."""
    src_rel = "/".join(CORE_SCRIPT_SRC_PARTS)
    plugin = {"version": "1.0.0"}

    def tree_with(label, body):
        tree = tmp / ("core-src-" + label)
        src = tree.joinpath(*CORE_SCRIPT_SRC_PARTS)
        src.parent.mkdir(parents=True)
        src.write_bytes(body)
        return tree
    real_text = globals()["core_text"]
    globals()["core_text"] = lambda _root, _version: _CORE_STUB_TEXT
    try:
        for label, body in (("an empty", b""), ("a blank", b" \n\t\r\n \r")):
            try:
                core_carrier_files(tree_with(label.split()[-1], body), plugin)
                failures.append("41l: {} script source expected a ValueError naming {}".format(label, src_rel))
            except ValueError as exc:
                if src_rel not in str(exc):
                    failures.append("41l: {} script source expected a refusal naming {}, got {!r}".format(
                        label, src_rel, str(exc)))
        got = core_carrier_files(tree_with("crlf", b"# one\r\n# two\r# three\n"), plugin)
        if got.get(SKILL_CORE_SCRIPT_REL) != "# one\n# two\n# three\n":
            failures.append("41l: a script source with CRLF and a lone CR expected the rendered script with LF "
                            "line ends only, got {!r}".format(got.get(SKILL_CORE_SCRIPT_REL)))
        digest = hashlib.sha256(_CORE_STUB_TEXT.encode("utf-8")).hexdigest()
        if (got.get(SKILL_CORE_TEXT_REL) != _CORE_STUB_TEXT
                or got.get(SKILL_HOOKS_JSON_REL) != render_skill_hooks_json(digest)):
            failures.append("41l: a script source with CRLF and a lone CR expected the text unchanged and hooks.json "
                            "carrying the sha256 of the text")
    finally:
        globals()["core_text"] = real_text


def _core_json(raw):
    """The JSON object a case 41 run printed, or {} when it printed none (so a broken script fails a row by
    name, never by a crash in the self-test)."""
    try:
        out = json.loads(raw.decode("utf-8") or "{}")
    except ValueError:
        return {}
    return out if isinstance(out, dict) else {}


def _core_carrier_real_failures(tmp, failures, skipped):
    real = Path(__file__).resolve().parent.parent
    hooks_json = real / SKILL_HOOKS_JSON_REL
    text_path = real / SKILL_CORE_TEXT_REL
    # Whether this tree must carry the core is read from what the tree says (the authoring marker, a [skill-plugin]
    # table and a skill source, as run() decides it), never from the files themselves: in such a tree a missing
    # hooks.json, script or text is a failure by name; a tree that rightly renders none (an adopter's, one
    # without the skill plugin) is named in the PASS NOTE.
    src_manifest = real / ".aiqt" / "core" / "hooks" / "manifest.toml"
    if not (authoring_tree(real) and _lstat_present(src_manifest)
            and load_packaging(src_manifest)[1] is not None and _lstat_present(real.joinpath(*SKILL_SRC_PARTS))):
        skipped.append("41g-41i this-tree-renders-no-core-carrier")
        return failures
    missing = [rel for rel in (SKILL_HOOKS_JSON_REL, SKILL_CORE_SCRIPT_REL, SKILL_CORE_TEXT_REL)
               if not _leaf_exists(real / rel)]
    if missing:
        failures.append("41g-41i: this tree renders the core carrier but lacks {!r}".format(missing))
        return failures
    # 41g.
    doc = json.loads(hooks_json.read_text(encoding="utf-8"))
    blob = text_path.read_bytes()
    digest = hashlib.sha256(blob).hexdigest()
    if sorted(doc.get("hooks", {})) != sorted(e for e, _m in CORE_EVENTS):
        failures.append("41g: hooks.json expected exactly the events {!r}".format([e for e, _m in CORE_EVENTS]))
    for event, mode in CORE_EVENTS:
        entries = doc.get("hooks", {}).get(event, [])
        if len(entries) != 1 or "matcher" in entries[0] or len(entries[0].get("hooks", [])) != 1:
            failures.append("41g: {} expected one entry with no matcher and exactly one handler".format(event))
            continue
        h = entries[0]["hooks"][0]
        args = h.get("args") if isinstance(h.get("args"), list) else []
        if (h.get("command") != "python3" or args[:1] != ["-I"] or "onFailure" in h
                or args[2:] != [mode, digest]):
            failures.append("41g: {} expected python3 -I, the mode {!r} and the text's digest, no onFailure".format(
                event, mode))
    # The end line's form and the cap are tools/gen_skill.py's own (CORE_END_FORMAT, CORE_MAX_CHARS), imported at
    # the top of this module with the rest of gen_skill, so a change there is judged here too.
    if len(blob.decode("utf-8")) + len(CORE_END_FORMAT.format(digest)) > CORE_MAX_CHARS:
        failures.append("41g: the rendered core text is over {} characters with its end line".format(CORE_MAX_CHARS))
    # 41h.
    plug = tmp / "core-plugin"
    shutil.copytree(real / SKILL_PLUGIN_ROOT_REL / "hooks", plug / "hooks", symlinks=True)
    cwd = tmp / "core-cwd"
    cwd.mkdir()
    env = {"PATH": os.environ.get("PATH", ""), "HOME": str(tmp)}

    def run_entry(event, payload, root=plug, stdout=subprocess.PIPE):
        h = doc["hooks"][event][0]["hooks"][0]
        argv = ["python3"] + [a.replace("${CLAUDE_PLUGIN_ROOT}", str(root)) for a in h["args"]]
        return subprocess.run(argv, input=json.dumps(payload).encode(), stdout=stdout, stderr=subprocess.PIPE,
                              cwd=str(cwd), env=env, timeout=60)

    before = _tree_bytes(plug, ())
    want_ctx = blob.decode("utf-8") + "AIQT-CORE-END 1/1 sha256:" + digest
    forbidden = {"decision", "permissionDecision", "continue", "stopReason"}
    payloads = [("SessionStart", {"hook_event_name": "SessionStart", "source": s})
                for s in ("startup", "resume", "clear", "compact", "fork")]
    payloads.append(("SubagentStart", {"hook_event_name": "SubagentStart", "agent_type": "Explore"}))
    for event, payload in payloads:
        proc = run_entry(event, payload)
        out = _core_json(proc.stdout)
        spec = out.get("hookSpecificOutput", {})
        spec = spec if isinstance(spec, dict) else {}
        if (proc.returncode != 0 or spec.get("hookEventName") != event or spec.get("additionalContext") != want_ctx
                or "systemMessage" in out or _json_keys(out) & forbidden):
            failures.append("41h: {} {!r} expected exit 0 with the core text and no other key (rc {})".format(
                event, payload.get("source", payload.get("agent_type")), proc.returncode))
    if _tree_bytes(plug, ()) != before:
        failures.append("41h: running the script changed its plugin folder")
    # 41i.
    core = plug / "hooks" / "core" / "aiqt-core.md"
    rows = (("missing", lambda: core.unlink(), "missing"),
            ("altered", lambda: core.write_bytes(blob.replace(b"A", b"B", 1)), "do not match"),
            ("over-long", lambda: core.write_bytes(b"x" * 32001), "over 32000 bytes"),
            ("non-regular", lambda: (core.unlink(), core.mkdir()), "not a regular file"))
    for label, damage, reason in rows:
        damage()
        proc = run_entry("SessionStart", {"source": "startup"})
        out = _core_json(proc.stdout)
        spec = out.get("hookSpecificOutput", {})
        ctx = str(spec.get("additionalContext", "")) if isinstance(spec, dict) else ""
        if (proc.returncode != 0 or not str(out.get("systemMessage", "")).startswith("AIQT core NOT loaded:")
                or reason not in out.get("systemMessage", "") or "AIQT-CORE-END" in ctx
                or not ctx.startswith("The AIQT Guardrails core was not loaded:") or _json_keys(out) & forbidden):
            failures.append("41i: a {} core file expected exit 0 and a NOT loaded report naming {!r}".format(
                label, reason))
        if core.is_dir():
            core.rmdir()
        core.write_bytes(blob)
    # Non-UTF-8 with its own digest passed, and bad arguments.
    core.write_bytes(b"\xff\xfe")
    h = doc["hooks"]["SessionStart"][0]["hooks"][0]
    script = h["args"][1].replace("${CLAUDE_PLUGIN_ROOT}", str(plug))
    for label, args, reason in (("non-UTF-8", ["session", hashlib.sha256(b"\xff\xfe").hexdigest()], "not UTF-8"),
                                ("no arguments", [], "the core handler failed"),
                                ("a bad digest argument", ["session", "x"], "the core handler failed"),
                                ("another valid digest argument", ["session", "0" * 64], "do not match")):
        proc = subprocess.run(["python3", "-I", script] + args, input=b"{}", capture_output=True, cwd=str(cwd),
                              env=env, timeout=60)
        out = _core_json(proc.stdout)
        spec = out.get("hookSpecificOutput", {})
        ctx = str(spec.get("additionalContext", "")) if isinstance(spec, dict) else ""
        said = str(out.get("systemMessage", ""))
        if (proc.returncode != 0 or not said.startswith("AIQT core NOT loaded:") or reason not in said
                or "AIQT-CORE-END" in ctx or not ctx.startswith("The AIQT Guardrails core was not loaded:")
                or _json_keys(out) & forbidden):
            failures.append("41i: {} expected exit 0 and a NOT loaded report naming {!r}".format(label, reason))
    core.write_bytes(blob)
    argv = ["python3", "-I", script, "session", digest]
    # A standard input whose writer stays open: the script never reads it, so it ends with the text at once.
    rfd, wfd = os.pipe()
    try:
        held = subprocess.run(argv, stdin=rfd, capture_output=True, cwd=str(cwd), env=env,
                              timeout=CORE_STDIN_BOUND)
        held_ctx = _core_json(held.stdout).get("hookSpecificOutput", {})
        if held.returncode != 0 or not isinstance(held_ctx, dict) or held_ctx.get("additionalContext") != want_ctx:
            failures.append("41i: a stdin left open expected exit 0 with the core text, got rc {}".format(
                held.returncode))
    except subprocess.TimeoutExpired:
        failures.append("41i: a stdin left open expected exit 0 with the core text within {} s; it was still "
                        "running".format(CORE_STDIN_BOUND))
    finally:
        os.close(rfd)
        os.close(wfd)
    closed = subprocess.run(["python3", "-I", "-c", "import os, subprocess, sys; os.close(1); "
                             "sys.exit(subprocess.run(sys.argv[1:], stdin=subprocess.DEVNULL).returncode)"]
                            + argv, capture_output=True, cwd=str(cwd), env=env, timeout=60)
    if closed.returncode != 1:
        failures.append("41i: a closed stdout expected exit 1, got {}".format(closed.returncode))
    gone_rfd, gone_wfd = os.pipe()
    os.close(gone_rfd)
    try:
        gone = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=gone_wfd, stderr=subprocess.PIPE, cwd=str(cwd),
                              env=env, timeout=60)
    finally:
        os.close(gone_wfd)
    if gone.returncode != 1:
        failures.append("41i: a stdout pipe whose reader has gone expected exit 1, got {}".format(gone.returncode))
    if not os.path.exists("/dev/full"):
        skipped.append("41i full-stdout no-/dev/full-on-this-platform")
        skipped.append("41i full-stdout-and-stderr no-/dev/full-on-this-platform")
        return failures
    for label, err in (("a full stdout (/dev/full)", subprocess.PIPE),
                       ("a full stdout and a full stderr (/dev/full)", "full")):
        with open("/dev/full", "wb") as full:
            proc = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=full,
                                  stderr=full if err == "full" else err, cwd=str(cwd), env=env, timeout=60)
        if proc.returncode != 1:
            failures.append("41i: {} expected exit 1, got {}".format(label, proc.returncode))
    return failures


def _packaging_failures(tmp, run_project):
    """Self-test case 38, the two-plugin layout. 38a: an authoring tree with the [skill-plugin] and
    [marketplace] tables renders the marketplace and the skill plugin manifest to spelled-out bytes, the hooks
    plugin manifest declaring the dependency, and packaging_problems finds nothing. 38b: each break of the ruled
    layout, made in the rendered set, is a named problem: a third plugin, a missing plugin, a duplicate, a source
    that resolves nowhere, outside the repository or to the other plugin, a dependency on another name or none,
    a hooks key in the skill plugin and a rendered path under its hooks/ outside the core carrier. 38c: on disk,
    a hand-edited marketplace or skill plugin manifest is --check drift (exit 1), and a hooks/ directory under
    the root of a skill plugin with no core carrier is drift under --check and a refusal (exit 2) in a normal
    run. 38d: malformed tables fail closed (exit 2), a
    [skill-plugin] without a [marketplace] among them. 38e: tables removed, the two files are orphans (exit 1)
    and a write run prunes them. 38f: an adopter tree never gets either file, build_desired() never carries
    them, and the adopter's hooks plugin manifest declares the dependency, on disk and in build_desired(). 38h: run()
    fails closed (exit 2, nothing written) on a layout packaging_problems refuses. 38i: a CRLF marketplace or
    hooks plugin manifest is --check drift and a write run restores the LF bytes. 38j: a hooks plugin manifest
    that is a dangling leaf symlink is exit 2 in both modes, the write creates nothing where it points and leaves a
    stale marketplace.json as it was. 38k: an orphan hooks plugin manifest or marketplace.json that is a dangling
    leaf symlink is exit 2 in both modes and the refused write deletes no other orphan and, for the marketplace,
    leaves a stale hooks plugin manifest as it was. 38l: a dangling symlink file entry under the hooks plugin's
    hooks/ subtree is exit 2 in both modes, and the refused write keeps the link and a stale marketplace.json. 38m:
    an orphan under hooks/ whose name is not UTF-8 is named with a backslash escape on a strict UTF-8 stdout, at
    --check exit 1 for a regular file and exit 2 for a symlink, and a write run prunes the regular one. 38n: each
    of the six other lines run() prints with a path, a problem text or an exception text is printed escaped on a
    strict UTF-8 stdout at exit 2 (two on a tree whose root name is not UTF-8, four from a stand-in). 38o: a FIFO
    at a generated target, a FIFO or a socket orphan under hooks/, and a FIFO or a directory at an orphan
    marketplace.json are exit 2 in both modes, never read, and the refused write keeps the leaf and a stale target.
    38p: hooks/scripts/ symlinked outside the root with the hooks source removed, hooks/scripts/ symlinked inside the
    root, and a stray directory symlink under hooks/ are exit 2 in both modes with nothing written or deleted; an
    empty directory, or one holding only orphans, under hooks/ is --check drift (exit 1) and a write run removes it.
    38g: this repository's own
    manifest renders exactly the ruled identities: the marketplace aiqt listing aiqt and aiqt-hooks, the hooks
    plugin depending on aiqt, both plugin manifests carrying the repository and the Apache-2.0 licence, with no
    problem. The fleet distribution standard of 2026-11-15 adds: in 38b, a marketplace not named as the skill
    plugin and a plugin manifest lacking a standard field are named problems; in 38d, a reserved name prefix in
    any of the three tables and a missing or malformed [plugin] repository or license exit 2; in 38f, an
    adopter's hooks plugin manifest still carries the repository and license."""
    failures = []
    base = tmp / "packaging"
    base.mkdir()
    _build_project_tree(base)
    manifest = base / ".aiqt" / "core" / "hooks" / "manifest.toml"
    plain = manifest.read_text(encoding="utf-8")
    manifest.write_text(plain + _PACKAGING_TAIL, encoding="utf-8")
    rels = (MARKETPLACE_JSON_REL, PLUGIN_JSON_REL, SKILL_PLUGIN_JSON_REL)

    def on_disk():
        return {rel: (base / rel).read_text(encoding="utf-8") for rel in rels if (base / rel).is_file()}

    # 38a.
    if run_project(base, check=False) != 0 or run_project(base, check=True) != 0:
        failures.append("38a: a packaging tree expected a clean generate and a clean --check")
    got = on_disk()
    if got.get(MARKETPLACE_JSON_REL) != _WANT_MARKETPLACE:
        failures.append("38a: marketplace.json expected {!r}, got {!r}".format(
            _WANT_MARKETPLACE, got.get(MARKETPLACE_JSON_REL)))
    if got.get(SKILL_PLUGIN_JSON_REL) != _WANT_SKILL_PLUGIN:
        failures.append("38a: the skill plugin.json expected {!r}, got {!r}".format(
            _WANT_SKILL_PLUGIN, got.get(SKILL_PLUGIN_JSON_REL)))
    if not got.get(PLUGIN_JSON_REL, "").endswith(_WANT_DEPENDENCY):
        failures.append("38a: the hooks plugin.json must end with the dependency {!r}, got {!r}".format(
            _WANT_DEPENDENCY, got.get(PLUGIN_JSON_REL)))
    if len(got) != 3 or packaging_problems(got, "selftest-skill"):
        failures.append("38a: the rendered layout expected no problem, got {!r}".format(
            packaging_problems(got, "selftest-skill") if len(got) == 3 else sorted(got)))

    # 38b. Each break, applied to a copy of the rendered set.
    def market_with(mutate):
        doc = json.loads(_WANT_MARKETPLACE)
        mutate(doc["plugins"])
        return json.dumps(doc, indent=2) + "\n"

    def set_source(plugins, value):
        plugins[0]["source"] = value

    hooks_doc = json.loads(got.get(PLUGIN_JSON_REL, "{}"))
    breaks = (
        ("a third plugin", MARKETPLACE_JSON_REL, market_with(
            lambda p: p.append({"name": "extra", "source": "./plugin/aiqt", "version": "0.1.0"}))),
        ("the skill plugin missing", MARKETPLACE_JSON_REL, market_with(lambda p: p.pop(0))),
        ("the hooks plugin twice", MARKETPLACE_JSON_REL, market_with(lambda p: p.__setitem__(0, dict(p[1])))),
        ("a source that resolves nowhere", MARKETPLACE_JSON_REL,
         market_with(lambda p: set_source(p, "./plugin/missing"))),
        ("a source outside the repository", MARKETPLACE_JSON_REL,
         market_with(lambda p: set_source(p, "./plugin/../../elsewhere"))),
        ("a source to the other plugin", MARKETPLACE_JSON_REL,
         market_with(lambda p: set_source(p, "./plugin/aiqt-hooks"))),
        ("a dependency on another name", PLUGIN_JSON_REL,
         json.dumps(dict(hooks_doc, **{DEPENDENCIES_KEY: ["other"]}), indent=2) + "\n"),
        ("no dependency", PLUGIN_JSON_REL,
         json.dumps({k: v for k, v in hooks_doc.items() if k != DEPENDENCIES_KEY}, indent=2) + "\n"),
        ("a hooks key in the skill plugin", SKILL_PLUGIN_JSON_REL,
         _WANT_SKILL_PLUGIN[:-2] + ',\n  "hooks": "./hooks/hooks.json"\n}\n'),
        ("a rendered path under the skill plugin's hooks/ outside its core carrier",
         SKILL_PLUGIN_ROOT_REL + "/hooks/other.json", '{"hooks": {}}\n'),
        # The fleet distribution standard of 2026-11-15: the marketplace carries the project name (section 1),
        # and each plugin manifest carries repository and license (section 2).
        ("a marketplace not named as the skill plugin", MARKETPLACE_JSON_REL,
         _WANT_MARKETPLACE.replace('"name": "selftest-skill",\n  "owner"', '"name": "selftest-market",\n  "owner"')),
        ("a skill plugin manifest with no license", SKILL_PLUGIN_JSON_REL,
         json.dumps({k: v for k, v in json.loads(_WANT_SKILL_PLUGIN).items() if k != "license"}, indent=2) + "\n"),
        ("a hooks plugin manifest with no repository", PLUGIN_JSON_REL,
         json.dumps({k: v for k, v in hooks_doc.items() if k != "repository"}, indent=2) + "\n"),
        ("a hooks plugin manifest with an empty homepage", PLUGIN_JSON_REL,
         json.dumps(dict(hooks_doc, homepage=""), indent=2) + "\n"),
    )
    for label, rel, text in breaks:
        broken = dict(got, **{rel: text})
        if not packaging_problems(broken, "selftest-skill"):
            failures.append("38b: {} expected a named packaging problem".format(label))

    # 38c. On disk.
    for rel, text in ((MARKETPLACE_JSON_REL, breaks[0][2]), (SKILL_PLUGIN_JSON_REL, _WANT_SKILL_PLUGIN + " ")):
        # The parent is created first: when 38a rendered nothing (a regressed render), this write must still
        # land, so the failure is reported as the named 38a and 38c entries, never an uncaught FileNotFoundError.
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text, encoding="utf-8")
        if run_project(base, check=True) != 1:
            failures.append("38c: a hand-edited {} expected --check exit 1".format(rel))
        if run_project(base, check=False) != 0 or run_project(base, check=True) != 0:
            failures.append("38c: a write run after a hand-edited {} expected it restored".format(rel))
    stray = base / SKILL_PLUGIN_ROOT_REL / "hooks"
    stray.mkdir(parents=True)
    (stray / "hooks.json").write_text('{"hooks": {}}\n', encoding="utf-8")
    # This tree holds no skill source, so no core carrier is rendered and every entry under that hooks/ is a stray.
    if run_project(base, check=True) != 1:
        failures.append("38c: a hooks/ directory under a skill plugin with no core carrier expected --check exit 1")
    if run_project(base, check=False) != 2 or not (stray / "hooks.json").is_file():
        failures.append("38c: a hooks/ directory under a skill plugin with no core carrier expected a normal run "
                        "exit 2, kept")
    shutil.rmtree(stray)
    if run_project(base, check=True) != 0:
        failures.append("38c: the stray hooks/ removed expected --check exit 0")

    # 38d. Malformed tables.
    for label, tail in (
            ("a marketplace with no skill plugin", '\n[marketplace]\nname = "selftest-market"\n'),
            ("a skill plugin with no marketplace", _PACKAGING_TAIL.split("\n[marketplace]")[0] + "\n"),
            ("an unknown skill plugin key", _PACKAGING_TAIL.replace("[marketplace]", 'hooks = "x"\n\n[marketplace]')),
            ("a skill plugin named as the hooks plugin",
             _PACKAGING_TAIL.replace('"selftest-skill"', '"aiqt-selftest-hooks"')),
            ("a non-kebab skill plugin name", _PACKAGING_TAIL.replace('"selftest-skill"', '"Selftest_Skill"')),
            ("a trailing-newline marketplace name",
             _PACKAGING_TAIL.replace('[marketplace]\nname = "selftest-skill"',
                                     '[marketplace]\nname = "selftest-skill\\n"')),
            ("a marketplace that is not a table", '\nmarketplace = "selftest-market"\n'),
            # The fleet distribution standard of 2026-11-15, section 1: reserved name prefixes, each table.
            ("a skill plugin name starting anthropic-",
             _PACKAGING_TAIL.replace('"selftest-skill"', '"anthropic-skill"')),
            # The marketplace must carry the skill plugin's name (packaging_problems), so these two rename both:
            # only the prefix refusal decides them.
            ("a skill plugin and marketplace named cc-plugin-",
             _PACKAGING_TAIL.replace('"selftest-skill"', '"cc-plugin-skill"')),
            ("a skill plugin and marketplace named anthropics-",
             _PACKAGING_TAIL.replace('"selftest-skill"', '"anthropics-skill"'))):
        text = plain + tail
        if label == "a marketplace that is not a table":
            text = 'marketplace = "selftest-market"\n' + plain
        manifest.write_text(text, encoding="utf-8")
        for check in (True, False):
            if run_project(base, check=check) != 2:
                failures.append("38d: {} expected exit 2 (check={})".format(label, check))
    # The [plugin] table under the same standard: a reserved name prefix (section 1), and a repository and an SPDX
    # licence identifier that are present and well formed (section 2). The same tree with the valid values passes.
    for label, old, new in (
            ("a [plugin] name starting claude-", 'name = "aiqt-selftest-hooks"', 'name = "claude-selftest-hooks"'),
            ("no [plugin] repository", 'repository = "https://example.invalid/selftest"\n', ""),
            ("no [plugin] license", 'license = "Apache-2.0"\n', ""),
            ("an empty [plugin] license", 'license = "Apache-2.0"', 'license = ""'),
            ("a [plugin] license in prose", 'license = "Apache-2.0"', 'license = "Apache License 2.0"'),
            ("a [plugin] licence expression", 'license = "Apache-2.0"', 'license = "MIT OR Apache-2.0"'),
            ("a [plugin] license with a trailing newline", 'license = "Apache-2.0"', 'license = "Apache-2.0\\n"'),
            ("a non-https [plugin] repository", 'repository = "https://example.invalid/selftest"',
             'repository = "http://example.invalid/selftest"'),
            ("a [plugin] repository holding a space", 'repository = "https://example.invalid/selftest"',
             'repository = "https://example.invalid/self test"')):
        if old not in plain:
            failures.append("38d: {}: the fixture lost its anchor {!r}".format(label, old))
            continue
        manifest.write_text(plain.replace(old, new) + _PACKAGING_TAIL, encoding="utf-8")
        for check in (True, False):
            if run_project(base, check=check) != 2:
                failures.append("38d: {} expected exit 2 (check={})".format(label, check))
    manifest.write_text(plain + _PACKAGING_TAIL, encoding="utf-8")
    if run_project(base, check=False) != 0 or run_project(base, check=True) != 0:
        failures.append("38d: the valid [plugin] repository and license expected a clean generate and --check")
    manifest.write_text(plain.replace('name = "aiqt-selftest-hooks"', 'name = "aiqt-selftest-hooks; touch x"')
                        + _PACKAGING_TAIL, encoding="utf-8")
    if run_project(base, check=True) != 2:
        failures.append("38d: a [plugin] name holding a second command expected exit 2")

    # 38e. Orphans.
    manifest.write_text(plain + _PACKAGING_TAIL, encoding="utf-8")
    if run_project(base, check=False) != 0:
        failures.append("38e: regeneration before the orphan case expected exit 0")
    manifest.write_text(plain, encoding="utf-8")
    if run_project(base, check=True) != 1:
        failures.append("38e: the two files once undeclared expected --check exit 1 (orphans)")
    if (run_project(base, check=False) != 0 or (base / MARKETPLACE_JSON_REL).exists()
            or (base / SKILL_PLUGIN_JSON_REL).exists()):
        failures.append("38e: a write run must prune the orphan marketplace and skill plugin manifest")

    # 38f. An adopter tree, and build_desired().
    adopt = tmp / "packaging-adopter"
    adopt.mkdir()
    _build_project_tree(adopt, authoring=False)
    adopt_manifest = adopt / ".aiqt" / "core" / "hooks" / "manifest.toml"
    adopt_manifest.write_text(adopt_manifest.read_text(encoding="utf-8") + _PACKAGING_TAIL, encoding="utf-8")
    for check in (False, True):
        if run_project(adopt, check=check) != 0:
            failures.append("38f: an adopter tree with the tables expected exit 0 (check={})".format(check))
    if (adopt / MARKETPLACE_JSON_REL).exists() or (adopt / SKILL_PLUGIN_JSON_REL).exists():
        failures.append("38f: an adopter run must never write the marketplace or the skill plugin manifest")
    # The adopter's hooks plugin.json declares the dependency on the skill plugin, on disk and in build_desired()
    # (the C5 render), as the authoring tree above (38a) does: the hooks plugin carries no copy of the skill, so
    # without the dependency an adopter's user would get no skill and no sign of it.
    try:
        adopt_doc = json.loads((adopt / PLUGIN_JSON_REL).read_text(encoding="utf-8"))
        if not isinstance(adopt_doc, dict) or adopt_doc.get(DEPENDENCIES_KEY) != ["selftest-skill"]:
            failures.append("38f: an adopter's hooks plugin.json must carry {!r}: ['selftest-skill'], got {!r}".format(
                DEPENDENCIES_KEY, adopt_doc))
        # It still carries the standard's repository and license (section 2), in every tree.
        elif (adopt_doc.get("repository"), adopt_doc.get("license")) != ("https://example.invalid/selftest",
                                                                        "Apache-2.0"):
            failures.append("38f: an adopter's hooks plugin.json must carry the repository and license, got "
                            "{!r}".format(adopt_doc))
    except (OSError, ValueError) as exc:
        failures.append("38f: an adopter's hooks plugin.json expected to be readable: {!r}".format(exc))
    try:
        carried = build_desired(adopt, adopt / ".aiqt" / "core" / "hooks")
        if MARKETPLACE_JSON_REL in carried or SKILL_PLUGIN_JSON_REL in carried:
            failures.append("38f: build_desired() must not carry the packaging files (adopter C5)")
        if json.loads(carried.get(PLUGIN_JSON_REL, "{}")).get(DEPENDENCIES_KEY) != ["selftest-skill"]:
            failures.append("38f: build_desired() must render the dependency in an adopter tree (C5)")
    except (ValueError, OSError) as exc:
        failures.append("38f: build_desired expected to succeed: {}".format(exc))

    # 38h. run() judges what it renders with packaging_problems and fails closed on any problem, in both modes,
    # writing nothing: with packaging_problems standing in for a broken layout, the run is exit 2.
    manifest.write_text(plain + _PACKAGING_TAIL, encoding="utf-8")
    if run_project(base, check=False) != 0 or run_project(base, check=True) != 0:
        failures.append("38h: regeneration before the wiring case expected exit 0")
    before = on_disk()
    real_problems = globals()["packaging_problems"]
    globals()["packaging_problems"] = lambda desired, skill_name: ["38h stand-in problem"]
    try:
        (base / MARKETPLACE_JSON_REL).parent.mkdir(parents=True, exist_ok=True)
        (base / MARKETPLACE_JSON_REL).write_text(breaks[0][2], encoding="utf-8")
        for check in (True, False):
            if run_project(base, check=check) != 2:
                failures.append("38h: a layout packaging_problems refuses expected exit 2 (check={})".format(check))
        if (base / MARKETPLACE_JSON_REL).read_text(encoding="utf-8") != breaks[0][2]:
            failures.append("38h: a refused run must write nothing")
    finally:
        globals()["packaging_problems"] = real_problems
    if run_project(base, check=False) != 0 or on_disk() != before:
        failures.append("38h: the real packaging_problems restored expected a clean regeneration")

    # 38i. Line endings are drift: a CRLF marketplace.json or hooks plugin.json is --check exit 1, and a write
    # run restores the LF bytes.
    for rel in (MARKETPLACE_JSON_REL, PLUGIN_JSON_REL):
        if not (base / rel).is_file():
            failures.append("38i: {} expected on disk before the line-ending case".format(rel))
            continue
        lf = (base / rel).read_bytes()
        (base / rel).write_bytes(lf.replace(b"\n", b"\r\n"))
        if run_project(base, check=True) != 1:
            failures.append("38i: a CRLF {} expected --check exit 1".format(rel))
        if run_project(base, check=False) != 0 or (base / rel).read_bytes() != lf:
            failures.append("38i: a write run after a CRLF {} expected the LF bytes restored".format(rel))

    # 38j (red with the leaf probed through Path.stat()): a generated target that is a dangling leaf
    # symlink was read as absent, and the write run created the file it names. Now --check and a write run are
    # exit 2 (cannot evaluate) and nothing is created at the symlink's target.
    # Also changed (red with each target written as the loop reached it): with a stale marketplace.json, which
    # sorts before the hooks plugin manifest, the write run rewrote the marketplace and then refused the leaf
    # symlink (exit 2). Now every target is judged before the first write, so the stale bytes are kept.
    leaf = base / PLUGIN_JSON_REL
    named = base / "38j-named-by-the-link"
    market = base / MARKETPLACE_JSON_REL
    if not leaf.is_file() or not market.is_file():
        failures.append("38j: {} and {} expected on disk before the leaf-symlink case".format(
            PLUGIN_JSON_REL, MARKETPLACE_JSON_REL))
    else:
        kept = leaf.read_bytes()
        market_kept = market.read_bytes()
        stale = market_kept + b"\n"
        market.write_bytes(stale)
        leaf.unlink()
        try:
            os.symlink(str(named), str(leaf))
        except OSError as exc:
            failures.append("NOT RUN: 38j: the dangling leaf symlink could not be planted ({})".format(exc))
        else:
            for check in (True, False):
                if run_project(base, check=check) != 2:
                    failures.append("38j: a dangling leaf symlink at {} expected exit 2 (check={})".format(
                        PLUGIN_JSON_REL, check))
            if os.path.lexists(named):
                failures.append("38j: a write run must not create the file a leaf symlink names")
            if market.read_bytes() != stale:
                failures.append("38j: a write run refused at {} must leave the stale {} as it was, not rewrite "
                                "it first".format(PLUGIN_JSON_REL, MARKETPLACE_JSON_REL))
            leaf.unlink()
        leaf.write_bytes(kept)
        market.write_bytes(market_kept)
        if run_project(base, check=True) != 0:
            failures.append("38j: the restored {} expected --check exit 0".format(PLUGIN_JSON_REL))

    # 38k (red with either orphan probe through Path.stat()): an orphan candidate that is a dangling leaf symlink
    # was read as absent, so it was never named and --check passed it. Now it is exit 2 in both modes (_leaf_exists)
    # and the refused write run deletes no other orphan. (a) the hooks plugin manifest with the hooks source
    # removed; (b) the marketplace once its table is removed. coverage: the restored tree is clean.
    # Also changed in (b) (red with the pending writes done before the orphan scan): a stale hooks plugin manifest,
    # a target this run would rewrite, keeps its bytes when the orphan probe refuses.
    for label, orphan, undeclare, redeclare in (
            ("a", PLUGIN_JSON_REL,
             lambda: (base / ".aiqt" / "core" / "hooks").rename(base / "38k-hooks-away"),
             lambda: (base / "38k-hooks-away").rename(base / ".aiqt" / "core" / "hooks")),
            ("b", MARKETPLACE_JSON_REL,
             lambda: manifest.write_text(plain, encoding="utf-8"),
             lambda: manifest.write_text(plain + _PACKAGING_TAIL, encoding="utf-8"))):
        if run_project(base, check=False) != 0:
            failures.append("38k{}: regeneration before the orphan leaf-symlink case expected exit 0".format(label))
            continue
        cand = base / orphan
        cand_kept = cand.read_bytes()
        others = {rel: (base / rel).read_bytes() for rel in (HOOKS_JSON_REL, SKILL_PLUGIN_JSON_REL)
                  if (base / rel).is_file()}
        cand.unlink()
        named = base / "38k-named-by-the-link"
        try:
            os.symlink(str(named), str(cand))
        except OSError as exc:
            failures.append("NOT RUN: 38k{}: the dangling leaf symlink could not be planted ({})".format(label, exc))
            cand.write_bytes(cand_kept)
            continue
        undeclare()
        pending = base / PLUGIN_JSON_REL if label == "b" else None
        pending_kept = pending.read_bytes() if pending is not None else None
        try:
            if pending is not None:
                pending.write_bytes(pending_kept + b"\n")
            for check in (True, False):
                if run_project(base, check=check) != 2:
                    failures.append("38k{}: an orphan {} that is a dangling leaf symlink expected exit 2 "
                                    "(check={})".format(label, orphan, check))
            if os.path.lexists(named):
                failures.append("38k{}: a write run must not create the file a leaf symlink names".format(label))
            for rel, raw in others.items():
                if not (base / rel).is_file() or (base / rel).read_bytes() != raw:
                    failures.append("38k{}: a refused write run must keep the orphan {} as it was".format(label, rel))
            if pending is not None and pending.read_bytes() != pending_kept + b"\n":
                failures.append("38k{}: a write run refused at the orphan {} must leave the stale {} as it was, not "
                                "rewrite it first".format(label, orphan, PLUGIN_JSON_REL))
        finally:
            if pending is not None:
                pending.write_bytes(pending_kept)
            cand.unlink()
            cand.write_bytes(cand_kept)
            redeclare()
        if run_project(base, check=False) != 0 or run_project(base, check=True) != 0:
            failures.append("38k{}: the restored tree expected a clean regeneration and --check".format(label))

    # 38l, changed (red with the hooks/ walk's file entries not probed by _leaf_exists; red too with the pending
    # writes done before the orphan scan): a symlink file entry no render names under the hooks plugin's hooks/
    # subtree, here a dangling one, was pruned as an orphan: --check exit 1, and a write run rewrote a stale
    # marketplace.json, deleted the link and exited 0. Now both modes are exit 2 before any write or delete, so the
    # link and the stale marketplace are kept. coverage: the restored tree is clean.
    hooks_sub = base.joinpath(*HOOKS_SUBTREE_PARTS)
    if run_project(base, check=False) != 0 or not hooks_sub.is_dir():
        failures.append("38l: regeneration before the hooks/ symlink orphan case expected exit 0 and {}".format(
            hooks_sub))
    else:
        link = hooks_sub / "38l-orphan-link"
        named = base / "38l-named-by-the-link"
        market_kept = market.read_bytes()
        try:
            os.symlink(str(named), str(link))
        except OSError as exc:
            failures.append("NOT RUN: 38l: the dangling symlink under hooks/ could not be planted ({})".format(exc))
        else:
            market.write_bytes(market_kept + b"\n")
            try:
                for check in (True, False):
                    if run_project(base, check=check) != 2:
                        failures.append("38l: a symlink orphan under {} expected exit 2 (check={})".format(
                            "/".join(HOOKS_SUBTREE_PARTS), check))
                if not os.path.lexists(link) or os.path.lexists(named):
                    failures.append("38l: a refused write run must keep the symlink orphan and create nothing where "
                                    "it points")
                if market.read_bytes() != market_kept + b"\n":
                    failures.append("38l: a write run refused at the hooks/ orphan scan must leave the stale {} as it "
                                    "was, not rewrite it first".format(MARKETPLACE_JSON_REL))
            finally:
                if os.path.lexists(link):
                    link.unlink()
                market.write_bytes(market_kept)
        if run_project(base, check=False) != 0 or run_project(base, check=True) != 0:
            failures.append("38l: the restored tree expected a clean regeneration and --check")

    # 38m, changed (red with run()'s lines printed unescaped): an orphan under hooks/ whose name is not UTF-8 is
    # named in the --check drift line, and a symlink one in the exit-2 error line; on a strict UTF-8 standard output
    # each print raised UnicodeEncodeError (a traceback, exit 1) instead. Now each line carries the backslash escape
    # and the exit is the named one (1, then 2). coverage: a write run prunes the regular orphan.
    import io
    from contextlib import redirect_stdout

    def strict_run(check, root=base):
        buf = io.BytesIO()
        out = io.TextIOWrapper(buf, encoding="utf-8", errors="strict")
        try:
            with redirect_stdout(out):
                rc = run(root, check)
                out.flush()
        except UnicodeEncodeError as exc:
            return "raised UnicodeEncodeError: {}".format(exc), ""
        return rc, buf.getvalue().decode("utf-8")
    raw_dir = os.fsencode(str(hooks_sub))
    for label, plant, want_rc in (
            ("a regular orphan", lambda p: open(p, "wb").close(), 1),
            ("a symlink orphan", lambda p: os.symlink(os.fsencode(str(base / "38m-named")), p), 2)):
        path = os.path.join(raw_dir, b"38m-\xff")
        try:
            plant(path)
        except (OSError, ValueError) as exc:
            failures.append("NOT RUN: 38m: {} whose name is not UTF-8 could not be planted ({})".format(label, exc))
            continue
        try:
            rc, text = strict_run(True)
            if rc != want_rc or "38m-\\udcff" not in text:
                failures.append("38m: {} named 38m-\\xff expected --check exit {} naming it escaped on a strict UTF-8 "
                                "stdout (got {!r}: {!r})".format(label, want_rc, rc, text[-300:]))
            if want_rc == 1 and (run_project(base, check=False) != 0 or os.path.lexists(path)):
                failures.append("38m: a write run must prune {} whose name is not UTF-8".format(label))
        finally:
            if os.path.lexists(path):
                os.unlink(path)
    if run_project(base, check=True) != 0:
        failures.append("38m: the restored tree expected a clean --check")

    # 38n, changed (each row red with _shown removed from its one line): the six other lines run() prints with a
    # path, a problem text or an exception text, each made to carry a character that is not UTF-8, on a strict UTF-8
    # standard output. Unescaped, each print raised UnicodeEncodeError: inside a fail-closed try (the source
    # directory line, the directory probe line) the handler then printed the codec's message instead of the refusal,
    # which no longer named the path; outside one (the first try's handler line and the unified-version handler
    # line, each in an except clause, and the layout and unified-version lines) the error left run() as a
    # traceback. Now each is exit 2 naming the escaped text. The source directory
    # and directory probe rows run on a tree whose root name is not UTF-8; the other four take their text from a
    # stand-in, as 38h does.
    raw_tmp = os.fsencode(str(tmp))
    stand_in = "38n-\udcff stand-in"

    def raise_stand_in(*_args, **_kwargs):
        raise ValueError(stand_in)
    source_root = Path(os.fsdecode(os.path.join(raw_tmp, b"38n-\xff-source")))
    probe_root = Path(os.fsdecode(os.path.join(raw_tmp, b"38n-\xff-probe")))
    try:
        (source_root / ".aiqt" / "core").mkdir(parents=True)
        (source_root / ".aiqt" / "core" / "hooks").write_bytes(b"")
        probe_root.mkdir()
        (probe_root / "plugin").write_bytes(b"")
    except (OSError, ValueError) as exc:
        failures.append("NOT RUN: 38n: a tree whose root name is not UTF-8 could not be planted ({})".format(exc))
    else:
        real_authoring = globals()["authoring_tree"]
        real_packaging = globals()["packaging_problems"]
        real_version = globals()["version_alignment_problems"]
        # stubs: the stand-ins for authoring_tree, packaging_problems and version_alignment_problems, None keeping the
        # real function.
        for label, root, stubs, want in (
                ("the source directory line", source_root, (None, None, None),
                 "38n-\\udcff-source/.aiqt/core/hooks is not a directory (cannot evaluate)"),
                ("the first try's handler line", base, (raise_stand_in, None, None),
                 "error: 38n-\\udcff stand-in"),
                ("the layout line", base, (None, lambda desired, skill_name: [stand_in], None),
                 "the two-plugin layout does not hold: 38n-\\udcff stand-in"),
                ("the unified-version handler line", base, (None, None, raise_stand_in),
                 "error: 38n-\\udcff stand-in"),
                ("the unified-version line", base, (None, None, lambda *_a, **_k: [stand_in]),
                 "the unified version does not hold: 38n-\\udcff stand-in"),
                ("the directory probe line", probe_root, (None, None, None),
                 "38n-\\udcff-probe/plugin that is not a directory (cannot evaluate)")):
            globals()["authoring_tree"] = stubs[0] or real_authoring
            globals()["packaging_problems"] = stubs[1] or real_packaging
            globals()["version_alignment_problems"] = stubs[2] or real_version
            try:
                rc, text = strict_run(True, root)
            finally:
                globals()["authoring_tree"] = real_authoring
                globals()["packaging_problems"] = real_packaging
                globals()["version_alignment_problems"] = real_version
            if rc != 2 or want not in text:
                failures.append("38n: {} expected exit 2 naming {!r} on a strict UTF-8 stdout (got {!r}: {!r})".format(
                    label, want, rc, text[-300:]))
    finally:
        for root in (source_root, probe_root):
            if os.path.lexists(root):
                shutil.rmtree(root)
    if run_project(base, check=True) != 0:
        failures.append("38n: the restored tree expected a clean --check")

    # 38o, changed (each row red with _leaf_exists refusing a symlink alone): a leaf that is there but is not a
    # regular file was taken as one. (a) A FIFO at a generated target, the hooks plugin manifest: --check blocked in
    # the read. (b) A FIFO orphan under the hooks plugin's hooks/ subtree and (c) a FIFO at the marketplace once its
    # table is removed were pruned: --check exit 1, and a write run deleted the FIFO and exited 0. (d) A directory at
    # the marketplace once its table is removed: --check exit 1, and a write run rewrote the stale hooks plugin
    # manifest, then failed to delete the directory (exit 2). (e) A socket orphan under the hooks plugin's hooks/
    # subtree was pruned as (b) was (red too with _leaf_exists refusing only a FIFO or a directory). Now each is exit
    # 2 in both modes from the lstat alone, before any read, write or delete: the leaf is kept and so is the stale
    # target. Each run is bounded, so a read blocked on a FIFO is a named failure here, never a hung self-test: once
    # the bound passes, a writer open on the FIFO ends the blocked read.
    import threading

    def bounded_run(check, fifo):
        box = {}

        def body():
            try:
                box["rc"] = run_project(base, check)
            except BaseException as exc:  # reported as the row's result, never lost in the thread
                box["rc"] = "raised {!r}".format(exc)
        worker = threading.Thread(target=body, daemon=True)
        worker.start()
        worker.join(10)
        if not worker.is_alive():
            return box.get("rc")
        try:
            os.close(os.open(str(fifo), os.O_WRONLY | os.O_NONBLOCK))
        except OSError:
            pass
        worker.join(10)
        return "blocked reading {}".format(fifo)

    def plant_fifo(path):
        if not hasattr(os, "mkfifo"):
            raise OSError("no os.mkfifo on this platform")
        os.mkfifo(str(path))

    def plant_dir(path):
        path.mkdir()
        (path / "38o-inside").write_bytes(b"38o\n")

    def plant_socket(path):
        # A socket node made by os.mknod, which needs no privilege on Linux and no bind (so no AF_UNIX path length
        # limit); where mknod cannot make one, a bound AF_UNIX socket, closed once bound (the node stays).
        try:
            os.mknod(str(path), 0o600 | stat.S_IFSOCK)
            return
        except (AttributeError, OSError):
            pass
        import socket
        try:
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        except (AttributeError, OSError) as exc:
            raise OSError("no socket node could be made ({})".format(exc))
        try:
            sock.bind(str(path))
        finally:
            sock.close()
    pj = base / PLUGIN_JSON_REL
    for label, leaf, plant, undeclare in (
            ("a: a FIFO at the generated target {}".format(PLUGIN_JSON_REL), pj, plant_fifo, False),
            ("b: a FIFO orphan under {}".format("/".join(HOOKS_SUBTREE_PARTS)), hooks_sub / "38o-fifo", plant_fifo,
             False),
            ("c: a FIFO at the orphan {}".format(MARKETPLACE_JSON_REL), market, plant_fifo, True),
            ("d: a directory at the orphan {}".format(MARKETPLACE_JSON_REL), market, plant_dir, True),
            ("e: a socket orphan under {}".format("/".join(HOOKS_SUBTREE_PARTS)), hooks_sub / "38o-socket",
             plant_socket, False)):
        if run_project(base, check=False) != 0 or not pj.is_file() or not market.is_file():
            failures.append("38o{}: regeneration before the case expected exit 0".format(label[0]))
            continue
        pj_kept = pj.read_bytes()
        market_kept = market.read_bytes()
        if undeclare:
            # The hooks plugin manifest drops its dependency once the tables are removed: a pending write.
            manifest.write_text(plain, encoding="utf-8")
            stale, stale_bytes = pj, pj_kept
        else:
            stale, stale_bytes = market, market_kept + b"\n"
            market.write_bytes(stale_bytes)
        if leaf.is_file():
            leaf.unlink()
        try:
            try:
                plant(leaf)
            except OSError as exc:
                failures.append("NOT RUN: 38o{}: the leaf could not be planted ({})".format(label, exc))
                continue
            for check in (True, False):
                rc = bounded_run(check, leaf)
                if rc != 2:
                    failures.append("38o{} expected exit 2 (check={}, got {!r})".format(label, check, rc))
                if isinstance(rc, str):
                    break
            if not os.path.lexists(leaf) or leaf.is_file():
                failures.append("38o{}: a refused write run must keep the leaf as it was".format(label))
            if not stale.is_file() or stale.read_bytes() != stale_bytes:
                failures.append("38o{}: a refused write run must leave the stale {} as it was, not rewrite it "
                                "first".format(label, stale.relative_to(base).as_posix()))
        finally:
            if os.path.isdir(leaf) and not os.path.islink(leaf):
                shutil.rmtree(leaf)
            elif os.path.lexists(leaf):
                leaf.unlink()
            if leaf in (pj, market):
                leaf.write_bytes(pj_kept if leaf == pj else market_kept)
            if stale == market:
                market.write_bytes(market_kept)
            manifest.write_text(plain + _PACKAGING_TAIL, encoding="utf-8")
        if run_project(base, check=False) != 0 or run_project(base, check=True) != 0:
            failures.append("38o{}: the restored tree expected a clean regeneration and --check".format(label[0]))

    # 38p, changed (rows a to c red with the hooks/ walk's directory symlinks not refused; row d red with its orphan
    # directories not named or not removed, and red with them removed shallowest first). The walk listed directory
    # entries without judging them, as it did at ea6e923f, and hooks/scripts/ was probed only when a target lay
    # beneath it. (a) hooks/scripts/ symlinked outside the root with the hooks source removed: --check exit 1 naming
    # the other orphans, and a write run deleted them and exited 0, the link never refused. (b) hooks/scripts/
    # symlinked inside the root, holding a stale script and an orphan: exit 0, the script rewritten through the link
    # and the orphan never walked. (c) A stray directory symlink under hooks/ passed both modes. Now each is exit 2
    # in both modes with nothing written or deleted. (d) An empty directory, and a directory holding an orphan file
    # and an empty directory, under hooks/ passed --check and were kept; now --check is exit 1 naming each orphan
    # directory, and a write run removes them (exit 0). coverage: hooks/scripts/, which holds the script, is kept,
    # and every restored tree is clean.
    away = base / "38p-hooks-away"
    src = base / ".aiqt" / "core" / "hooks"
    scripts = hooks_sub / "scripts"
    hooks_json = base / HOOKS_JSON_REL
    for label in ("a", "b", "c"):
        if run_project(base, check=False) != 0 or not scripts.is_dir() or not hooks_json.is_file():
            failures.append("38p{}: regeneration before the case expected exit 0".format(label))
            continue
        market_kept = market.read_bytes()
        hooks_json_kept = hooks_json.read_bytes()
        held = None
        link = scripts
        try:
            if label == "c":
                held = base / "38p-elsewhere"
                held.mkdir()
                link = hooks_sub / "38p-dir-link"
                link.symlink_to(os.path.relpath(held, link.parent))
            else:
                held = tmp / "38p-outside-scripts" if label == "a" else base / "38p-held-scripts"
                shutil.move(str(scripts), str(held))
                link.symlink_to(held if label == "a" else os.path.relpath(held, link.parent))
            (held / "38p-orphan.txt").write_bytes(b"38p\n")
            if label == "a":
                src.rename(away)
            elif label == "b":
                (held / SCRIPT_NAME).write_bytes((held / SCRIPT_NAME).read_bytes() + b"\n")
            if label != "a":
                market.write_bytes(market_kept + b"\n")
            before = {p.name: p.read_bytes() for p in sorted(held.iterdir())}
            for check in (True, False):
                rc, text = strict_run(check)
                if rc != 2 or "is a symlink to a directory under the reserved" not in text:
                    failures.append("38p{}: {} expected exit 2 naming the directory symlink (check={}; got {!r}: "
                                    "{!r})".format(label, link.relative_to(base).as_posix(), check, rc, text[-300:]))
            after = {p.name: p.read_bytes() for p in sorted(held.iterdir())} if held.is_dir() else None
            if after != before or not os.path.islink(link):
                failures.append("38p{}: a refused run must keep the link and every byte beneath it".format(label))
            if label == "a" and (not hooks_json.is_file() or hooks_json.read_bytes() != hooks_json_kept):
                failures.append("38p{}: a refused run must delete no orphan ({} kept)".format(label, HOOKS_JSON_REL))
            if label != "a" and market.read_bytes() != market_kept + b"\n":
                failures.append("38p{}: a refused run must leave the stale {} as it was".format(
                    label, MARKETPLACE_JSON_REL))
        except OSError as exc:
            failures.append("NOT RUN: 38p{}: the fixture could not be planted ({})".format(label, exc))
        finally:
            if os.path.islink(link):
                link.unlink()
            if held is not None and held.is_dir():
                if label == "c":
                    shutil.rmtree(held)
                else:
                    os.unlink(held / "38p-orphan.txt")
                    shutil.move(str(held), str(scripts))
            if away.is_dir():
                away.rename(src)
            market.write_bytes(market_kept)
        if run_project(base, check=False) != 0 or run_project(base, check=True) != 0:
            failures.append("38p{}: the restored tree expected a clean regeneration and --check".format(label))
    hooks_rel = "/".join(HOOKS_SUBTREE_PARTS)
    empty, old = hooks_sub / "38p-empty", hooks_sub / "38p-old"
    try:
        empty.mkdir()
        (old / "inner").mkdir(parents=True)
        (old / "x.txt").write_bytes(b"38p\n")
    except OSError as exc:
        failures.append("NOT RUN: 38pd: the orphan directories could not be planted ({})".format(exc))
    else:
        rc, text = strict_run(True)
        for want in ("orphan directory {}/38p-empty".format(hooks_rel), "orphan directory {}/38p-old;".format(hooks_rel),
                     "orphan directory {}/38p-old/inner".format(hooks_rel), "orphan {}/38p-old/x.txt".format(hooks_rel)):
            if rc != 1 or want not in text:
                failures.append("38pd: --check expected exit 1 naming {!r} (got {!r}: {!r})".format(
                    want, rc, text[-400:]))
        if "orphan directory {}/scripts".format(hooks_rel) in text:
            failures.append("38pd: hooks/scripts/, which holds the script, must not be an orphan directory")
        rc = run_project(base, check=False)
        if rc != 0 or os.path.lexists(empty) or os.path.lexists(old) or not (scripts / SCRIPT_NAME).is_file():
            failures.append("38pd: a write run expected exit 0 removing the orphan directories and keeping "
                            "hooks/scripts/ (got exit {}; 38p-empty there {}, 38p-old there {})".format(
                                rc, os.path.lexists(empty), os.path.lexists(old)))
    finally:
        if os.path.lexists(old):
            shutil.rmtree(old)
        if os.path.lexists(empty):
            os.rmdir(empty)
    if run_project(base, check=True) != 0:
        failures.append("38pd: the restored tree expected a clean --check")

    # 38pe, coverage (red with the directory symlink refused only as a direct child of hooks/, where rows a to c
    # place theirs): a directory symlink one level deeper, hooks/scripts/38p-nested-link to a directory inside the
    # root, is exit 2 in both modes, and the link and the file beneath it are kept.
    nested_held, nested = base / "38p-nested-held", scripts / "38p-nested-link"
    try:
        nested_held.mkdir()
        (nested_held / "38p-orphan.txt").write_bytes(b"38p\n")
        nested.symlink_to(os.path.relpath(nested_held, nested.parent))
    except OSError as exc:
        failures.append("NOT RUN: 38pe: the nested directory symlink could not be planted ({})".format(exc))
    else:
        for check in (True, False):
            rc, text = strict_run(check)
            if rc != 2 or "is a symlink to a directory under the reserved" not in text:
                failures.append("38pe: {} expected exit 2 naming the directory symlink (check={}; got {!r}: "
                                "{!r})".format(nested.relative_to(base).as_posix(), check, rc, text[-300:]))
        if not os.path.islink(nested) or not (nested_held / "38p-orphan.txt").is_file():
            failures.append("38pe: a refused run must keep the nested link and the file beneath it")
    finally:
        if os.path.islink(nested):
            nested.unlink()
        if nested_held.is_dir():
            shutil.rmtree(nested_held)
    if run_project(base, check=True) != 0:
        failures.append("38pe: the restored tree expected a clean --check")

    # 38pf, coverage (red with the orphan-directory test matching a string prefix of a desired path instead of a
    # whole path component): an empty directory hooks/scr, whose name is a string prefix of hooks/scripts/, is an
    # orphan directory under --check (exit 1), and a write run removes it (exit 0).
    prefix_dir = hooks_sub / "scr"
    try:
        prefix_dir.mkdir()
    except OSError as exc:
        failures.append("NOT RUN: 38pf: the directory could not be planted ({})".format(exc))
    else:
        rc, text = strict_run(True)
        want = "orphan directory {}/scr".format(hooks_rel)
        if rc != 1 or re.search(re.escape(want) + r"(?:;|$)", text, re.M) is None:
            failures.append("38pf: --check expected exit 1 naming {!r} (got {!r}: {!r})".format(want, rc, text[-400:]))
        rc = run_project(base, check=False)
        if rc != 0 or os.path.lexists(prefix_dir):
            failures.append("38pf: a write run expected exit 0 removing {} (got exit {}; there {})".format(
                want, rc, os.path.lexists(prefix_dir)))
    finally:
        if os.path.lexists(prefix_dir):
            os.rmdir(prefix_dir)
    if run_project(base, check=True) != 0:
        failures.append("38pf: the restored tree expected a clean --check")

    # 38g. This repository's own manifest.
    real = Path(__file__).resolve().parent.parent / ".aiqt" / "core" / "hooks" / "manifest.toml"
    try:
        plugin, skill, market = load_packaging(real)
        rendered = {MARKETPLACE_JSON_REL: render_marketplace_json(plugin, skill, market),
                    PLUGIN_JSON_REL: render_plugin_json(plugin, (skill["name"],)),
                    SKILL_PLUGIN_JSON_REL: render_skill_plugin_json(plugin, skill)}
        market_doc = json.loads(rendered[MARKETPLACE_JSON_REL])
        names = [p["name"] for p in market_doc["plugins"]]
        if (market["name"], market_doc["name"], names, plugin["name"], skill["name"]) != (
                "aiqt", "aiqt", ["aiqt", "aiqt-hooks"], "aiqt-hooks", "aiqt"):
            failures.append("38g: the repository manifest must render the marketplace aiqt listing "
                            "aiqt and aiqt-hooks, got {!r}".format((market["name"], names)))
        # Both plugin manifests carry the repository and the SPDX licence (standard section 2).
        for rel in (PLUGIN_JSON_REL, SKILL_PLUGIN_JSON_REL):
            doc = json.loads(rendered[rel])
            if (doc.get("repository"), doc.get("license")) != ("https://github.com/jposluns/guardrails",
                                                               "Apache-2.0"):
                failures.append("38g: {} must carry the repository and the Apache-2.0 licence, got {!r}".format(
                    rel, (doc.get("repository"), doc.get("license"))))
        if packaging_problems(rendered, skill["name"]):
            failures.append("38g: the repository layout: {}".format(packaging_problems(rendered, skill["name"])))
    except (ValueError, OSError, TypeError, KeyError) as exc:
        failures.append("38g: the repository manifest must carry the [skill-plugin] and [marketplace] tables "
                        "({!r})".format(exc))
    return failures


def _version_alignment_failures(tmp, run_project):
    """Self-test case 39, the unified version (packaging change 6: checks N1 and N2, and the N5 fixtures at pack
    1.1.1 for the surfaces this generator renders). 39a: version_alignment_problems on rendered sets spelled from
    case 38's bytes. At pack 1.1.1 every file at 1.1.1 holds; the skill plugin at 1.1.0 (its marketplace entry
    carrying no version, so only N1 can name it) is one problem; a marketplace entry at 1.1.0 whose plugin.json is
    also 1.1.0 (so only N2's pack leg can name it) is one problem; at the development pack 1.1.1-dev neither is
    judged, while an entry at 1.1.0 beside its plugin.json at 1.1.1 is still one problem (N2's file leg holds in
    every tree state); an entry with no version is not judged; and pack None cannot be evaluated (ValueError). 39b:
    run() in an authoring tree: the packaging tree at VERSION 1.1.1 with the [plugin] version 1.1.1 generates and
    checks clean; the hooks plugin at 0.7.0 under VERSION 1.1.1 is exit 2 naming both versions in both modes, and
    the same tree at 1.1.1-dev is clean; with version_alignment_problems standing in for a broken render, the run is
    exit 2 in both modes and writes nothing (the wiring), and a skill plugin render at 1.1.0 is exit 2 in both modes
    (N1 judged on the render, not on the source); a render whose pack version was not read is exit 2 in both
    modes and writes nothing (run()'s fail-closed branch)."""
    import io
    from contextlib import redirect_stdout
    failures = []

    def rendered(skill_version="1.1.1", hooks_version="1.1.1", entry_versions=("1.1.1", "1.1.1")):
        market = json.loads(_WANT_MARKETPLACE)
        for entry, version in zip(market["plugins"], entry_versions):
            if version is None:
                entry.pop("version")
            else:
                entry["version"] = version
        skill_doc = json.loads(_WANT_SKILL_PLUGIN)
        skill_doc["version"] = skill_version
        hooks_doc = json.loads(_WANT_SKILL_PLUGIN)
        hooks_doc.update(name="aiqt-selftest-hooks", version=hooks_version, description="Self-test plugin.")
        hooks_doc[DEPENDENCIES_KEY] = ["selftest-skill"]
        return {MARKETPLACE_JSON_REL: json.dumps(market, indent=2) + "\n",
                SKILL_PLUGIN_JSON_REL: json.dumps(skill_doc, indent=2) + "\n",
                PLUGIN_JSON_REL: json.dumps(hooks_doc, indent=2) + "\n"}

    # 39a.
    for label, desired, pack, want in (
            ("every file at 1.1.1 under pack 1.1.1", rendered(), "1.1.1", ()),
            ("the skill plugin at 1.1.0 under pack 1.1.1 (N1)",
             rendered(skill_version="1.1.0", entry_versions=(None, "1.1.1")), "1.1.1",
             (SKILL_PLUGIN_JSON_REL + ": skill plugin version '1.1.0' differs from the pack version '1.1.1'",)),
            ("a marketplace entry at 1.1.0 under pack 1.1.1, its plugin.json at 1.1.0 (N2, pack leg)",
             rendered(hooks_version="1.1.0", entry_versions=("1.1.1", "1.1.0")), "1.1.1",
             (MARKETPLACE_JSON_REL + ": marketplace entry 'aiqt-selftest-hooks' version '1.1.0' differs from the "
              "pack version '1.1.1'",)),
            ("the skill plugin at 1.1.0 under pack 1.1.1-dev", rendered(skill_version="1.1.0",
                                                                       entry_versions=(None, "1.1.1")),
             "1.1.1-dev", ()),
            ("a marketplace entry at 1.1.0, its plugin.json at 1.1.0, under pack 1.1.1-dev",
             rendered(hooks_version="1.1.0", entry_versions=("1.1.1", "1.1.0")), "1.1.1-dev", ()),
            ("a marketplace entry at 1.1.0 beside its plugin.json at 1.1.1, under pack 1.1.1-dev (N2, file leg)",
             rendered(entry_versions=("1.1.1", "1.1.0")), "1.1.1-dev",
             (MARKETPLACE_JSON_REL + ": plugin 'aiqt-selftest-hooks' version '1.1.0' differs from its "
              + PLUGIN_JSON_REL + " version '1.1.1'",)),
            ("no entry version under pack 1.1.1", rendered(entry_versions=(None, None)), "1.1.1", ())):
        try:
            got = version_alignment_problems(desired, pack)
        except ValueError as exc:
            failures.append("39a: {} expected a judgement, raised {!r}".format(label, exc))
            continue
        if len(got) != len(want) or any(not problem.startswith(prefix) for problem, prefix in zip(got, want)):
            failures.append("39a: {} expected {!r}, got {!r}".format(label, list(want), got))
    try:
        version_alignment_problems(rendered(), None)
        failures.append("39a: pack None expected ValueError (the rule cannot be evaluated)")
    except ValueError:
        pass

    # 39b.
    base = tmp / "version-alignment"
    base.mkdir()
    _build_project_tree(base)
    manifest = base / ".aiqt" / "core" / "hooks" / "manifest.toml"
    plain = manifest.read_text(encoding="utf-8")
    if 'version = "0.1.0"' not in plain:
        failures.append("39b: the fixture manifest lost its anchor 'version = \"0.1.0\"'")
        return failures

    def at(plugin_version, pack):
        manifest.write_text(plain.replace('version = "0.1.0"', 'version = "{}"'.format(plugin_version), 1)
                            + _PACKAGING_TAIL, encoding="utf-8")
        (base / PACK_VERSION_REL).write_bytes(pack.encode("ascii") + b"\n")

    def captured(check):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = run(base, check)
        return code, buf.getvalue()

    at("1.1.1", "1.1.1")
    if run_project(base, check=False) != 0 or run_project(base, check=True) != 0:
        failures.append("39b: the packaging tree at VERSION 1.1.1 with the plugin at 1.1.1 expected a clean "
                        "generate and --check")
    at("0.7.0", "1.1.1")
    for check in (True, False):
        code, out = captured(check)
        if code != 2 or "hooks plugin version '0.7.0' differs from the pack version '1.1.1'" not in out:
            failures.append("39b: the hooks plugin at 0.7.0 under VERSION 1.1.1 expected exit 2 naming both "
                            "versions (check={}), got {} {!r}".format(check, code, out))
    at("0.7.0", "1.1.1-dev")
    if run_project(base, check=False) != 0 or run_project(base, check=True) != 0:
        failures.append("39b: the hooks plugin at 0.7.0 under VERSION 1.1.1-dev expected a clean generate and "
                        "--check")
    at("1.1.1", "1.1.1")
    if run_project(base, check=False) != 0:
        failures.append("39b: regeneration before the wiring case expected exit 0")
    before = {rel: (base / rel).read_bytes() for rel in (MARKETPLACE_JSON_REL, SKILL_PLUGIN_JSON_REL)
              if (base / rel).is_file()}
    real_problems = globals()["version_alignment_problems"]
    globals()["version_alignment_problems"] = lambda desired, pack_version, source=None: ["39b stand-in problem"]
    try:
        (base / MARKETPLACE_JSON_REL).write_text("{}\n", encoding="utf-8")
        for check in (True, False):
            code, out = captured(check)
            if code != 2 or "39b stand-in problem" not in out:
                failures.append("39b: a render version_alignment_problems refuses expected exit 2 (check={}), got "
                                "{} {!r}".format(check, code, out))
        if (base / MARKETPLACE_JSON_REL).read_text(encoding="utf-8") != "{}\n":
            failures.append("39b: a refused run must leave the seeded marketplace.json unwritten")
    finally:
        globals()["version_alignment_problems"] = real_problems
    real_render = globals()["render_skill_plugin_json"]
    globals()["render_skill_plugin_json"] = lambda plugin, skill: real_render(dict(plugin, version="1.1.0"), skill)
    try:
        for check in (True, False):
            code, out = captured(check)
            if code != 2 or "skill plugin version '1.1.0' differs from the pack version '1.1.1'" not in out:
                failures.append("39b: a skill plugin rendered at 1.1.0 under VERSION 1.1.1 expected exit 2 naming "
                                "both versions (check={}), got {} {!r}".format(check, code, out))
    finally:
        globals()["render_skill_plugin_json"] = real_render
    # The fail-closed branch of run(): a marketplace rendered while the pack version was not
    # read (resolve_pack_version standing in to return None) is exit 2 in both modes, naming the unread pack
    # version, and leaves the seeded marketplace.json unwritten (the only output read here). Red if that branch
    # passes the render through instead of refusing it.
    real_resolve = globals()["resolve_pack_version"]
    globals()["resolve_pack_version"] = lambda root: None
    try:
        (base / MARKETPLACE_JSON_REL).write_text("{}\n", encoding="utf-8")
        for check in (True, False):
            code, out = captured(check)
            if code != 2 or "the pack version for the unified-version checks was not read" not in out:
                failures.append("39b: a render whose pack version was not read expected exit 2 naming it (check={}), "
                                "got {} {!r}".format(check, code, out))
        if (base / MARKETPLACE_JSON_REL).read_text(encoding="utf-8") != "{}\n":
            failures.append("39b: a run refused for an unread pack version must leave marketplace.json unwritten")
    finally:
        globals()["resolve_pack_version"] = real_resolve
    if run_project(base, check=False) != 0 or {rel: (base / rel).read_bytes() for rel in before} != before:
        failures.append("39b: the real checks and render restored expected a clean regeneration")
    return failures


# The bad-marker loop's NOT RUN discipline (#535's rule: coverage that did not run FAILS the self-test,
# never a silent PASS). Raised ONLY by a planter's fixture-CONSTRUCTION step (an os.symlink or os.mkfifo
# call, or a platform with no os.mkfifo at all), the steps whose failure can mean the runner lacks that
# filesystem support; an ordinary write failure in a planter propagates as itself, so it is never dressed
# as unavailable support (case 23 pins that narrowness red-on-widening). The loop converts this into a
# named NOT RUN entry in `failures`, so an unplantable fixture exits 1, never a skip note beside PASS.
class _FixtureUnavailable(Exception):
    pass


# Termination of the SUITE ITSELF is disclosed, not handled: an outer SIGTERM or SIGKILL aimed
# at this suite ends it WITHOUT the in-suite kill, reap and verified-removal cleanup (no SIGTERM
# handler is installed; the earlier SIGTERM-to-exception translation could itself be interrupted
# by a second SIGTERM during the final cleanup, before its handler restore and its re-delivery,
# so it was REMOVED rather than hardened), and a bounded child running in its own session
# survives such an outer kill. The child's time bound is enforced by THIS suite's communicate
# call, never by anything in the child itself, so once the suite is gone the orphan is NOT
# limited to that bound: it runs until its own code exits (the fixtures sleep 40s, but a
# BLOCKED child need never exit) or until another supervisor kills it. A parent-death signal
# for the child (the Linux prctl PR_SET_PDEATHSIG) is a possible LATER layer for that residue;
# it is not built here.
# An interruption of the suite DURING a spawn, before the child handle is stored, is the
# same residual shape, with one sharpening: ONLY where the platform has os.killpg does a
# TOP-LEVEL child run in its OWN session and process group, so a kill of this suite's
# process group, or a terminal interrupt, does NOT reach it; it survives until it exits by
# itself (a BLOCKED child need never exit) or until a supervisor signals its session or
# its pid. WITHOUT os.killpg a top-level child shares this suite's session and process
# group, so a group kill or terminal interrupt DOES reach it. A NESTED suite's children
# share their driver's process group, so an outer group kill reaches those. (Disclosed at
# _run_bounded; the earlier mask and handle-publication mechanisms for that window were
# removed as unprovable.)


# The DEFAULT hard bound on a self-test child interpreter: a healthy child finishes in well under a
# second; the nested-suite children of cases 22 and 23 pass a longer bound derived from this one,
# because each runs this whole suite again. A child that exceeds its bound is killed together with its
# whole process group where one was created (the platform has os.killpg and the suite is top level;
# otherwise only the direct child is killed), only the group LEADER is reaped by the suite, and the
# kill is reported as a failure attributed to the BOUND: the child may be
# blocked (as a regression reopening the FIFO marker read would be) or merely slower than the bound.
# Recursion suppression for the nested suites is the explicit self_test_main(_nested=True) argument
# their code text passes; it is never read from inherited environment, so no ambient variable can
# silently remove coverage while the PASS line still claims it ran.
_CHILD_TIMEOUT = 120

# The bounded reap inside the staged cleanup of _run_bounded: the pipes of a killed child are
# drained for at most _REAP_DRAIN_BOUND seconds, then the child is re-killed and waited for at
# most _REAP_WAIT_BOUND more; a child still unreaped after both bounds is a NAMED failure left
# to init, never an unbounded wait. Case 27 PINS the drain bound (the exhausted-reap vector
# records the timeout argument the drain carried), so an unbounded drain cannot come back
# silently.
_REAP_DRAIN_BOUND = 10
_REAP_WAIT_BOUND = 10


def self_test_main(_nested=False):
    # _nested=True is passed ONLY by the code text of the case-22, case-23 and case-29 child
    # drivers, so a nested suite skips cases 22 to 29 instead of recursing; it is an explicit
    # internal argument, never an inherited environment variable.
    import io
    import shutil
    import signal
    import stat
    import subprocess
    import tempfile
    import time
    from contextlib import redirect_stdout

    def run_quiet(root, check):
        # The plugin-surface cases build manifests with no project control, so they pass project_ids=().
        with redirect_stdout(io.StringIO()):
            return run(root, check, project_ids=())

    def run_project(root, check):
        # The project-settings cases run with run()'s OWN default project ids, as main() does.
        with redirect_stdout(io.StringIO()):
            return run(root, check)

    try:
        tmp = Path(tempfile.mkdtemp(prefix="aiqt-gen-hooks-selftest-"))
    except OSError as exc:
        print("SELF-TEST ERROR: no writable temporary directory: {}".format(exc), file=sys.stderr)
        return 2
    failures = []
    skipped = []
    _case24_ran = False

    def _exc_text(exc):
        # Render an exception for a diagnostic WITHOUT trusting it: __str__ and
        # __repr__ are exception-authored code and either can raise, which inside a
        # cleanup handler would replace the original exception or skip the later
        # stages. A failing render falls back to the repr, a failing repr to the type
        # name, and a failing type-name render to a constant, so building a diagnostic
        # can never itself fail. The result is ALWAYS an exact built-in str:
        # str.__str__ copies a subclass's character data without calling any of the
        # subclass's own methods, so a render that legally returns a str SUBCLASS
        # whose own __str__ or __format__ raises cannot escape later, when the
        # diagnostic that embeds this text is itself formatted (case 27 holds this
        # with vectors whose __str__ and __repr__ raise, one whose __str__ returns
        # exactly such a subclass, and one whose __str__ raises while its __repr__
        # returns such a subclass, so the str fallback AND the repr fallback are
        # both normalized).
        try:
            return str.__str__(str(exc))
        except BaseException:
            pass
        try:
            return str.__str__(repr(exc))
        except BaseException:
            pass
        try:
            return str.__str__("<unrenderable {} instance>".format(type(exc).__name__))
        except BaseException:
            return "<unrenderable exception>"

    class _Observed(str):
        # A named failure entry that carries its PROVENANCE: the stage that recorded it
        # and the exception object that originated it (None where no exception did). A
        # vector that injects a fault removes an entry ONLY through that provenance
        # (_split_injected below), never by the entry's text, so a genuine failure whose
        # message happens to contain an injected token stays a failure.
        def __new__(cls, text, stage, origin):
            entry = str.__new__(cls, text)
            entry.stage = stage
            entry.origin = origin
            return entry

    def _observe(text, stage, origin=None):
        failures.append(_Observed(text, stage, origin))

    def _split_injected(added, injected, stages):
        # The ONLY way a vector removes entries it caused from the failure list: an entry
        # is SUPPRESSED only when it was recorded at one of the vector's declared stages
        # AND its originating exception IS (identity, never equality or message text) one
        # of the exception objects the vector itself created and recorded when each fired.
        # Every other entry stays a failure whatever its text. Returns (suppressed, kept).
        suppressed = []
        kept = []
        for entry in added:
            origin = getattr(entry, "origin", None)
            if (getattr(entry, "stage", None) in stages and origin is not None
                    and any(origin is fault for fault in injected)):
                suppressed.append(entry)
            else:
                kept.append(entry)
        return suppressed, kept

    def _mutate(root, old, new):
        """Rewrite the built manifest in place to inject one fault, then the run must fail closed."""
        mpath = root / ".aiqt" / "core" / "hooks" / "manifest.toml"
        text = mpath.read_text(encoding="utf-8")
        if old not in text:
            failures.append("self-test setup: {!r} not found in manifest".format(old))
        mpath.write_text(text.replace(old, new), encoding="utf-8")

    def _rmtree_verified(path, what):
        # Removal is VERIFIED, never best effort: after shutil.rmtree, absence is proven by
        # os.lstat raising FileNotFoundError, and ANY other lstat error is a named failure
        # (an unverifiable removal is never a silent success). A failed first attempt
        # restores owner permissions on the entries this suite itself created (a chmod-0
        # fixture from case 5 or 10 can survive an exception raised between plant and
        # restore) and retries once; the repair never follows a symlink: the ROOT is
        # walked only when the verification lstat confirms it is a directory (os.walk
        # FOLLOWS a root symlink even though it does not descend symlinked
        # subdirectories, so a root that is a symlink is unlinked and never walked,
        # also when that unlink fails, which is a named failure), and every interior
        # entry is CLASSIFIED with os.lstat: a symlink is unlinked, only an entry lstat
        # confirms is a directory is chmodded, and an entry lstat CANNOT classify is a
        # NAMED failure left alone, never a chmod, which could follow a link planted
        # where a directory stood. So nothing OUTSIDE this tree is ever touched, up to
        # one stated residual race: between the lstat and the chmod (or the walk) the
        # entry could be REPLACED by a symlink; this suite does not close that window (a
        # directory-descriptor fchmod would, at the cost of platform-specific O_NOFOLLOW
        # and O_DIRECTORY semantics). A tree still present after the retry is a NAMED
        # failure.
        path = str(path)

        def _repair(entry):
            try:
                entry_stat = os.lstat(entry)
            except OSError as exc:
                _observe("{}: removal repair could not classify the entry {} ({}); "
                         "an unclassifiable entry is a named failure left alone, "
                         "never chmodded through a possible symlink"
                         .format(what, entry, _exc_text(exc)), "removal classify", exc)
                return
            try:
                if stat.S_ISLNK(entry_stat.st_mode):
                    os.unlink(entry)
                elif stat.S_ISDIR(entry_stat.st_mode):
                    os.chmod(entry, 0o700)
            except OSError:
                pass

        for attempt in (0, 1):
            try:
                shutil.rmtree(path)
            except OSError:
                pass
            try:
                root_stat = os.lstat(path)
            except FileNotFoundError:
                return True
            except OSError as exc:
                _observe("{}: removal of the temporary tree {} could not be verified "
                         "({}); only a confirmed absence counts as removed, so an "
                         "unverifiable removal is a named failure, never a silent "
                         "success".format(what, path, _exc_text(exc)),
                         "removal verify", exc)
                return False
            if attempt == 0:
                # The retry repair walks ONLY a root this verification lstat confirms
                # is a directory: os.walk FOLLOWS a symlink given as its top argument
                # (it refuses only to descend into symlinked SUBdirectories), so
                # walking a root that is, or has become, a symlink would carry the
                # chmod repair into an OUTSIDE tree. A root classified as a symlink is
                # unlinked and NEVER walked, also when that unlink fails (a named
                # failure); any other non-directory root is left to the retry (nothing
                # to chmod, nothing to walk).
                if stat.S_ISLNK(root_stat.st_mode):
                    try:
                        os.unlink(path)
                    except OSError as exc:
                        _observe("{}: the root {} of the tree to remove is a "
                                 "symlink that could not be unlinked ({}); a "
                                 "root symlink is never walked (os.walk would "
                                 "follow it into an outside tree), so the "
                                 "leftover link is a named failure, never a "
                                 "traversal".format(what, path, _exc_text(exc)),
                                 "removal root unlink", exc)
                        return False
                    continue
                if not stat.S_ISDIR(root_stat.st_mode):
                    continue
                try:
                    os.chmod(path, 0o700)
                except OSError:
                    pass
                for dirpath, dirnames, _filenames in os.walk(path):
                    for name in dirnames:
                        _repair(os.path.join(dirpath, name))
        failures.append("{}: the temporary tree {} was not removed; a tree left behind is a "
                        "named failure, never a silent success".format(what, path))
        return False

    def _confirmed_absent(path, what):
        # Only a CONFIRMED absence (FileNotFoundError from lstat) counts as removed; any
        # other lstat error is a cannot-verify, recorded as a NAMED failure.
        try:
            os.lstat(str(path))
        except FileNotFoundError:
            return True
        except OSError as exc:
            _observe("{}: could not verify that {!r} is gone ({}); an unverifiable "
                     "absence is a named failure, never a silent success"
                     .format(what, path, _exc_text(exc)), "absence confirm", exc)
        return False

    def _require_absent(path, what, message):
        # Required ABSENCE is proven the same way: only FileNotFoundError from lstat is
        # absence. Presence appends the caller's message, and an lstat error that leaves
        # the absence UNVERIFIABLE is its own named failure, never a silent pass (a bare
        # lexists would treat exactly that error as absence).
        try:
            os.lstat(str(path))
        except FileNotFoundError:
            return
        except OSError as exc:
            _observe("{}: could not verify that {!r} is absent ({}); an "
                     "unverifiable absence is a named failure, never a silent "
                     "success".format(what, path, _exc_text(exc)), "absence verify", exc)
            return
        failures.append(message)

    tools_dir = str(Path(__file__).resolve().parent)

    def _run_bounded(label, code_text, timeout=_CHILD_TIMEOUT, timeout_is_failure=True):
        # Run a small driver in a fresh isolated interpreter under a hard bound, so a case that
        # could BLOCK (the FIFO marker open) or must be observed from outside (cases 22 to 27)
        # is a reported failure on regression, never a hang. A top-level driver starts its own
        # session where the platform has os.killpg (otherwise only the direct child can be
        # killed), and its TMPDIR is a private directory under the tmp dir of this suite. On
        # timeout, and on ANY other exception out of the guarded region below (an OSError or a
        # KeyboardInterrupt from communicate included), the STAGED cleanup runs: group or
        # direct kill, bounded reap, the close of each pipe, verified removal. Each stage is
        # guarded on its own against ANY exception (an interruption raised INSIDE a stage
        # included), so a failing stage becomes a NAMED failure entry and every later stage
        # still runs; the ORIGINAL exception is then re-raised, never replaced by a
        # secondary cleanup failure (cases 25 to 27 hold this, and nothing falls through to
        # the UNBOUNDED wait inside Popen.__exit__). Disclosed, not covered: an interruption
        # delivered BETWEEN two stage guards (in the glue between them) still skips the
        # later stages; only one raised inside a guarded stage is contained. DISCLOSED,
        # not covered, the spawn window too: an interruption delivered DURING the spawn,
        # before the child handle is stored in proc, can leave that child running with
        # no handle for the staged cleanup to kill. ONLY where the platform has
        # os.killpg is a TOP-LEVEL child started in its OWN session and process group
        # (start_new_session is gated on the same group flag below); there a kill of
        # this suite's process group, or a terminal interrupt, does NOT reach it: it
        # survives until it exits by itself (a BLOCKED child need never exit; no
        # lifetime bound is claimed) or until a supervisor signals its session or its
        # pid. WITHOUT os.killpg a top-level child shares this suite's session and
        # process group (start_new_session=False), so a group kill or terminal
        # interrupt DOES reach it. A NESTED
        # suite's children share their driver's process group, so an outer group kill
        # reaches those. Earlier rounds tried to close that window with
        # a signal mask around the spawn and a Popen subclass publishing the handle from
        # inside __init__; each mechanism left a narrower uncovered window of its own
        # (the mask was set before its restoring try was entered, the publication still
        # trailed the fork by a Python-level assignment), so both were REMOVED in favour
        # of this honest disclosure: the suite keeps only what it can prove. Stage 1
        # signals only a child whose returncode is still None, which narrows, not
        # eliminates, the hazard of signalling a pid the kernel may have reused (CPython
        # itself can reap a child and still leave returncode None in rare internal
        # races). Only the group LEADER (the direct
        # child) is reaped here; other group members are reparented to and reaped by init or
        # the nearest subreaper. A NESTED suite keeps its drivers in its own process group,
        # so a top-level group kill reaches them too. Residuals, disclosed: a descendant that
        # starts its OWN session or moves itself to another process group (os.setpgid,
        # start_new_session) leaves the group and survives the group kill (no driver here
        # does either); and a NORMAL child exit kills nothing beyond the child itself, so a
        # same-group descendant left behind by a cleanly exiting child would outlive
        # _run_bounded (no driver here leaves one). Returns (exit code, combined output); a
        # child-TMPDIR or spawn failure appends its own named failure and returns (None, "");
        # a timeout appends one too and returns (None, "") unless timeout_is_failure=False
        # (case 24 expects its timeout), where it returns (None, "timeout: " + how the kill
        # went).
        try:
            child_tmp = tempfile.mkdtemp(prefix="bounded-child-", dir=str(tmp))
        except OSError as exc:
            failures.append("{}: could not create the child TMPDIR ({}); a creation failure "
                            "is a named failure, never a traceback".format(label, exc))
            return None, ""
        child_env = dict(os.environ)
        child_env["TMPDIR"] = child_tmp
        group = hasattr(os, "killpg") and not _nested
        proc = None

        def _cleanup_stages(kill):
            # The staged cleanup, shared by EVERY exit from the guarded region below. Each
            # stage is guarded on its own against ANY exception (an interruption raised
            # inside the stage included): a failing stage becomes a NAMED failure entry and
            # the remaining stages still run, so no secondary failure here can replace an
            # exception propagating through the caller. An interruption delivered BETWEEN
            # two guards still skips the later stages; that gap is disclosed above, not
            # covered. Returns True only when the group kill actually happened, so no
            # caller claims a group kill that did not. Every named entry carries its stage
            # and the exception that originated it (_observe), so case 27 can tell the
            # faults it injected from a genuine failure by identity, never by text.
            pid = getattr(proc, "pid", None)
            group_killed = False
            # Stage 1: kill the whole process group where one was created, otherwise the
            # direct child, and ONLY while the child is unreaped (returncode is None), which
            # NARROWS, not eliminates, the reused-pid hazard (CPython itself can reap a
            # child and still leave returncode None in rare internal races). A kill that itself
            # fails is a NAMED failure.
            if kill and proc is not None and pid is not None and proc.returncode is None:
                if group:
                    try:
                        os.killpg(pid, signal.SIGKILL)
                        group_killed = True
                    except OSError:
                        pass
                    except BaseException as exc:
                        _observe("{}: cleanup stage 1: the group kill of the child "
                                 "(pid {}) failed ({}); a kill failure is a named "
                                 "failure, never an exception replacing the original"
                                 .format(label, pid, _exc_text(exc)),
                                 "stage 1 group kill", exc)
                if not group_killed:
                    try:
                        proc.kill()
                    except BaseException as exc:
                        _observe("{}: cleanup stage 1: the direct kill of the child "
                                 "(pid {}) failed ({}); a kill failure is a named "
                                 "failure, never an exception replacing the original"
                                 .format(label, pid, _exc_text(exc)),
                                 "stage 1 direct kill", exc)
            # Stage 2: bounded reap: drain the pipes for at most _REAP_DRAIN_BOUND seconds,
            # then re-kill and wait at most _REAP_WAIT_BOUND more; a child still unreaped
            # after both bounds is a NAMED failure left to init, never an unbounded wait.
            # The unreaped entry's origin is the exception that ended the bounded wait
            # (None when the wait returned or never ran).
            if kill and proc is not None and pid is not None and proc.returncode is None:
                reap_origin = None
                try:
                    proc.communicate(timeout=_REAP_DRAIN_BOUND)
                except subprocess.TimeoutExpired:
                    try:
                        proc.kill()
                    except BaseException as exc:
                        _observe("{}: cleanup stage 2: the re-kill of the child "
                                 "(pid {}) failed ({}); a re-kill failure is a "
                                 "named failure, never a silent pass"
                                 .format(label, pid, _exc_text(exc)),
                                 "stage 2 re-kill", exc)
                    try:
                        proc.wait(timeout=_REAP_WAIT_BOUND)
                    except subprocess.TimeoutExpired as exc:
                        reap_origin = exc
                    except BaseException as exc:
                        reap_origin = exc
                        _observe("{}: cleanup stage 2: the bounded wait failed "
                                 "({}); a wait failure is a named failure, and "
                                 "the unreaped check below still runs"
                                 .format(label, _exc_text(exc)), "stage 2 wait", exc)
                except BaseException as exc:
                    _observe("{}: cleanup stage 2: the {}s pipe drain failed ({}); a "
                             "drain failure is a named failure, and the bounded wait "
                             "below still collects the child where it can"
                             .format(label, _REAP_DRAIN_BOUND, _exc_text(exc)),
                             "stage 2 drain", exc)
                    try:
                        proc.wait(timeout=_REAP_WAIT_BOUND)
                    except subprocess.TimeoutExpired as exc:
                        reap_origin = exc
                    except BaseException as exc:
                        reap_origin = exc
                        _observe("{}: cleanup stage 2: the bounded wait failed "
                                 "({}); a wait failure is a named failure, and "
                                 "the unreaped check below still runs"
                                 .format(label, _exc_text(exc)), "stage 2 wait", exc)
                if proc.returncode is None:
                    _observe("{}: cleanup stage 2: the child (pid {}) was not reaped "
                             "within the {}s drain and {}s wait bounds; an unreaped "
                             "child is a named failure left to init, never an "
                             "unbounded wait".format(label, pid,
                                                     _REAP_DRAIN_BOUND,
                                                     _REAP_WAIT_BOUND),
                             "stage 2 unreaped", reap_origin)
            # Stage 3: close each pipe on its OWN guard, so a failing stdout close never
            # skips the stderr close (communicate already closed both on the healthy path,
            # where closing again is a no-op).
            if proc is not None:
                for stream_name in ("stdout", "stderr"):
                    stream = getattr(proc, stream_name, None)
                    if stream is not None:
                        try:
                            stream.close()
                        except BaseException as exc:
                            _observe("{}: cleanup stage 3: the {} close failed ({}); "
                                     "a close failure is a named failure and the "
                                     "other pipe is still closed"
                                     .format(label, stream_name, _exc_text(exc)),
                                     "stage 3 close", exc)
            # Stage 4: verified removal of the child TMPDIR; an OSError inside is named by
            # the helper itself, and ANY other exception out of it (an interruption
            # included) is named HERE, so the removal can neither replace the original
            # exception nor skip a caller that follows.
            try:
                _rmtree_verified(child_tmp, label)
            except BaseException as exc:
                _observe("{}: cleanup stage 4: the verified removal of the child "
                         "TMPDIR raised {}; a removal fault is a named failure, "
                         "never an exception replacing the original"
                         .format(label, _exc_text(exc)), "stage 4 removal", exc)
            return group_killed

        try:
            # The spawn window is DISCLOSED above, not covered: an interruption landing
            # inside Popen() or at this assignment, before proc holds the handle, leaves
            # a child the staged cleanup cannot kill. Only where the platform has
            # os.killpg is a top-level child in its OWN session and process group,
            # which a kill of this suite's group or a terminal interrupt does not
            # reach: it survives until it exits by itself (a BLOCKED child need never
            # exit) or until a supervisor signals its session or its pid; without
            # os.killpg, and in a nested suite, the child shares its driver's group.
            proc = subprocess.Popen(
                [sys.executable, "-I", "-B", "-c", code_text],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                env=child_env, start_new_session=group)
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            group_killed = _cleanup_stages(kill=True)
            how = ("killed with its whole process group" if group_killed else
                   "killed (the direct child only: no process group was created, or the "
                   "group kill failed)")
            if timeout_is_failure:
                failures.append("{}: the bounded child exceeded its {}s bound and was {}; "
                                "exceeding the bound is a reported failure, never a hang"
                                .format(label, timeout, how))
                return None, ""
            return None, "timeout: " + how
        except OSError as exc:
            _cleanup_stages(kill=True)
            if proc is None:
                # The spawn itself failed: proc is None, so the kill, reap and close
                # stages were all skipped (each is gated on a recorded handle; an
                # exec-failed child is reaped INSIDE Popen itself) and only the
                # removal stage ran. The diagnostic renders through _exc_text, so an
                # exception whose own render raises, or returns a raising str
                # subclass, still becomes a named failure.
                _observe("{}: could not launch the bounded child ({})"
                         .format(label, _exc_text(exc)), "launch", exc)
                return None, ""
            raise
        except BaseException:
            # A KeyboardInterrupt or any other non-timeout exception inside the guarded
            # region: the staged cleanup kills and reaps the recorded child (cases 26
            # and 27 exercise this path), then the ORIGINAL exception re-raises. With no
            # recorded handle (the DISCLOSED spawn window above) there is nothing to
            # kill or close (the kill, reap and close stages are all gated on the
            # recorded handle); only the removal stage still runs.
            _cleanup_stages(kill=True)
            raise
        _cleanup_stages(kill=False)
        return proc.returncode, out + err

    def _pid_gone(pid):
        # A SIGKILLed process may stay visible as a ZOMBIE until its reaper collects it (the
        # case-24 grandchild is reparented to init or to the nearest subreaper), so a zombie
        # counts as killed: it runs no code and holds no descriptor.
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        except OSError:
            return False
        try:
            with open("/proc/{}/stat".format(pid), "rb") as fh:
                return fh.read().rsplit(b")", 1)[1].split()[:1] == [b"Z"]
        except (OSError, IndexError):
            return False

    def _wait_pid_gone(pid, bound):
        deadline = time.monotonic() + bound
        while time.monotonic() < deadline:
            if _pid_gone(pid):
                return True
            time.sleep(0.1)
        return _pid_gone(pid)

    try:
        # 1. Conformant manifest: generate, then --check is drift-clean.
        good = tmp / "good"
        good.mkdir()
        _build_tree(good)
        if run_quiet(good, check=False) != 0:
            failures.append("conformant tree: generation expected exit 0")
        if run_quiet(good, check=True) != 0:
            failures.append("conformant tree: regeneration expected drift-clean exit 0")
        for rel in (HOOKS_JSON_REL, SCRIPT_REL, PLUGIN_JSON_REL):
            if not (good / rel).is_file():
                failures.append("conformant tree: expected generated file {}".format(rel))

        # 1b. Every rendered launcher runs isolated: args[0] is "-I", before the script path, so a
        #     sibling file cannot shadow a stdlib import and neuter the hook. A regression in the
        #     generator (dropping the flag or misplacing it) fails the generator's own self-test.
        try:
            rendered = json.loads((good / HOOKS_JSON_REL).read_text(encoding="utf-8"))
            entries = [h for event in rendered["hooks"].values() for e in event for h in e["hooks"]]
            if not entries:
                failures.append("isolation invariant: no rendered hook entries to check")
            for h in entries:
                if h.get("args", [None])[0] != "-I":
                    failures.append("isolation invariant: launcher args[0] must be '-I', got {!r}"
                                    .format(h.get("args")))
        except (OSError, ValueError, KeyError, IndexError) as exc:
            failures.append("isolation invariant: could not read rendered hooks.json: {}".format(exc))

        # 2. Drift in hooks.json, and an orphan under the plugin hooks/, are caught.
        target = good / HOOKS_JSON_REL
        target.write_text(target.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        if run_quiet(good, check=True) != 1:
            failures.append("drifted hooks.json expected exit 1")
        if run_quiet(good, check=False) != 0 or run_quiet(good, check=True) != 0:
            failures.append("regeneration after drift expected a clean reconcile")
        stray = good.joinpath(*HOOKS_SUBTREE_PARTS) / "stray.txt"
        stray.write_text("stray\n", encoding="utf-8")
        if run_quiet(good, check=True) != 1:
            failures.append("orphan under the plugin hooks/ expected exit 1")
        stray.unlink()

        # 2b. A skills/ tree under the hooks plugin (which now carries no copy of the skill; a leftover from an
        #     earlier release is tools/gen_skill.py's to judge) never belongs to this generator: a planted
        #     skills/aiqt/SKILL.md survives a write run byte for byte and is not reported as drift by --check.
        #     Red if the orphan prune widens from hooks/ to the plugin root (the same file under hooks/ is
        #     pruned and reported, case 2), or if this generator starts to render or compare skills/.
        planted = good.joinpath(*PLUGIN_ROOT_PARTS, "skills", "aiqt", "SKILL.md")
        planted.parent.mkdir(parents=True)
        planted.write_bytes(b"---\nname: aiqt\n---\nowned by gen_skill\n")
        if run_quiet(good, check=False) != 0 or run_quiet(good, check=True) != 0:
            failures.append("a skills/aiqt/SKILL.md beside hooks/ expected a clean reconcile (gen_hooks never "
                            "owns skills/)")
        if not planted.is_file() or planted.read_bytes() != b"---\nname: aiqt\n---\nowned by gen_skill\n":
            failures.append("a gen_hooks write run must never prune or rewrite the plugin skills/ tree")
        shutil.rmtree(good.joinpath(*PLUGIN_ROOT_PARTS, "skills"))

        # 3. An unknown corpus-id in the manifest fails closed.
        badid = tmp / "badid"
        badid.mkdir()
        _build_tree(badid, cid="nosuch1")
        if run_quiet(badid, check=True) != 2:
            failures.append("unknown corpus-id expected exit 2 (fail-closed)")

        # 4. An empty residue fails closed.
        badres = tmp / "badres"
        badres.mkdir()
        _build_tree(badres, residue="")
        if run_quiet(badres, check=True) != 2:
            failures.append("empty residue expected exit 2 (fail-closed)")

        # 5. An unreadable .aiqt/core/hooks/ fails closed. Skipped where the runner can still read a
        #    chmod-0 dir (root/DAC-bypass), observed via os.access, as in conformance.py. This skip is NOT
        #    the bad-marker loop's NOT RUN failure: there the fixture's CONSTRUCTION fails, an anomaly on
        #    every supported runner; here the fixture is PLANTED (chmod 0 succeeded) and the runner's own
        #    identity defeats its semantics: no chmod-based fixture can make this path unreadable to a
        #    DAC-bypassing runner (root is one such identity), and simulating the refusal in-process would
        #    exercise the simulation, not the generator's own filesystem handling, so a failure here
        #    would turn every DAC-bypassing runner permanently red (conformance.py, gen_gensrc.py and
        #    gen_first_pin_demo.py keep the same deliberate skip).
        unread = tmp / "unread"
        unread.mkdir()
        _build_tree(unread)
        hooks_src = unread / ".aiqt" / "core" / "hooks"
        os.chmod(hooks_src, 0)
        if os.access(hooks_src, os.R_OK):
            skipped.append("5 unreadable-hooks-src")
        else:
            if run_quiet(unread, check=True) != 2:
                failures.append("unreadable .aiqt/core/hooks/ expected exit 2 (fail-closed)")
        os.chmod(hooks_src, 0o755)  # restore so cleanup can remove it

        # 5b. A .aiqt/core/hooks that is there but is not a directory fails closed (exit 2) in write mode
        #     with the generated surface kept, never read as an absent manifest that prunes it as orphans.
        nondir = tmp / "nondir"
        nondir.mkdir()
        _build_tree(nondir)
        run_quiet(nondir, check=False)
        nondir_src = nondir / ".aiqt" / "core" / "hooks"
        shutil.rmtree(nondir_src)
        nondir_src.write_text("not a directory\n", encoding="utf-8")
        if run_quiet(nondir, check=False) != 2 or not (nondir / HOOKS_JSON_REL).is_file():
            failures.append("a .aiqt/core/hooks that is a regular file expected exit 2 with the generated "
                            "surface kept")

        # 5c. A .aiqt/core/hooks that is a symlink: to the source moved elsewhere inside the root, it is read
        #     (--check exit 0, the surface in sync); dangling, to a regular file inside the root, or to the
        #     source moved outside the root (so following it would regenerate cleanly), it is exit 2 in write
        #     mode with the generated surface kept, never read as absent and never followed.
        for shape, check, want in (("in-root", True, 0), ("dangling", False, 2), ("to-file", False, 2),
                                   ("outside", False, 2)):
            linked = tmp / ("linked-" + shape)
            linked.mkdir()
            _build_tree(linked)
            run_quiet(linked, check=False)
            linked_src = linked / ".aiqt" / "core" / "hooks"
            target = {"in-root": linked / "shared" / "hooks", "dangling": linked / "absent",
                      "to-file": linked / "file.txt", "outside": tmp / "outside-hooks"}[shape]
            if shape in ("in-root", "outside"):
                target.parent.mkdir(exist_ok=True)
                shutil.move(str(linked_src), str(target))
            else:
                shutil.rmtree(linked_src)
            if shape == "to-file":
                target.write_text("not a directory\n", encoding="utf-8")
            try:
                linked_src.symlink_to(target if shape == "outside" else os.path.relpath(target, linked_src.parent))
            except OSError as exc:
                failures.append("NOT RUN: a .aiqt/core/hooks that is a symlink {}: the fixture could not be "
                                "planted ({}); coverage that did not run fails the self-test".format(shape, exc))
                continue
            got = run_quiet(linked, check=check)
            if got != want or not (linked / HOOKS_JSON_REL).is_file():
                failures.append("a .aiqt/core/hooks that is a symlink {} expected exit {} with the generated "
                                "surface kept, got {}".format(shape, want, got))

        # 5d. A .aiqt/core/rules that is a symlink to the corpus moved elsewhere inside the root is read (--check
        #     exit 0); one to the corpus moved outside the root (so following it would validate cleanly) is exit
        #     2 in write mode with the generated surface kept, never followed out of the repository.
        for where, check, want in (("in-root", True, 0), ("outside", False, 2)):
            linked = tmp / ("corpus-" + where)
            linked.mkdir()
            _build_tree(linked)
            run_quiet(linked, check=False)
            corpus = linked / ".aiqt" / "core" / "rules"
            target = linked / "shared" / "rules" if where == "in-root" else tmp / "outside-corpus"
            target.parent.mkdir(exist_ok=True)
            shutil.move(str(corpus), str(target))
            try:
                corpus.symlink_to(target if where == "outside" else os.path.relpath(target, corpus.parent))
            except OSError as exc:
                failures.append("NOT RUN: a .aiqt/core/rules that is a symlink {}: the fixture could not be "
                                "planted ({}); coverage that did not run fails the self-test".format(where, exc))
                continue
            got = run_quiet(linked, check=check)
            if got != want or not (linked / HOOKS_JSON_REL).is_file():
                failures.append("a .aiqt/core/rules that is a symlink {} expected exit {} with the generated "
                                "surface kept, got {}".format(where, want, got))

        # 5e. The plugin root or its reserved hooks/ subtree that is a symlink to a directory holding a planted
        #     orphan and lacking the generated files, in write mode: outside the root, it is exit 2 with the
        #     orphan kept and nothing written there, never followed to prune or write out of the repository;
        #     inside the root, it is read (exit 0, the orphan pruned and hooks.json written there).
        for parts in (PLUGIN_ROOT_PARTS, HOOKS_SUBTREE_PARTS):
            for where, want in (("outside", 2), ("in-root", 0)):
                out = tmp / ("surface-" + parts[-1] + "-" + where)
                out.mkdir()
                _build_tree(out)
                link = out.joinpath(*parts)
                link.parent.mkdir(parents=True)
                held = tmp / ("held-" + out.name) if where == "outside" else out / "shared" / "held"
                fam = held / "hooks" if parts == PLUGIN_ROOT_PARTS else held
                fam.mkdir(parents=True)
                (fam / "zz-planted-orphan.txt").write_text("planted\n", encoding="utf-8")
                try:
                    link.symlink_to(held if where == "outside" else os.path.relpath(held, link.parent))
                except OSError as exc:
                    failures.append("NOT RUN: a {} that is a symlink {}: the fixture could not be planted ({}); "
                                    "coverage that did not run fails the self-test".format("/".join(parts), where,
                                                                                         exc))
                    continue
                got = run_quiet(out, check=False)
                kept = (fam / "zz-planted-orphan.txt").exists()
                wrote = (fam / "hooks.json").exists()
                if (got, kept, wrote) != (want, want == 2, want == 0):
                    failures.append("a {} that is a symlink {} expected exit {} with the orphan {} there, got exit "
                                    "{}, orphan kept {}, hooks.json written {}".format(
                                        "/".join(parts), where, want, "kept and nothing written" if want == 2
                                        else "pruned", got, kept, wrote))

        # 5f. A directory at another depth above a generated file that is a symlink to a directory, in write mode:
        #     plugin/ above the plugin root (holding a planted orphan under hooks/ and no hooks.json), hooks/scripts/
        #     (no script), .claude-plugin/ with the hooks source removed (holding the plugin.json that is then an
        #     orphan), and .claude/ in the authoring tree (no settings.json). Outside the root, it is exit 2 with
        #     nothing written or deleted there, never followed out of the repository; inside the root, it is read
        #     (exit 0, the file written there, or the orphan pruned).
        #     Changed (red with the hooks/ walk's directory entries not judged): hooks/scripts/ symlinked inside the
        #     root was read (exit 0, the script written through the link, an orphan beside it never walked). It sits
        #     below the reserved hooks/ subtree, so it is now exit 2 with nothing written there (case 38p).
        for name, parts, sub, fname in (("plugin", ("plugin",), ("aiqt-hooks", "hooks"), "hooks.json"),
                                        ("scripts", HOOKS_SUBTREE_PARTS + ("scripts",), (), SCRIPT_NAME),
                                        ("claude-plugin", PLUGIN_ROOT_PARTS + (".claude-plugin",), (), "plugin.json"),
                                        ("claude", (".claude",), (), "settings.json")):
            for where, want in (("outside", 2), ("in-root", 2 if name == "scripts" else 0)):
                deep = tmp / ("deep-" + name + "-" + where)
                deep.mkdir()
                (_build_project_tree if name == "claude" else _build_tree)(deep)
                runner = run_project if name == "claude" else run_quiet
                runner(deep, check=False)
                link = deep.joinpath(*parts)
                held = tmp / ("held-" + deep.name) if where == "outside" else deep / "shared" / "held"
                held.parent.mkdir(exist_ok=True)
                shutil.move(str(link), str(held))
                file = held.joinpath(*sub) / fname
                if name == "claude-plugin":
                    shutil.rmtree(deep / ".aiqt" / "core" / "hooks")
                else:
                    file.unlink()
                orphan = held.joinpath(*sub) / "zz-planted-orphan.txt"
                if name == "plugin":
                    orphan.write_text("planted\n", encoding="utf-8")
                try:
                    link.symlink_to(held if where == "outside" else os.path.relpath(held, link.parent))
                except OSError as exc:
                    failures.append("NOT RUN: a {} that is a symlink {}: the fixture could not be planted ({}); "
                                    "coverage that did not run fails the self-test".format("/".join(parts), where,
                                                                                         exc))
                    continue
                got = runner(deep, check=False)
                there = file.exists()
                kept = orphan.exists()
                want_there = (want == 2) if name == "claude-plugin" else (want == 0)
                if got != want or there != want_there or (name == "plugin" and kept != (want == 2)):
                    failures.append("a {} that is a symlink {} expected exit {} with nothing written or deleted there "
                                    "if refused, got exit {}, {} there {}, planted orphan kept {}".format(
                                        "/".join(parts), where, want, got, fname, there,
                                        kept if name == "plugin" else "(none planted)"))

        # 6. A bad/unknown hook event fails closed (the event whitelist).
        badevent = tmp / "badevent"
        badevent.mkdir()
        _build_tree(badevent)
        _mutate(badevent, 'event = "PreToolUse"', 'event = "Nonesuch"')
        if run_quiet(badevent, check=True) != 2:
            failures.append("unknown event expected exit 2 (fail-closed)")

        # 7. An uncompilable matcher regex fails closed.
        badmatcher = tmp / "badmatcher"
        badmatcher.mkdir()
        _build_tree(badmatcher)
        _mutate(badmatcher, 'matcher = "Bash"', 'matcher = "([unterminated"')
        if run_quiet(badmatcher, check=True) != 2:
            failures.append("uncompilable matcher expected exit 2 (fail-closed)")

        # 8. A named handler not defined in the source script fails closed.
        badhandler = tmp / "badhandler"
        badhandler.mkdir()
        _build_tree(badhandler)
        _mutate(badhandler, 'handler = "test_handler"', 'handler = "missing_handler"')
        if run_quiet(badhandler, check=True) != 2:
            failures.append("missing handler expected exit 2 (fail-closed)")

        # 8b. A hook id with a trailing newline (the TOML \n escape) fails closed: ID_RE ends in $,
        #     which also matches just before a final newline, so only fullmatch refuses it.
        nlid = tmp / "nlid"
        nlid.mkdir()
        _build_tree(nlid)
        _mutate(nlid, 'id = "selftest-control"', 'id = "selftest-control\\n"')
        if run_quiet(nlid, check=True) != 2:
            failures.append("hook id with a trailing newline expected exit 2 (fail-closed)")

        # 9. A missing handler SCRIPT (the dispatcher file absent) fails closed.
        noscript = tmp / "noscript"
        noscript.mkdir()
        _build_tree(noscript)
        (noscript / ".aiqt" / "core" / "hooks" / "scripts" / SCRIPT_NAME).unlink()
        if run_quiet(noscript, check=True) != 2:
            failures.append("missing handler script expected exit 2 (fail-closed)")

        # 10. An unreadable manifest fails closed. Skipped where the runner can still read the chmod-0
        #     file (root/DAC-bypass), observed via os.access, as in case 5, and kept a skip (not a NOT RUN
        #     failure) for case 5's reason: the fixture is planted; the runner's identity defeats it.
        unreadman = tmp / "unreadman"
        unreadman.mkdir()
        _build_tree(unreadman)
        manifest = unreadman / ".aiqt" / "core" / "hooks" / "manifest.toml"
        os.chmod(manifest, 0)
        if os.access(manifest, os.R_OK):
            skipped.append("10 unreadable-manifest")
        elif run_quiet(unreadman, check=True) != 2:
            failures.append("unreadable manifest expected exit 2 (fail-closed)")
        os.chmod(manifest, 0o644)  # restore so cleanup can remove it

        # 11. The FULL "warn" default policy, table-driven across every known event. warn is a
        #     non-blocking default legal on the WARN_EVENTS (PostToolUse, PostToolUseFailure,
        #     UserPromptSubmit, Stop, SubagentStop, SessionStart, TeammateIdle), so the generator must
        #     REJECT it (exit 2) on every other event outside a bake stage and ACCEPT it on each
        #     WARN_EVENTS event, regenerating drift-clean.
        #     Converting the base tool hook to a non-tool event also drops the now-forbidden matcher,
        #     matching a real Stop/UserPromptSubmit control.
        tool_block = 'event = "PreToolUse"\nmatcher = "Bash"\nhandler = "test_handler"\ndefault = "block"'
        for event in KNOWN_EVENTS:
            warntree = tmp / ("warn-" + event.lower())
            warntree.mkdir()
            _build_tree(warntree)
            if event in TOOL_EVENTS:
                # a tool event keeps its matcher; retarget the event and flip the default to warn
                _mutate(warntree, 'event = "PreToolUse"', 'event = "{}"'.format(event))
                _mutate(warntree, 'default = "block"', 'default = "warn"')
            else:
                # a non-tool event must drop the now-forbidden matcher as it flips to warn
                _mutate(warntree, tool_block,
                        'event = "{}"\nhandler = "test_handler"\ndefault = "warn"'.format(event))
            if event in WARN_EVENTS:
                if run_quiet(warntree, check=False) != 0 or run_quiet(warntree, check=True) != 0:
                    failures.append("'warn' default on WARN event {} expected a clean generate + "
                                    "drift-clean check".format(event))
            elif run_quiet(warntree, check=True) != 2:
                failures.append("'warn' default on non-warn event {} expected exit 2 (fail-closed)"
                                .format(event))

        # 11b. PostToolUseFailure, spelled literally here rather than read from the event sets, so a
        #      revert of any one of its set entries fails: a warn hook on it with an all-tools matcher,
        #      beside a PostToolUse and a UserPromptSubmit hook, generates and checks drift-clean, and
        #      hooks.json renders it, with that matcher, between those two events; the same hook with
        #      no matcher fails closed (exit 2), as on any tool event.
        if not ("PostToolUseFailure" in KNOWN_EVENTS and "PostToolUseFailure" in TOOL_EVENTS
                and "PostToolUseFailure" in WARN_EVENTS):
            failures.append("PostToolUseFailure must be in KNOWN_EVENTS, TOOL_EVENTS and WARN_EVENTS")
        ptuf_hooks = (
            '\n[[hook]]\nid = "selftest-post"\nrules = ["tsthk1"]\nplatform = "claude-code"\n'
            'event = "PostToolUse"\nmatcher = "Bash"\nhandler = "post_handler"\ndefault = "warn"\n'
            'class = "c"\nresidue = "A self-test PostToolUse control catches nothing real."\n'
            '\n[[hook]]\nid = "selftest-prompt"\nrules = ["tsthk1"]\nplatform = "claude-code"\n'
            'event = "UserPromptSubmit"\nhandler = "prompt_handler"\ndefault = "warn"\nclass = "c"\n'
            'residue = "A self-test UserPromptSubmit control catches nothing real."\n')
        ptuf_handlers = ("\ndef post_handler(data):\n    return (0, None, None)\n"
                         "\ndef prompt_handler(data):\n    return (0, None, None)\n")
        for label, matcher, want_exit in (("ptuf-warn", 'matcher = ".*"\n', 0), ("ptuf-no-matcher", "", 2)):
            ptuf = tmp / label
            ptuf.mkdir()
            _build_tree(ptuf)
            _mutate(ptuf, tool_block, 'event = "PostToolUseFailure"\n{}handler = "test_handler"\n'
                    'default = "warn"'.format(matcher))
            hsrc = ptuf / ".aiqt" / "core" / "hooks"
            for path, tail in ((hsrc / "manifest.toml", ptuf_hooks), (hsrc / "scripts" / SCRIPT_NAME,
                                                                       ptuf_handlers)):
                path.write_text(path.read_text(encoding="utf-8") + tail, encoding="utf-8")
            if want_exit:
                if run_quiet(ptuf, check=True) != 2:
                    failures.append("a PostToolUseFailure hook with no matcher expected exit 2 (a tool "
                                    "event requires one)")
                continue
            if run_quiet(ptuf, check=False) != 0 or run_quiet(ptuf, check=True) != 0:
                failures.append("a warn PostToolUseFailure hook with matcher '.*' expected a clean generate "
                                "and a drift-clean check")
                continue
            rendered = json.loads((ptuf / HOOKS_JSON_REL).read_text(encoding="utf-8"))["hooks"]
            if list(rendered) != ["PostToolUse", "PostToolUseFailure", "UserPromptSubmit"] or [
                    group.get("matcher") for group in rendered["PostToolUseFailure"]] != [".*"]:
                failures.append("hooks.json must render PostToolUseFailure, with its matcher '.*', between "
                                "PostToolUse and UserPromptSubmit, got {!r}".format(rendered))

        # 12. Render byte-identity: the default is authoring metadata, never rendered into hooks.json, so
        #     an otherwise-identical Stop hook must render the SAME bytes whether its default is "block"
        #     or "warn". Proven by generating both and comparing the emitted hooks.json.
        stop_block = tmp / "stop-block"
        stop_block.mkdir()
        _build_tree(stop_block)
        _mutate(stop_block, tool_block,
                'event = "Stop"\nhandler = "test_handler"\ndefault = "block"')
        stop_warn = tmp / "stop-warn"
        stop_warn.mkdir()
        _build_tree(stop_warn)
        _mutate(stop_warn, tool_block,
                'event = "Stop"\nhandler = "test_handler"\ndefault = "warn"')
        if run_quiet(stop_block, check=False) != 0 or run_quiet(stop_warn, check=False) != 0:
            failures.append("byte-identity setup: both Stop trees expected a clean generate (exit 0)")
        else:
            block_json = (stop_block / HOOKS_JSON_REL).read_text(encoding="utf-8")
            warn_json = (stop_warn / HOOKS_JSON_REL).read_text(encoding="utf-8")
            if block_json != warn_json:
                failures.append("Stop hooks.json must be byte-identical for default 'block' vs 'warn' "
                                "(default is authoring metadata, not rendered output)")

        # 13. A malformed/unknown default keyword fails closed (the default whitelist), so a typo can
        #     never silently select an unintended enforcement posture. Under the no-ask posture "ask" is
        #     no longer a permitted default and is rejected exactly like any other unknown keyword.
        #     Asserting both that "ask" is absent from DEFAULTS and that a manifest default = "ask"
        #     fails closed makes a revert of the no-ask removal fail this self-test (discrimination).
        if "ask" in DEFAULTS:
            failures.append("no-ask posture: 'ask' must not be a permitted default (DEFAULTS whitelist)")
        baddefault = tmp / "baddefault"
        baddefault.mkdir()
        _build_tree(baddefault)
        _mutate(baddefault, 'default = "block"', 'default = "nonesuch"')
        if run_quiet(baddefault, check=True) != 2:
            failures.append("unknown default keyword expected exit 2 (fail-closed)")
        askdefault = tmp / "askdefault"
        askdefault.mkdir()
        _build_tree(askdefault)
        _mutate(askdefault, 'default = "block"', 'default = "ask"')
        if run_quiet(askdefault, check=True) != 2:
            failures.append("no-ask posture: manifest default = \"ask\" expected exit 2 (fail-closed)")

        # 14. 'warn' on PreToolUse is legal ONLY under the explicit recorded stage = "bake" posture.
        bake = tmp / "bake"
        bake.mkdir()
        _build_tree(bake)
        _mutate(bake, 'default = "block"', 'default = "warn"\nstage = "bake"')
        if run_quiet(bake, check=False) != 0 or run_quiet(bake, check=True) != 0:
            failures.append("'warn' + stage=bake on PreToolUse expected a clean generate")
        nostage = tmp / "nostage"
        nostage.mkdir()
        _build_tree(nostage)
        _mutate(nostage, 'default = "block"', 'default = "warn"')
        if run_quiet(nostage, check=True) != 2:
            failures.append("'warn' on PreToolUse without stage=bake expected exit 2 (fail-closed)")

        # 14a. registration = "opt-in" keeps a control out of the plugin hooks.json (it generates and checks
        #      clean, and its handler is absent from the render), its twin with no registration key renders the
        #      handler, registration = "plugin" renders it too, and any other value or type fails closed.
        def registration_case(label, line):
            tree = tmp / ("registration-" + label)
            tree.mkdir()
            _build_tree(tree)
            if line is not None:
                _mutate(tree, 'default = "block"', 'default = "block"\n' + line)
            return tree
        for label, line, rendered in (("absent", None, True), ("plugin", 'registration = "plugin"', True),
                                      ("opt-in", 'registration = "opt-in"', False)):
            tree = registration_case(label, line)
            if run_quiet(tree, check=False) != 0 or run_quiet(tree, check=True) != 0:
                failures.append("registration {}: expected a clean generate and check".format(label))
                continue
            text = (tree / HOOKS_JSON_REL).read_text(encoding="utf-8")
            if ('"test_handler"' in text) != rendered:
                failures.append("registration {}: the handler must {}be rendered into hooks.json".format(
                    label, "" if rendered else "not "))
        for label, line in (("unknown", 'registration = "optional"'), ("bool", "registration = true")):
            if run_quiet(registration_case(label, line), check=True) != 2:
                failures.append("registration {}: expected exit 2 (fail-closed)".format(label))

        # 14b. A note-only PreToolUse handler (named in the dispatcher's NOTE_ONLY_PRETOOL_MODES) may declare
        #      'warn' without a bake stage and must not declare 'block'; another handler still may not
        #      declare 'warn', and a list that is not one module-level tuple of string literals fails closed.
        def note_only_case(label, script_extra, default, want):
            tree = tmp / ("note-only-" + label)
            tree.mkdir()
            _build_tree(tree)
            script = tree / ".aiqt" / "core" / "hooks" / "scripts" / SCRIPT_NAME
            script.write_text(script.read_text(encoding="utf-8") + script_extra, encoding="utf-8")
            if default != "block":
                _mutate(tree, 'default = "block"', 'default = "{}"'.format(default))
            if run_quiet(tree, check=False) != want:
                failures.append("note-only posture ({}): expected exit {}".format(label, want))
        listed = 'NOTE_ONLY_PRETOOL_MODES = ("test_handler",)\n'
        note_only_case("listed-warn", listed, "warn", 0)
        note_only_case("listed-block", listed, "block", 2)
        note_only_case("other-warn", 'NOTE_ONLY_PRETOOL_MODES = ("other_handler",)\n', "warn", 2)
        note_only_case("unlisted-block", 'NOTE_ONLY_PRETOOL_MODES = ("other_handler",)\n', "block", 0)
        note_only_case("computed", 'NOTE_ONLY_PRETOOL_MODES = tuple(["test_handler"])\n', "warn", 2)
        note_only_case("rebound", listed + "NOTE_ONLY_PRETOOL_MODES = ()\n", "warn", 2)
        note_only_case("in-string", "_TEXT = '''\n" + listed + "'''\n", "warn", 2)

        # 15. A SessionStart control cannot claim block/ask: the platform cannot block that event.
        ssblock = tmp / "ssblock"
        ssblock.mkdir()
        _build_tree(ssblock)
        _mutate(ssblock, tool_block,
                'event = "SessionStart"\nhandler = "test_handler"\ndefault = "block"')
        if run_quiet(ssblock, check=True) != 2:
            failures.append("default 'block' on SessionStart expected exit 2 (an overclaim)")

        # 16. The repository-local .claude/settings.json: exactly one PreToolUse group, for the project
        #     control only, its matcher copied from the manifest, and the exact isolated launcher. The
        #     expected value is spelled literally, never built from the module constants.
        proj = tmp / "project"
        proj.mkdir()
        _build_project_tree(proj)
        if run_project(proj, check=False) != 0:
            failures.append("project tree: generation expected exit 0")
        want_cmd = ('python3 -I "$CLAUDE_PROJECT_DIR"/plugin/aiqt-hooks/hooks/scripts/'
                    'aiqt_hooks.py gensrc_guard')
        want = {"hooks": {"PreToolUse": [{"matcher": "Edit|Bash", "hooks": [
            {"type": "command", "command": want_cmd, "timeout": TIMEOUT}]}]}}
        settings = proj / ".claude" / "settings.json"
        try:
            got = json.loads(settings.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            got = "unreadable ({})".format(exc)
        if got != want:
            failures.append("project settings: expected {!r}, got {!r}".format(want, got))

        # 17. Drift in, or deletion of, the project settings fails the check (exit 1), and regeneration
        #     reconciles it: the file is in run()'s desired set, not a write-only side output.
        if run_project(proj, check=True) != 0:
            failures.append("project tree: regeneration expected drift-clean exit 0")
        try:
            text = settings.read_text(encoding="utf-8")
            if "python3 -I " not in text:
                failures.append("project settings setup: no isolated launcher to strip")
            settings.write_text(text.replace("python3 -I ", "python3 "), encoding="utf-8")
            if run_project(proj, check=True) != 1:
                failures.append("drifted project settings expected exit 1")
            if run_project(proj, check=False) != 0 or run_project(proj, check=True) != 0:
                failures.append("regeneration after project settings drift expected a clean reconcile")
            settings.unlink()
            if run_project(proj, check=True) != 1:
                failures.append("a deleted project settings file expected exit 1")
        except OSError as exc:
            failures.append("project settings drift case: {}".format(exc))

        # 18. build_desired() never carries the project settings: conformance.py C5 reuses it to judge an
        #     adopter install, which this repository's project wiring must not oblige.
        try:
            keys = set(build_desired(proj, proj / ".aiqt" / "core" / "hooks"))
        except (ValueError, OSError) as exc:
            keys = set()
            failures.append("project tree: build_desired expected to succeed: {}".format(exc))
        if ".claude/settings.json" in keys or PROJECT_SETTINGS_REL in keys:
            failures.append("build_desired() must not carry the project settings (adopter C5)")

        # 19. A manifest without the project control fails closed (exit 2) under run()'s default, so a
        #     renamed control cannot silently drop the project wiring.
        noproj = tmp / "noproj"
        noproj.mkdir()
        _build_tree(noproj)
        _write_marker(noproj)
        if run_project(noproj, check=True) != 2:
            failures.append("a manifest without the project control expected exit 2 (fail-closed)")

        # 20. An adopter-shaped tree (the shipped hooks source, no authoring marker): a write run and a check
        #     run leave an existing adopter .claude/settings.json byte-identical and exit 0, and a tree with
        #     none gets none (not even .claude/). The cwd is an authoring-shaped tree throughout, so a test
        #     that read the cwd instead of the generated tree fails here.
        adopter_bytes = b'{\n  "permissions": {"allow": ["Bash(make test)"]}\n}\n'
        adopter = tmp / "adopter"
        adopter.mkdir()
        _build_project_tree(adopter, authoring=False)
        (adopter / ".claude").mkdir()
        (adopter / ".claude" / "settings.json").write_bytes(adopter_bytes)
        bare = tmp / "adopter-bare"
        bare.mkdir()
        _build_project_tree(bare, authoring=False)
        saved_cwd = os.getcwd()
        try:
            os.chdir(proj)
            for check in (False, True):
                if run_project(adopter, check=check) != 0:
                    failures.append("adopter tree (check={}): expected exit 0".format(check))
                if run_project(bare, check=check) != 0:
                    failures.append("bare adopter tree (check={}): expected exit 0".format(check))
        finally:
            os.chdir(saved_cwd)
        try:
            if (adopter / ".claude" / "settings.json").read_bytes() != adopter_bytes:
                failures.append("an adopter run must leave the adopter .claude/settings.json byte-identical")
        except OSError as exc:
            failures.append("an adopter run must never delete the adopter .claude/settings.json ({})".format(
                exc))

        def _check_bare_adopter_absence():
            # The REAL bare-adopter absence check: the armed pass below re-drives
            # the ONE call-site statement in this loop under an injected lstat
            # refusal WHILE the ordinary case runs, so replacing that call with a
            # bare os.path.lexists presence check goes red (the named cannot-verify
            # failure never appears), not only a helper revert.
            _require_absent(bare / ".claude", "bare adopter tree",
                            "an adopter run must never create .claude/ or "
                            ".claude/settings.json")

        real_lstat_abs = os.lstat
        # Every injected refusal is recorded as it fires, so the armed pass removes ONLY
        # the entries those exact exception objects originated (_split_injected).
        injected_abs = []

        def _refusing_bare_lstat(path, *args, **kwargs):
            if str(path) == str(bare / ".claude"):
                fault = PermissionError("injected absence-check refusal (self-test fault)")
                injected_abs.append(fault)
                raise fault
            return real_lstat_abs(path, *args, **kwargs)

        for _abs_armed in (True, False):
            before_abs = len(failures)
            if _abs_armed:
                os.lstat = _refusing_bare_lstat
            try:
                _check_bare_adopter_absence()
            finally:
                os.lstat = real_lstat_abs
            if _abs_armed:
                added_abs = failures[before_abs:]
                del failures[before_abs:]
                named_abs, kept_abs = _split_injected(
                    added_abs, injected_abs, ("absence verify",))
                if not any("could not verify" in entry
                           and "injected absence-check refusal" in entry
                           for entry in named_abs):
                    failures.append("the bare-adopter absence check: an lstat "
                                    "refusal must be a NAMED cannot-verify failure, "
                                    "never read as absence (a bare os.path.lexists "
                                    "does exactly that); got entries {!r}"
                                    .format(added_abs))
                failures.extend(kept_abs)
        if not (adopter / HOOKS_JSON_REL).is_file():
            failures.append("adopter tree: the plugin surface must still generate")

        # 21. A present marker that is not exactly the authoring marker fails closed (exit 2) and renders no
        #     settings: other content, unparseable text, a directory, a symlink to a valid marker (lstat, never
        #     followed), a FIFO (lstat first, so no open and no hang), an empty file, non-UTF-8 bytes, and a valid
        #     marker padded one byte over the bound. 21b. The same marker padded to exactly the bound is the
        #     authoring marker (exit 0, settings rendered), so the bound is not off by one. A fixture this loop
        #     cannot plant is a NAMED NOT RUN failure (exit 1), never a skip: _FixtureUnavailable comes only
        #     from a planter's construction step (an os.symlink or os.mkfifo call, or a platform with no
        #     os.mkfifo at all), so an ordinary write failure
        #     propagates as itself, never dressed as unavailable support. The FIFO case runs through
        #     _run_bounded (write mode, run()'s default project ids, exactly what run_project calls), so a
        #     regression that reopens the blocking FIFO read (dropping authoring_tree's regular-file refusal)
        #     is a reported failure within its bound plus a bounded kill, reap and cleanup, never
        #     a hang of this suite.
        bad_markers = [("other content", lambda b: _write_marker(b, 'format-version = 1\nrole = "adopter"\n')),
                       ("a bool format-version", lambda b: _write_marker(
                           b, 'format-version = true\nrole = "pack-authoring-repository"\n')),
                       ("unparseable", lambda b: _write_marker(b, "not toml [\n")),
                       ("a directory", lambda b: (b / ".aiqt" / "authoring.toml").mkdir()),
                       ("empty", lambda b: _write_marker(b, "")),
                       ("non-UTF-8", lambda b: (b / ".aiqt" / "authoring.toml").write_bytes(
                           b"\xff\xfe format-version = 1\n")),
                       ("one byte over the bound", lambda b: _write_marker(b, _padded_marker(_MARKER_BOUND + 1)))]

        def _plant_link(b):
            # The ordinary write stays OUTSIDE the construction guard: its failure is a plain error,
            # never "unavailable symlink support".
            (b / "real-marker.toml").write_text(_MARKER_TEXT, encoding="utf-8")
            try:
                os.symlink(b / "real-marker.toml", b / ".aiqt" / "authoring.toml")
            except (OSError, NotImplementedError) as exc:
                raise _FixtureUnavailable("os.symlink: {}".format(exc)) from exc
        bad_markers.append(("a symlink", _plant_link))

        def _plant_fifo(b):
            if not hasattr(os, "mkfifo"):
                raise _FixtureUnavailable("no os.mkfifo on this platform")
            try:
                os.mkfifo(str(b / ".aiqt" / "authoring.toml"))
            except OSError as exc:
                raise _FixtureUnavailable("os.mkfifo: {}".format(exc)) from exc
        bad_markers.append(("a FIFO", _plant_fifo))

        def _check_marker_absence(label, badm):
            # The REAL bad-marker absence check (one call per planted marker): the
            # armed pass in the loop below re-drives the ONE call-site statement
            # under an injected lstat refusal WHILE the ordinary case runs, so
            # replacing that call with a bare os.path.lexists presence check goes
            # red, not only a helper revert.
            _require_absent(badm / ".claude" / "settings.json",
                            "a marker that is {}".format(label),
                            "a marker that is {} must not render project settings"
                            .format(label))

        for i, (label, plant) in enumerate(bad_markers):
            badm = tmp / "badmarker{}".format(i)
            badm.mkdir()
            _build_project_tree(badm, authoring=False)
            try:
                plant(badm)
            except _FixtureUnavailable as exc:
                failures.append("NOT RUN: a marker that is {}: the fixture could not be planted ({}); "
                                "coverage that did not run fails the self-test".format(label, exc))
                continue
            if label == "a FIFO":
                code, _out = _run_bounded(
                    "a marker that is a FIFO",
                    "import sys\n"
                    "sys.path.insert(0, {tools!r})\n"
                    "from pathlib import Path\n"
                    "import gen_hooks\n"
                    "sys.exit(gen_hooks.run(Path({root!r}), False))\n".format(
                        tools=tools_dir, root=str(badm)))
                if code is None:
                    continue
            else:
                code = run_project(badm, check=False)
            if code != 2:
                failures.append("a marker that is {} expected exit 2 (fail-closed)".format(label))

            def _refusing_marker_lstat(path, *args, _badm=badm, **kwargs):
                if str(path) == str(_badm / ".claude" / "settings.json"):
                    fault = PermissionError(
                        "injected absence-check refusal (self-test fault)")
                    injected_abs.append(fault)
                    raise fault
                return real_lstat_abs(path, *args, **kwargs)

            # The armed pass runs FIRST, and only for the first planted marker (one
            # injection proves the call site; every marker still gets the clean
            # pass), through the SAME call-site statement the clean pass runs.
            for _abs_armed in ((True, False) if i == 0 else (False,)):
                before_abs = len(failures)
                if _abs_armed:
                    os.lstat = _refusing_marker_lstat
                try:
                    _check_marker_absence(label, badm)
                finally:
                    os.lstat = real_lstat_abs
                if _abs_armed:
                    added_abs = failures[before_abs:]
                    del failures[before_abs:]
                    named_abs, kept_abs = _split_injected(
                        added_abs, injected_abs, ("absence verify",))
                    if not any("could not verify" in entry
                               and "injected absence-check refusal" in entry
                               for entry in named_abs):
                        failures.append("the bad-marker absence check: an lstat "
                                        "refusal must be a NAMED cannot-verify "
                                        "failure, never read as absence (a bare "
                                        "os.path.lexists does exactly that); got "
                                        "entries {!r}".format(added_abs))
                    failures.extend(kept_abs)
        at_bound = tmp / "markerbound"
        at_bound.mkdir()
        _build_project_tree(at_bound, authoring=False)
        _write_marker(at_bound, _padded_marker(_MARKER_BOUND))
        if run_project(at_bound, check=False) != 0 or not (at_bound / PROJECT_SETTINGS_REL).is_file():
            failures.append("a valid marker padded to exactly the bound expected exit 0 with project settings")

        # The 20b/21b lstat-refusal vectors live INSIDE cases 20 and 21 above: each
        # arms its refusal around the SAME call-site statement the ordinary case
        # runs, so the observation passes through the real absence invocations and
        # a bare os.path.lexists substituted at either call site goes red, not only
        # a helper revert inside _require_absent.

        # Cases 22 and 23 each re-run this whole suite in a child interpreter whose code text calls
        # self_test_main(_nested=True): recursion suppression is that explicit argument, NEVER inherited
        # environment, so no ambient variable can remove these cases silently while PASS still claims
        # their proof (the earlier environment gate did exactly that when GEN_HOOKS_SELFTEST_NESTED=1
        # leaked into the suite's environment).
        if not _nested:
            # 22. The NOT RUN discipline itself, red on revert (the train #550 finding on #526): with
            #     the symlink fixture unplantable (os.symlink refuses), this self-test must still exit
            #     nonzero and NAME the unplanted fixture; a skip note beside PASS would let a
            #     symlink-accepting authoring_tree regression ship unexercised on exactly such a
            #     runner. No faulty authoring_tree is planted in the child: with the fixture
            #     unplantable it could never execute, so the child proves the discipline, not the
            #     fault.
            code, out = _run_bounded(
                "the NOT RUN discipline (case 22)",
                "import os\n"
                "import sys\n"
                "sys.path.insert(0, {tools!r})\n"
                "import gen_hooks\n"
                "\n"
                "\n"
                "def _refuse_symlink(*args, **kwargs):\n"
                "    raise OSError('symlink construction unavailable (self-test fault)')\n"
                "\n"
                "\n"
                "os.symlink = _refuse_symlink\n"
                "sys.exit(gen_hooks.self_test_main(_nested=True))\n".format(tools=tools_dir),
                # Under a regression the child may itself wait out a FIFO grandchild's full
                # _CHILD_TIMEOUT, so its own bound is longer: it then REPORTS that timeout and exits;
                # if the child instead overruns this longer bound, _run_bounded kills its whole
                # process group (where one was created), so a blocked grandchild dies with it
                # instead of being orphaned.
                timeout=_CHILD_TIMEOUT * 2 + 30)
            if code is not None and (code == 0 or "NOT RUN" not in out or "a symlink" not in out):
                failures.append("an unplantable symlink fixture must fail the self-test with a named "
                                "NOT RUN failure, got exit {!r}".format(code))

            # 23. The bad-marker handler's NARROWNESS, red on widening: an ORDINARY write failure
            #     inside a planter (the symlink planter's real-marker.toml write) must propagate as
            #     itself, never be dressed as a NOT RUN unplantable-fixture diagnosis, because only a
            #     construction step may claim the runner lacks filesystem support. Proven in a child
            #     that makes exactly that write raise OSError, then calls self_test_main(_nested=True):
            #     the fault must surface verbatim and the unplantable-fixture wording must be absent,
            #     so widening the handler back to OSError goes red here.
            code, out = _run_bounded(
                "planter write-failure propagation (case 23)",
                "import pathlib\n"
                "import sys\n"
                "sys.path.insert(0, {tools!r})\n"
                "import gen_hooks\n"
                "_real_write_text = pathlib.Path.write_text\n"
                "\n"
                "\n"
                "def _failing_write_text(self, *args, **kwargs):\n"
                "    if self.name == 'real-marker.toml':\n"
                "        raise OSError('planter write failure (self-test fault)')\n"
                "    return _real_write_text(self, *args, **kwargs)\n"
                "\n"
                "\n"
                "pathlib.Path.write_text = _failing_write_text\n"
                "sys.exit(gen_hooks.self_test_main(_nested=True))\n".format(tools=tools_dir),
                timeout=_CHILD_TIMEOUT * 2 + 30)
            if code is not None and (code == 0 or "planter write failure (self-test fault)" not in out
                                     or "could not be planted" in out):
                failures.append("an ordinary write failure in a planter must propagate as itself, "
                                "never as an unplantable-fixture NOT RUN diagnosis, got exit {!r}"
                                .format(code))

            # 24. Process-group containment, red on losing it: a shortened-bound parent starts a
            #     grandchild in the SAME process group; the grandchild is confirmed started (its
            #     beacon exists before the parent reports ready, and the parent then outlives
            #     its bound); the timeout kill fires, and the grandchild must be gone (killed
            #     with the group; a not-yet-collected zombie counts) and the child TMPDIR
            #     removed. This goes red with group creation disabled (group = False) and with
            #     the os.killpg call removed: both leave the grandchild alive and the kill
            #     message naming only the direct child. Where the platform has no os.killpg at
            #     all there is no group kill to hold, so the case is recorded as skipped (the
            #     PASS NOTE names it), never silently dropped. Cases 24 to 29 run only at top
            #     level, like cases 22 and 23.
            if not hasattr(os, "killpg"):
                skipped.append("24 no-os.killpg-on-this-platform")
            else:
                # Timing bounds, stated and separated: startup admission is the parent
                # fixture waiting up to 20s for the grandchild beacon, cut short by the 6s
                # child bound (a slow startup is the named never-confirmed-started failure
                # below, never a false pass); the kill cleanup is bounded by the
                # _REAP_DRAIN_BOUND drain plus the _REAP_WAIT_BOUND wait; and both fixtures
                # naturally sleep 40s, far above every bound here, so a natural expiry can
                # never be mistaken for the kill.
                _case24_ran = True
                base24 = tmp / "case24"
                base24.mkdir()
                gc_code = ("import os\n"
                           "import sys\n"
                           "import time\n"
                           "tmp_path = sys.argv[1] + \"/grandchild.pid.tmp\"\n"
                           "with open(tmp_path, \"w\") as fh:\n"
                           "    fh.write(str(os.getpid()))\n"
                           "os.rename(tmp_path, sys.argv[1] + \"/grandchild.pid\")\n"
                           "time.sleep(40)\n")
                code, out = _run_bounded(
                    "process-group containment (case 24)",
                    "import os\n"
                    "import subprocess\n"
                    "import sys\n"
                    "import time\n"
                    "base = {base!r}\n"
                    "subprocess.Popen([sys.executable, \"-I\", \"-c\", {gc!r}, base])\n"
                    "deadline = time.monotonic() + 20\n"
                    "while time.monotonic() < deadline and not os.path.exists(base + \"/grandchild.pid\"):\n"
                    "    time.sleep(0.05)\n"
                    "tmp_path = base + \"/parent-ready.tmp\"\n"
                    "with open(tmp_path, \"w\") as fh:\n"
                    "    fh.write(os.environ.get(\"TMPDIR\", \"\"))\n"
                    "os.rename(tmp_path, base + \"/parent-ready\")\n"
                    "time.sleep(40)\n".format(base=str(base24), gc=gc_code),
                    timeout=6, timeout_is_failure=False)
                if code is not None or "killed with its whole process group" not in out:
                    failures.append("case 24: expected a timeout kill of the whole process "
                                    "group, got exit {!r} ({!r})".format(code, out))
                gc_pid_file = base24 / "grandchild.pid"
                if not gc_pid_file.is_file() or not (base24 / "parent-ready").is_file():
                    failures.append("case 24: the grandchild was never confirmed started "
                                    "before the bound fired")
                else:
                    gc_pid = int(gc_pid_file.read_text(encoding="utf-8"))
                    if not _wait_pid_gone(gc_pid, 10):
                        failures.append("case 24: the grandchild (pid {}) survived the timeout "
                                        "kill; the whole process group must die with the "
                                        "bounded child".format(gc_pid))
                    child_tmpdir = (base24 / "parent-ready").read_text(encoding="utf-8")
                    if not child_tmpdir or not _confirmed_absent(child_tmpdir, "case 24"):
                        failures.append("case 24: the child TMPDIR {!r} was not removed (or "
                                        "its absence could not be confirmed) after the "
                                        "timeout kill".format(child_tmpdir))

            def _communicate_fault_case(case_no, injected):
                # Inject a fault into the FIRST communicate call of one bounded child, once
                # the child has written its beacon AND is confirmed alive at the injection
                # point, then hold that _run_bounded killed and REAPED the child (its exit
                # status collected into Popen.returncode: gone-or-zombie alone is not a
                # reap), removed the child TMPDIR and re-raised the SAME exception. Timing
                # bounds, stated and separated: startup admission is the beacon wait (at
                # most 20s, inside the injection hook, BEFORE the fault fires, so a slow
                # start never eats the cleanup budget); the cleanup is measured FROM THE
                # INJECTION to the re-raise and must finish within _REAP_DRAIN_BOUND plus
                # _REAP_WAIT_BOUND plus 5 seconds; and the fixture naturally sleeps 40s,
                # above every bound here, so a natural expiry can never pass as a kill.
                # The termination CAUSE is asserted too (the collected status must be
                # the cleanup's SIGKILL), so a retuned bound or a late injection can
                # never let a natural exit of the fixture pass as the kill.
                fixture_sleep = 40
                base = tmp / "case{}".format(case_no)
                base.mkdir()
                beacon = base / "child.pid"
                real_communicate = subprocess.Popen.communicate
                state = {"armed": True, "proc": None, "injected_at": None,
                         "alive_at_injection": False}

                def _faulting_communicate(self, *args, **kwargs):
                    if state["armed"]:
                        state["armed"] = False
                        state["proc"] = self
                        deadline = time.monotonic() + 20
                        while time.monotonic() < deadline and not beacon.is_file():
                            time.sleep(0.05)
                        state["alive_at_injection"] = not _pid_gone(self.pid)
                        state["injected_at"] = time.monotonic()
                        raise injected
                    return real_communicate(self, *args, **kwargs)

                subprocess.Popen.communicate = _faulting_communicate
                try:
                    code, _out = _run_bounded(
                        "communicate fault (case {})".format(case_no),
                        "import os\n"
                        "import sys\n"
                        "import time\n"
                        "base = {base!r}\n"
                        "tmp_path = base + \"/child.pid.tmp\"\n"
                        "with open(tmp_path, \"w\") as fh:\n"
                        "    fh.write(str(os.getpid()) + \" \" + os.environ.get(\"TMPDIR\", \"\"))\n"
                        "os.rename(tmp_path, base + \"/child.pid\")\n"
                        "time.sleep({sleep})\n".format(base=str(base),
                                                        sleep=fixture_sleep),
                        timeout=30)
                    failures.append("case {}: the injected {} must re-raise out of "
                                    "_run_bounded, got exit {!r}".format(
                                        case_no, type(injected).__name__, code))
                    return
                except BaseException as exc:
                    if exc is not injected:
                        raise
                finally:
                    subprocess.Popen.communicate = real_communicate
                if state["injected_at"] is None:
                    failures.append("case {}: the fault was never injected".format(case_no))
                    return
                cleanup_bound = _REAP_DRAIN_BOUND + _REAP_WAIT_BOUND + 5
                if cleanup_bound >= fixture_sleep:
                    failures.append("case {}: the {}s cleanup allowance must stay UNDER "
                                    "the fixture's {}s sleep, or a natural expiry could "
                                    "pass as the kill".format(case_no, cleanup_bound,
                                                              fixture_sleep))
                elapsed = time.monotonic() - state["injected_at"]
                if elapsed > cleanup_bound:
                    failures.append("case {}: kill, reap and cleanup after the injected {} "
                                    "took {:.1f}s measured from the injection, over the "
                                    "stated {}s cleanup bound; the exception path must stay "
                                    "bounded, never an unbounded wait".format(
                                        case_no, type(injected).__name__, elapsed,
                                        cleanup_bound))
                if not state["alive_at_injection"]:
                    failures.append("case {}: the child was not alive at the injection "
                                    "point, so the fault did not fire while the child was "
                                    "alive".format(case_no))
                if state["proc"] is None or state["proc"].returncode is None:
                    failures.append("case {}: the exit status of the child was never "
                                    "collected (Popen.returncode is still None); gone or "
                                    "zombie alone is not a reap".format(case_no))
                elif hasattr(signal, "SIGKILL") and \
                        state["proc"].returncode != -signal.SIGKILL:
                    failures.append("case {}: the collected exit status must be the "
                                    "cleanup's SIGKILL (returncode {}), got {}; a "
                                    "natural exit of the fixture must never pass as "
                                    "the kill".format(case_no, -signal.SIGKILL,
                                                      state["proc"].returncode))
                if not beacon.is_file():
                    failures.append("case {}: the child was never confirmed alive before the "
                                    "injected fault".format(case_no))
                    return
                pid_text, _, child_tmpdir = beacon.read_text(
                    encoding="utf-8").partition(" ")
                if not _wait_pid_gone(int(pid_text), 10):
                    failures.append("case {}: the child (pid {}) survived the injected {}; "
                                    "the exception path must kill and reap it".format(
                                        case_no, pid_text, type(injected).__name__))
                if not child_tmpdir or not _confirmed_absent(
                        child_tmpdir, "case {}".format(case_no)):
                    failures.append("case {}: the child TMPDIR {!r} was not removed (or its "
                                    "absence could not be confirmed) on the injected-{} path"
                                    .format(case_no, child_tmpdir,
                                            type(injected).__name__))

            # 25. An injected communicate OSError while the child is alive: _run_bounded must
            #     kill and reap the child, remove its TMPDIR and re-raise, within seconds.
            _communicate_fault_case(
                25, OSError("injected communicate failure (self-test fault)"))
            # 26. The same discipline for an injected KeyboardInterrupt while the child is
            #     alive (the old Popen context manager left the child and its TMPDIR behind).
            _communicate_fault_case(
                26, KeyboardInterrupt("injected interrupt (self-test fault)"))

            # 27. Secondary failures inside the staged cleanup never replace the original
            #     exception: each vector injects the ORIGINAL communicate OSError plus
            #     secondary faults TARGETING ONE failure mode (the non-drain vectors also
            #     inject a drain exhaustion to reach their stage, and the kill-error,
            #     exhausted-reap, wait-error, drain-wait-error and rescue-error vectors
            #     alter kill and wait behavior as auxiliaries, so
            #     "one fault" names the TARGET, not the number of injections), then holds
            #     that the original re-raised, the targeted fault is a NAMED entry, the
            #     child was reaped (or its unreaped state named) and the child TMPDIR
            #     removed (the interrupt-removal and render-removal leftovers are BY
            #     DESIGN and the case removes them itself, requiring a NON-EMPTY
            #     recorded leftover path first: an empty path is a named failure,
            #     never a silent skip). The injected entries are
            #     then removed from the failure list BY PROVENANCE, never by message
            #     text: every injected fault is an exception object the vector creates
            #     and records as it fires, every staged-cleanup entry carries its stage
            #     and originating exception, and an entry is removed ONLY when it was
            #     recorded at a stage the vector declares AND its origin IS one of
            #     those recorded objects; every other entry stays a failure whatever
            #     its text (the genuine-token vector plants an UNRECORDED wait error
            #     whose message carries an injected token and holds that it is kept).
            #     The vector proves the injected entries were produced; they are not
            #     real failures. Every vector EXCEPT already-reaped (whose staged cleanup
            #     must never reach the drain or a wait once the status is collected,
            #     so it is EXEMPT from the two reap-bound checks) PINS both reap
            #     bounds against the literal
            #     contract (timeout=10 for the drain and for each wait, spelled as
            #     literals, never read from the implementation's constants), snapshots
            #     returncode and pipe state AT THE RE-RAISE (before the case's own
            #     rescue), and the close vectors hold that a failing close never skips
            #     the sibling close. The kill-error, exhausted-reap, wait-error,
            #     drain-wait-error and rescue-error vectors leave the real child alive
            #     or unreaped BY DESIGN; the case's RESCUE collects it before
            #     returning. The rescue bookkeeping is STRUCTURAL, never a message
            #     match: the rescue-error and final-kill vectors' injected rescue and
            #     final-collection faults are recognized by exception IDENTITY and
            #     recorded apart from genuine rescue and final-collection failures, a
            #     genuine entry is appended AFTER the expected-error filter (so it can
            #     never be discarded as an expected injection, whatever its text),
            #     each rescue and final-collection kill, wait and saved-pipe close
            #     runs under its OWN guard against ANY exception (an interruption
            #     included), so a kill failure of any type never skips the wait that
            #     follows, every rescue and final-collection wait records the bound it
            #     carried and must carry timeout=10 (a literal), and after the filter
            #     a recorded child without a collected returncode is a NAMED failure,
            #     so no vector can PASS with a live child (the rescue-error vector
            #     drives both rescue faults and then reaps the child through the
            #     final collection; the final-kill-runtime and final-kill-interrupt
            #     vectors make the FINAL kill raise a RuntimeError and a
            #     KeyboardInterrupt and hold that the bounded final wait still runs
            #     and collects the child).
            #     The wait-error and drain-wait-error vectors hold that a NON-timeout
            #     wait failure is a named entry on BOTH stage-2 branches (after a
            #     drain exhaustion and after a non-timeout drain failure); wait-error
            #     refuses the stage-2 re-kill, as kill-error does, so its not-reaped
            #     entry never depends on whether the re-kill's internal poll already
            #     collected the child. The render vectors hold that a secondary
            #     failure whose OWN __str__ or __repr__ raises, or whose render
            #     returns a str subclass that itself raises on __str__ or __format__
            #     (returned from the str fallback AND from the repr fallback), still
            #     becomes a named entry (the guarded render returns an exact built-in
            #     str with a constant fallback) without replacing the original or
            #     skipping the later stages, at the stage-3 close, at the leftover
            #     removal, and at the spawn launch diagnostic (the spawn-render
            #     vector after this case's loop); and the already-reaped vector holds
            #     that a child whose exit status was already collected is not
            #     signalled again by the staged cleanup (the returncode gate narrows,
            #     not eliminates, the reused-pid hazard).
            def _secondary_fault_case(kind):
                label27 = "case 27 ({})".format(kind)
                base = tmp / "case27-{}".format(kind)
                base.mkdir()
                beacon = base / "child.pid"
                original = OSError("injected communicate failure (self-test fault)")
                real_communicate = subprocess.Popen.communicate
                real_kill = subprocess.Popen.kill
                real_wait = subprocess.Popen.wait
                real_killpg = getattr(os, "killpg", None)
                real_rmtree27 = shutil.rmtree
                state = {"stage": "first", "proc": None,
                         "drain_timeout": "drain-never-called",
                         "wait_timeouts": [], "close_attempts": [],
                         "returncode_at_reraise": "never-snapshotted",
                         "stdout_closed_at_reraise": None,
                         "stderr_closed_at_reraise": None,
                         "removal_interrupted": False, "kill_attempts": [],
                         "real_stdout": None, "real_stderr": None}
                # PROVENANCE: every fault this vector injects is recorded here as it
                # fires, and only entries those exact objects originated are removed
                # from the failure list below (_split_injected), whatever any entry's
                # text says. planted holds the genuine-token vector's UNRECORDED fault.
                injected = []
                planted = []
                # The final-kill vectors reuse the rescue-error vector's staged faults
                # (the child stays alive through the staged cleanup) and differ only
                # in which rescue and final-collection step is injected.
                rescue_like = kind in ("rescue-error", "final-kill-runtime",
                                       "final-kill-interrupt")

                def _inject(fault):
                    injected.append(fault)
                    return fault

                class _FailingClose:
                    def __init__(self, which, exc_factory=None):
                        self.which = which
                        self.exc_factory = exc_factory

                    def close(self):
                        state["close_attempts"].append(self.which)
                        if self.exc_factory is not None:
                            raise _inject(self.exc_factory())
                        raise _inject(OSError("injected close failure (self-test fault)"))

                class _RaisingStr(Exception):
                    # Its __str__ raises, so a diagnostic built from it must come from
                    # the guarded render's repr fallback, never from a crash inside the
                    # cleanup handler.
                    def __str__(self):
                        raise RuntimeError("str render failure (self-test fault)")

                class _RaisingBoth(Exception):
                    # Both renders raise, so only the constant fallback can name it.
                    def __str__(self):
                        raise RuntimeError("str render failure (self-test fault)")

                    def __repr__(self):
                        raise RuntimeError("repr render failure (self-test fault)")

                class _EvilStr(str):
                    # A str SUBCLASS whose own __str__ and __format__ raise: str(exc)
                    # may legally return it, and only a helper that normalizes to an
                    # exact built-in str keeps it out of the later .format of the
                    # diagnostic that embeds the rendered text.
                    def __str__(self):
                        raise RuntimeError("subclass str escape (self-test fault)")

                    def __format__(self, spec):
                        raise RuntimeError("subclass format escape (self-test fault)")

                class _SubclassRendered(Exception):
                    # Its __str__ SUCCEEDS but returns the raising subclass above.
                    def __str__(self):
                        return _EvilStr(
                            "subclass-rendered close failure (self-test fault)")

                class _SubclassRepr(Exception):
                    # Its __str__ RAISES while its __repr__ succeeds but returns the
                    # raising subclass above, so only a repr FALLBACK that normalizes
                    # to an exact built-in str keeps the subclass out of the later
                    # .format of the diagnostic that embeds the rendered text.
                    def __str__(self):
                        raise RuntimeError("str render failure (self-test fault)")

                    def __repr__(self):
                        return _EvilStr(
                            "subclass-repr close failure (self-test fault)")

                class _RaisingStrOSError(OSError):
                    # An OSError whose __str__ raises: the leftover-removal handler
                    # must render it through the guarded helper, never directly.
                    def __str__(self):
                        raise RuntimeError(
                            "leftover removal str render failure (self-test fault)")

                def _fault_communicate(self, *args, **kwargs):
                    if state["stage"] == "first":
                        state["stage"] = "drain"
                        state["proc"] = self
                        deadline = time.monotonic() + 20
                        while time.monotonic() < deadline and not beacon.is_file():
                            time.sleep(0.05)
                        if kind == "already-reaped":
                            # Collect the child's status BEFORE the fault fires: the
                            # staged cleanup must then never signal the collected (and
                            # so possibly reused) pid again.
                            real_kill(self)
                            real_wait(self, timeout=10)
                        if kind == "render-str":
                            state["real_stdout"], self.stdout = (
                                self.stdout, _FailingClose("stdout", lambda: _RaisingStr(
                                    "unrenderable close failure (self-test fault)")))
                        if kind == "render-repr":
                            state["real_stdout"], self.stdout = (
                                self.stdout, _FailingClose("stdout", _RaisingBoth))
                        if kind == "render-strsub":
                            state["real_stdout"], self.stdout = (
                                self.stdout,
                                _FailingClose("stdout", _SubclassRendered))
                        if kind == "render-reprsub":
                            state["real_stdout"], self.stdout = (
                                self.stdout,
                                _FailingClose("stdout", _SubclassRepr))
                        if kind in ("close-stdout", "genuine-token"):
                            state["real_stdout"], self.stdout = (
                                self.stdout, _FailingClose("stdout"))
                        if kind == "close-stderr":
                            state["real_stderr"], self.stderr = (
                                self.stderr, _FailingClose("stderr"))
                        raise original
                    state["drain_timeout"] = kwargs.get("timeout", "no-timeout-argument")
                    if kind in ("drain-error", "drain-wait-error"):
                        raise _inject(OSError("injected drain failure (self-test fault)"))
                    raise _inject(subprocess.TimeoutExpired(
                        cmd="injected drain exhaustion (self-test fault)", timeout=0))

                def _fault_kill(self):
                    if kind == "already-reaped" and self is state["proc"]:
                        # Recording, never killing: the vector holds that the staged
                        # cleanup never reaches a kill once the status is collected.
                        state["kill_attempts"].append("direct")
                        return None
                    # Refusing the kill (and the stage-2 re-kill for the exhausted-reap,
                    # wait-error and rescue-error vectors: a real kill would reap a dead
                    # child through its internal poll, so wait-error's not-reaped entry
                    # would otherwise depend on timing) keeps each vector pure.
                    if (kind in ("kill-error", "reap-exhausted", "wait-error")
                            or rescue_like) and self is state["proc"]:
                        raise _inject(OSError("injected kill failure (self-test fault)"))
                    return real_kill(self)

                def _fault_wait(self, *args, **kwargs):
                    if self is state["proc"]:
                        # Record the bound EVERY wait carries, so an unbounded wait (no
                        # timeout argument at all) goes red below.
                        if "timeout" in kwargs:
                            state["wait_timeouts"].append(kwargs["timeout"])
                        elif args:
                            state["wait_timeouts"].append(args[0])
                        else:
                            state["wait_timeouts"].append("no-timeout-argument")
                    if kind in ("wait-error", "drain-wait-error") and self is state["proc"]:
                        raise _inject(OSError("injected wait failure (self-test fault)"))
                    if (kind in ("kill-error", "reap-exhausted") or rescue_like) \
                            and self is state["proc"]:
                        raise _inject(subprocess.TimeoutExpired(
                            cmd="injected wait exhaustion (self-test fault)", timeout=0))
                    result = real_wait(self, *args, **kwargs)
                    if kind == "genuine-token" and self is state["proc"]:
                        # A GENUINE wait error, never recorded as injected, whose text
                        # carries the close vector's injected token: provenance must
                        # keep it a failure (a message-text filter discards it).
                        fault = OSError(
                            "genuine wait error: injected close failure (self-test fault)")
                        planted.append(fault)
                        raise fault
                    return result

                def _fault_killpg(pgid, sig):
                    if kind == "already-reaped" and state["proc"] is not None \
                            and pgid == state["proc"].pid:
                        state["kill_attempts"].append("group")
                        return None
                    if kind == "kill-error" or rescue_like:
                        raise _inject(OSError("injected group-kill failure (self-test fault)"))
                    if kind == "interrupt-group-kill":
                        raise _inject(KeyboardInterrupt(
                            "injected group-kill interrupt (self-test fault)"))
                    return real_killpg(pgid, sig)

                def _fault_rmtree(path, *args, **kwargs):
                    if (kind in ("interrupt-removal", "render-removal")
                            and not state["removal_interrupted"]
                            and os.path.basename(str(path)).startswith("bounded-child-")):
                        state["removal_interrupted"] = True
                        raise _inject(KeyboardInterrupt(
                            "injected removal interrupt (self-test fault)"))
                    return real_rmtree27(path, *args, **kwargs)

                before = len(failures)
                # Genuine rescue and final-collection failures are kept APART from
                # the injected staged-cleanup entries: rescue_named records ONLY the
                # rescue-error and final-kill vectors' injected rescue and final-
                # collection faults (recognized by exception IDENTITY, never by
                # message text), genuine records every real rescue or final-
                # collection failure, and genuine is appended AFTER the expected-error
                # filter below, so a real failure can never be discarded as an
                # expected injection, whatever its message contains.
                rescue_named = []
                genuine = []
                rescue_kill_fault = (
                    OSError("injected rescue kill failure (self-test fault)")
                    if kind == "rescue-error" else None)
                rescue_wait_fault = (
                    OSError("injected rescue wait failure (self-test fault)")
                    if rescue_like else None)
                final_kill_fault = {
                    "final-kill-runtime": RuntimeError(
                        "injected final kill runtime failure (self-test fault)"),
                    "final-kill-interrupt": KeyboardInterrupt(
                        "injected final kill interrupt (self-test fault)"),
                }.get(kind)
                # The bound EVERY rescue and final-collection wait carried, recorded
                # BEFORE the wait runs (an injected fault included), so a retuned or
                # unbounded collection wait goes red below exactly as a staged one
                # does.
                collection_waits = {"rescue": [], "final": []}

                def _collecting_wait(proc_, phase, fault, *args, **kwargs):
                    if "timeout" in kwargs:
                        collection_waits[phase].append(kwargs["timeout"])
                    elif args:
                        collection_waits[phase].append(args[0])
                    else:
                        collection_waits[phase].append("no-timeout-argument")
                    if fault is not None:
                        raise fault
                    return real_wait(proc_, *args, **kwargs)

                returned = None
                subprocess.Popen.communicate = _fault_communicate
                subprocess.Popen.kill = _fault_kill
                subprocess.Popen.wait = _fault_wait
                shutil.rmtree = _fault_rmtree
                if real_killpg is not None:
                    os.killpg = _fault_killpg
                try:
                    returned = _run_bounded(
                        label27,
                        "import os\n"
                        "import sys\n"
                        "import time\n"
                        "base = {base!r}\n"
                        "tmp_path = base + \"/child.pid.tmp\"\n"
                        "with open(tmp_path, \"w\") as fh:\n"
                        "    fh.write(str(os.getpid()) + \" \" + os.environ.get(\"TMPDIR\", \"\"))\n"
                        "os.rename(tmp_path, base + \"/child.pid\")\n"
                        "time.sleep(40)\n".format(base=str(base)),
                        timeout=30)
                except BaseException as exc:
                    # Snapshots taken AT THE RE-RAISE, before this case's own rescue in
                    # the finally below, so the assertions observe _run_bounded's work,
                    # never the rescue's.
                    snap = state["proc"]
                    state["returncode_at_reraise"] = (
                        None if snap is None else snap.returncode)
                    for pipe_name in ("stdout", "stderr"):
                        pipe = getattr(snap, pipe_name, None) if snap is not None else None
                        state[pipe_name + "_closed_at_reraise"] = getattr(
                            pipe, "closed", None)
                    if exc is not original:
                        raise
                finally:
                    subprocess.Popen.communicate = real_communicate
                    subprocess.Popen.kill = real_kill
                    subprocess.Popen.wait = real_wait
                    shutil.rmtree = real_rmtree27
                    if real_killpg is not None:
                        os.killpg = real_killpg
                    leftover = state["proc"]
                    if leftover is not None and leftover.returncode is None:
                        # The rescue is itself VERIFIED: a rescue kill or wait error
                        # is a named entry; the rescue-error and final-kill vectors'
                        # INJECTED faults go to rescue_named (recognized by exception
                        # identity) while any REAL fault goes to genuine (never
                        # filtered), and a child whose exit status is still
                        # uncollected after the rescue is recorded the same way, then
                        # the FINAL collection below reaps it, so no vector can PASS
                        # while its child is alive. Every step is guarded against ANY
                        # exception (an interruption included), so no step can skip
                        # the next one or escape this finally.
                        rescue_wait_injected = False
                        try:
                            if rescue_kill_fault is not None:
                                raise rescue_kill_fault
                            real_kill(leftover)
                        except BaseException as rescue_exc:
                            (rescue_named if rescue_exc is rescue_kill_fault
                             else genuine).append(
                                "case 27 ({}): the rescue kill of the leftover "
                                "child (pid {}) failed ({}); a rescue failure is a "
                                "named entry, never a silent pass".format(
                                    kind, leftover.pid, _exc_text(rescue_exc)))
                        try:
                            _collecting_wait(leftover, "rescue", rescue_wait_fault,
                                             timeout=10)
                        except BaseException as rescue_exc:
                            rescue_wait_injected = rescue_exc is rescue_wait_fault
                            (rescue_named if rescue_wait_injected
                             else genuine).append(
                                "case 27 ({}): the rescue wait for the leftover "
                                "child (pid {}) failed ({}); a rescue failure is a "
                                "named entry, never a silent pass".format(
                                    kind, leftover.pid, _exc_text(rescue_exc)))
                        if leftover.returncode is None:
                            uncollected_entry = (
                                "case 27 ({}): the rescue could not collect the "
                                "leftover child (pid {}); the case must FAIL rather "
                                "than PASS with a live child".format(
                                    kind, leftover.pid))
                            if rescue_wait_injected:
                                # EXPECTED here: the injected rescue wait fault
                                # fired, so the uncollected state proves the
                                # naming; the final collection below reaps the
                                # child.
                                rescue_named.append(uncollected_entry)
                            else:
                                genuine.append(uncollected_entry)
                            # The FINAL collection, for EVERY vector whose child is
                            # still uncollected: the kill and the bounded wait run
                            # under SEPARATE guards against ANY exception, so a kill
                            # failure of any type never skips the wait, and a REAL
                            # failure of either is a GENUINE entry the expected-
                            # error filter can never discard.
                            try:
                                if final_kill_fault is not None:
                                    raise final_kill_fault
                                real_kill(leftover)
                            except BaseException as final_exc:
                                (rescue_named if final_exc is final_kill_fault
                                 else genuine).append(
                                    "case 27 ({}): the final collection kill of "
                                    "the leftover child (pid {}) failed ({})"
                                    .format(kind, leftover.pid,
                                            _exc_text(final_exc)))
                            try:
                                _collecting_wait(leftover, "final", None, timeout=10)
                            except BaseException as final_exc:
                                genuine.append(
                                    "case 27 ({}): the final collection wait for "
                                    "the leftover child (pid {}) failed ({})"
                                    .format(kind, leftover.pid,
                                            _exc_text(final_exc)))
                    for saved_name in ("real_stdout", "real_stderr"):
                        saved = state[saved_name]
                        if saved is not None:
                            try:
                                saved.close()
                            except BaseException as saved_exc:
                                genuine.append(
                                    "case 27 ({}): closing the saved {} pipe "
                                    "failed ({})".format(kind, saved_name,
                                                         _exc_text(saved_exc)))
                if returned is not None:
                    failures.append("case 27 ({}): the original injected OSError must "
                                    "re-raise out of _run_bounded, got exit {!r}"
                                    .format(kind, returned[0]))
                    failures.extend(genuine)
                    if state["proc"] is not None and state["proc"].returncode is None:
                        failures.append("case 27 ({}): the recorded child (pid {}) "
                                        "has no collected returncode; the case must "
                                        "FAIL rather than PASS with a live child"
                                        .format(kind, state["proc"].pid))
                    return
                added = failures[before:]
                del failures[before:]
                # Per vector: the staged-cleanup STAGES at which an injected fault
                # may be named, and the text each injected entry must render (the
                # render vectors prove the guarded render through that text). The
                # text is checked ONLY among entries the provenance split already
                # attributed to an injected fault; it never selects what is removed.
                killing = ("stage 1 direct kill", "stage 2 re-kill", "stage 2 unreaped")
                stages, expected = {
                    "drain-error": (("stage 2 drain",),
                                    ("injected drain failure (self-test fault)",)),
                    "kill-error": (killing,
                                   ("injected kill failure (self-test fault)",
                                    "was not reaped within")),
                    "reap-exhausted": (killing,
                                       ("was not reaped within",
                                        "injected kill failure (self-test fault)")),
                    "close-stdout": (("stage 3 close",),
                                     ("injected close failure (self-test fault)",)),
                    "close-stderr": (("stage 3 close",),
                                     ("injected close failure (self-test fault)",)),
                    "genuine-token": (("stage 3 close",),
                                      ("injected close failure (self-test fault)",)),
                    "interrupt-group-kill": (
                        ("stage 1 group kill",),
                        ("injected group-kill interrupt (self-test fault)",)),
                    "interrupt-removal": (
                        ("stage 4 removal",),
                        ("injected removal interrupt (self-test fault)",)),
                    "wait-error": (killing + ("stage 2 wait",),
                                   ("injected wait failure (self-test fault)",
                                    "injected kill failure (self-test fault)",
                                    "was not reaped within")),
                    "drain-wait-error": (
                        ("stage 2 drain", "stage 2 wait", "stage 2 unreaped"),
                        ("injected drain failure (self-test fault)",
                         "injected wait failure (self-test fault)",
                         "was not reaped within")),
                    "rescue-error": (killing,
                                     ("injected kill failure (self-test fault)",
                                      "was not reaped within")),
                    "final-kill-runtime": (killing,
                                           ("injected kill failure (self-test fault)",
                                            "was not reaped within")),
                    "final-kill-interrupt": (killing,
                                             ("injected kill failure (self-test fault)",
                                              "was not reaped within")),
                    "render-str": (("stage 3 close",),
                                   ("unrenderable close failure (self-test fault)",)),
                    "render-repr": (("stage 3 close",),
                                    ("<unrenderable _RaisingBoth instance>",)),
                    "render-strsub": (
                        ("stage 3 close",),
                        ("subclass-rendered close failure (self-test fault)",)),
                    "render-reprsub": (
                        ("stage 3 close",),
                        ("subclass-repr close failure (self-test fault)",)),
                    "render-removal": (
                        ("stage 4 removal",),
                        ("injected removal interrupt (self-test fault)",)),
                    "already-reaped": ((), ()),
                }[kind]
                named, kept = _split_injected(added, injected, stages)
                for want in expected:
                    if not any(want in entry for entry in named):
                        failures.append("case 27 ({}): the secondary cleanup failure was "
                                        "not NAMED (no entry originated by an injected "
                                        "fault containing {!r} among {!r})"
                                        .format(kind, want, added))
                if kind == "genuine-token":
                    # The planted GENUINE wait error must survive the split as a kept
                    # failure although its text carries the injected close token; the
                    # vector then drops exactly the entries that planted object
                    # originated (identity), so any OTHER kept entry still fails.
                    planted_kept = [entry for entry in kept
                                    if any(getattr(entry, "origin", None) is fault
                                           for fault in planted)]
                    if not planted or not planted_kept:
                        failures.append("case 27 (genuine-token): a genuine wait error "
                                        "whose text carries an injected token must stay "
                                        "a failure, never be discarded as an injection "
                                        "(planted {}, kept {!r}, all entries {!r})"
                                        .format(len(planted), kept, added))
                    kept = [entry for entry in kept
                            if not any(entry is planted_entry
                                       for planted_entry in planted_kept)]
                failures.extend(kept)
                # Genuine rescue and final-collection failures NEVER pass through the
                # expected-error filter above: they are real failures whatever their
                # text, appended verbatim here.
                failures.extend(genuine)
                rescue_wants = {
                    "rescue-error": (
                        "injected rescue kill failure (self-test fault)",
                        "injected rescue wait failure (self-test fault)",
                        "the rescue could not collect"),
                    "final-kill-runtime": (
                        "injected rescue wait failure (self-test fault)",
                        "the rescue could not collect",
                        "injected final kill runtime failure (self-test fault)"),
                    "final-kill-interrupt": (
                        "injected rescue wait failure (self-test fault)",
                        "the rescue could not collect",
                        "injected final kill interrupt (self-test fault)"),
                }.get(kind)
                if rescue_wants is not None:
                    # The vector proves its rescue and final-collection diagnostics
                    # were produced, in the structure that records ONLY injected
                    # faults.
                    for want_rescue in rescue_wants:
                        if not any(want_rescue in entry for entry in rescue_named):
                            failures.append("case 27 ({}): the injected rescue or "
                                            "final-collection fault was not NAMED (no "
                                            "recorded entry containing {!r} among {!r})"
                                            .format(kind, want_rescue, rescue_named))
                elif rescue_named:
                    failures.append("case 27 ({}): rescue entries were recorded as "
                                    "injected for a vector that injects no rescue "
                                    "fault: {!r}".format(kind, rescue_named))
                if state["proc"] is not None and state["proc"].returncode is None:
                    failures.append("case 27 ({}): the recorded child (pid {}) has "
                                    "no collected returncode after the expected-"
                                    "error filter; the case must FAIL rather than "
                                    "PASS with a live child".format(
                                        kind, state["proc"].pid))
                if kind in ("drain-error", "close-stdout", "close-stderr",
                            "genuine-token", "interrupt-group-kill", "interrupt-removal",
                            "render-str", "render-repr", "render-strsub",
                            "render-reprsub", "render-removal",
                            "already-reaped") and \
                        state["returncode_at_reraise"] is None:
                    failures.append("case 27 ({}): the exit status of the child was never "
                                    "collected at the re-raise (before this case's own "
                                    "rescue) despite a workable reap path".format(kind))
                # Independent literal expectations: 10 is the pinned CONTRACT for the
                # drain bound and for the wait bound, spelled as literals on purpose
                # (never read from _REAP_DRAIN_BOUND or _REAP_WAIT_BOUND), so retuning
                # either constant, or dropping a wait's timeout argument, goes red here
                # instead of silently retuning this test with it.
                if kind != "already-reaped" and state["drain_timeout"] != 10:
                    failures.append("case 27 ({}): the pipe drain must carry timeout=10 "
                                    "(the pinned drain bound), got {!r}"
                                    .format(kind, state["drain_timeout"]))
                if kind != "already-reaped" and (not state["wait_timeouts"] or any(
                        timeout_seen != 10 for timeout_seen in state["wait_timeouts"])):
                    failures.append("case 27 ({}): every bounded-reap wait must carry "
                                    "timeout=10 (the pinned wait bound) and at least one "
                                    "wait must run, got {!r}"
                                    .format(kind, state["wait_timeouts"]))
                # The same literal contract for the case's OWN rescue and final-
                # collection waits (they run after the staged-wait recorder above is
                # restored, so they record through _collecting_wait): every vector
                # whose staged cleanup leaves the child unreaped BY DESIGN must run a
                # rescue wait, every vector that defeats the rescue must run a final
                # wait (after its final kill raised, for the final-kill vectors), and
                # each must carry timeout=10, so an unbounded or retuned collection
                # wait goes red here.
                for phase, must_run in (
                        ("rescue", kind in ("kill-error", "reap-exhausted", "wait-error",
                                            "drain-wait-error") or rescue_like),
                        ("final", rescue_like)):
                    seen_waits = collection_waits[phase]
                    if (must_run and not seen_waits) or any(
                            timeout_seen != 10 for timeout_seen in seen_waits):
                        failures.append("case 27 ({}): every {} wait must carry "
                                        "timeout=10 (the pinned collection bound){}, "
                                        "got {!r}".format(
                                            kind, phase,
                                            " and at least one must run" if must_run
                                            else "", seen_waits))
                if kind == "already-reaped" and state["kill_attempts"]:
                    failures.append("case 27 (already-reaped): the staged cleanup "
                                    "signalled a child whose exit status was already "
                                    "collected ({!r}); a collected pid may be reused "
                                    "and is never a target"
                                    .format(state["kill_attempts"]))
                if kind in ("close-stdout", "close-stderr", "genuine-token", "render-str",
                            "render-repr", "render-strsub", "render-reprsub"):
                    failing = "stderr" if kind == "close-stderr" else "stdout"
                    sibling = "stdout" if kind == "close-stderr" else "stderr"
                    if failing not in state["close_attempts"]:
                        failures.append("case 27 ({}): the failing {} close was never "
                                        "attempted".format(kind, failing))
                    if state[sibling + "_closed_at_reraise"] is not True:
                        failures.append("case 27 ({}): the {} pipe was not closed after "
                                        "the {} close failed; a close failure must never "
                                        "skip the sibling close, got {!r}"
                                        .format(kind, sibling, failing,
                                                state[sibling + "_closed_at_reraise"]))
                if kind == "drain-error" and (
                        state["stdout_closed_at_reraise"] is not True
                        or state["stderr_closed_at_reraise"] is not True):
                    failures.append("case 27 (drain-error): stage 3 must still close both "
                                    "pipes after a stage-2 drain failure, got stdout={!r} "
                                    "stderr={!r}".format(
                                        state["stdout_closed_at_reraise"],
                                        state["stderr_closed_at_reraise"]))
                if not beacon.is_file():
                    failures.append("case 27 ({}): the child was never confirmed alive "
                                    "before the injected fault".format(kind))
                    return
                child_tmpdir = beacon.read_text(encoding="utf-8").partition(" ")[2]
                if kind in ("interrupt-removal", "render-removal"):
                    # The injected interrupt left the child TMPDIR behind BY DESIGN (the
                    # stage-4 guard named it; no retry ran); this case removes the
                    # leftover itself so nothing outlives it. BOTH removal vectors
                    # REQUIRE a non-empty recorded leftover path before proceeding: an
                    # empty path is a named failure, never a silent skip of the local
                    # removal check. The render-removal vector
                    # drives THIS removal handler under an injected OSError whose own
                    # __str__ raises: the diagnostic below renders through _exc_text,
                    # so the entry is still NAMED instead of the render escaping (red
                    # with the exception formatted directly).
                    if not state["removal_interrupted"]:
                        failures.append("case 27 ({}): the injected removal interrupt "
                                        "never fired".format(kind))
                    if not child_tmpdir:
                        failures.append("case 27 ({}): the beacon recorded no child "
                                        "TMPDIR path, so the leftover-removal check "
                                        "could not proceed; a missing path is a named "
                                        "failure, never a silent skip".format(kind))
                        return
                    before_rm = len(failures)
                    try:
                        if kind == "render-removal":
                            raise _inject(_RaisingStrOSError(
                                "injected leftover-removal failure "
                                "(self-test fault)"))
                        real_rmtree27(child_tmpdir)
                    except FileNotFoundError:
                        pass
                    except OSError as exc:
                        _observe("case 27 ({}): could not remove the "
                                 "leftover child TMPDIR {!r} ({})"
                                 .format(kind, child_tmpdir,
                                         _exc_text(exc)), "leftover removal", exc)
                    if kind == "render-removal":
                        added_rm = failures[before_rm:]
                        del failures[before_rm:]
                        named_rm, kept_rm = _split_injected(
                            added_rm, injected, ("leftover removal",))
                        if not any(
                                "could not remove the leftover child TMPDIR" in entry
                                and "injected leftover-removal failure "
                                    "(self-test fault)" in entry
                                for entry in named_rm):
                            failures.append("case 27 (render-removal): a leftover-"
                                            "removal error whose own __str__ raises "
                                            "must still be a NAMED entry through the "
                                            "guarded render, never an escaping render "
                                            "exception; got entries {!r}"
                                            .format(added_rm))
                        failures.extend(kept_rm)
                        try:
                            real_rmtree27(child_tmpdir)
                        except FileNotFoundError:
                            pass
                        except OSError as exc:
                            failures.append("case 27 (render-removal): could not "
                                            "remove the leftover child TMPDIR "
                                            "{!r} ({})".format(child_tmpdir,
                                                               _exc_text(exc)))
                elif not child_tmpdir or not _confirmed_absent(child_tmpdir, label27):
                    failures.append("case 27 ({}): the child TMPDIR {!r} was not removed "
                                    "(or its absence could not be confirmed)"
                                    .format(kind, child_tmpdir))

            _vector_kinds = ["drain-error", "kill-error", "close-stdout", "close-stderr",
                             "interrupt-removal", "wait-error", "drain-wait-error",
                             "rescue-error", "final-kill-runtime",
                             "final-kill-interrupt", "genuine-token", "render-str",
                             "render-repr", "render-strsub", "render-reprsub",
                             "render-removal", "already-reaped"]
            if hasattr(os, "killpg"):
                # The exhausted-reap and group-kill-interrupt vectors need the group
                # kill: the first so its injected kill refusal never has to block a REAL
                # stage-1 direct kill, the second because the interruption is injected
                # INTO the group kill itself.
                _vector_kinds.append("reap-exhausted")
                _vector_kinds.append("interrupt-group-kill")
            else:
                skipped.append("27 reap-exhausted no-os.killpg-on-this-platform")
                skipped.append("27 interrupt-group-kill no-os.killpg-on-this-platform")
            for _kind in _vector_kinds:
                _secondary_fault_case(_kind)

            # 27 (spawn-render): a SPAWN failure whose own render raises drives the
            # REAL launch handler in _run_bounded: the launch diagnostic must render
            # through the guarded helper and NAME the failure (red when the launch
            # diagnostic formats the exception directly: the raising __str__ then
            # escapes the handler, and this vector catches and names the escape).
            class _RaisingStrSpawnOSError(OSError):
                def __str__(self):
                    raise RuntimeError("spawn render failure (self-test fault)")

            real_popen27 = subprocess.Popen
            injected_spawn = []

            def _refusing_popen(*args, **kwargs):
                fault = _RaisingStrSpawnOSError("injected spawn failure (self-test fault)")
                injected_spawn.append(fault)
                raise fault

            before_spawn = len(failures)
            spawn_escape = None
            spawn_result = None
            subprocess.Popen = _refusing_popen
            try:
                spawn_result = _run_bounded("case 27 (spawn-render)",
                                            "raise SystemExit(0)\n", timeout=30)
            except BaseException as exc:
                spawn_escape = exc
            finally:
                subprocess.Popen = real_popen27
            added_spawn = failures[before_spawn:]
            del failures[before_spawn:]
            if spawn_escape is not None:
                failures.append("case 27 (spawn-render): the launch diagnostic must "
                                "render the spawn failure through the guarded "
                                "helper; a {} escaped _run_bounded instead"
                                .format(type(spawn_escape).__name__))
            elif spawn_result != (None, ""):
                failures.append("case 27 (spawn-render): a spawn failure must return "
                                "(None, '') with a named launch failure, got {!r}"
                                .format(spawn_result))
            named_spawn, kept_spawn = _split_injected(
                added_spawn, injected_spawn, ("launch",))
            if not any("could not launch the bounded child" in entry
                       and "injected spawn failure (self-test fault)" in entry
                       for entry in named_spawn):
                failures.append("case 27 (spawn-render): the launch failure was not "
                                "NAMED through the guarded render (no entry naming "
                                "the injected spawn failure); got entries {!r}"
                                .format(added_spawn))
            failures.extend(kept_spawn)

            # 28. _rmtree_verified stays inside its own tree and proves absence. Vector (a):
            #     with the FIRST rmtree attempt refused (injected), a directory symlink
            #     inside the tree pointing at an OUTSIDE directory leaves the mode of that
            #     directory unchanged (the repair lstat-checks every entry and unlinks a
            #     symlink instead of chmodding through it) while the tree is still removed
            #     on the retry. Vector (b): with rmtree refused and lstat on the root
            #     refused (injected), the result is a NAMED cannot-verify failure, never a
            #     silent success. Vector (c): with the first rmtree refused and lstat
            #     refused for one INTERIOR entry (the directory symlink), the repair
            #     records a NAMED classification failure and never chmods the entry it
            #     could not classify (a chmod could follow the link): the OUTSIDE mode
            #     stays unchanged and the tree is still removed on the retry. Every fault
            #     is injected, so the vectors run the same under any runner (a
            #     DAC-bypassing root one included). Vector (e): a GENUINE verification
            #     error whose text carries vector (c)'s token stays a failure beside the
            #     removed injected entry. Each vector removes ONLY the entries its
            #     recorded faults originated (_split_injected), never a whole slice and
            #     never an entry selected by its text.
            base28 = tmp / "case28"
            base28.mkdir()
            outside = base28 / "outside"
            outside.mkdir()
            os.chmod(str(outside), 0o750)
            tree28 = base28 / "tree"
            tree28.mkdir()
            try:
                os.symlink(str(outside), str(tree28 / "link"))
            except OSError as exc:
                failures.append("case 28: NOT RUN: the directory-symlink fixture could not "
                                "be planted ({}); coverage that did not run is a named "
                                "failure".format(exc))
            else:
                real_rmtree = shutil.rmtree
                state28 = {"refusals": 0}

                def _refusing_once_rmtree(path, *args, **kwargs):
                    if state28["refusals"] == 0:
                        state28["refusals"] = 1
                        raise OSError("injected rmtree refusal (self-test fault)")
                    return real_rmtree(path, *args, **kwargs)

                shutil.rmtree = _refusing_once_rmtree
                try:
                    ok28 = _rmtree_verified(tree28, "case 28 symlink confinement")
                finally:
                    shutil.rmtree = real_rmtree
                mode_after = os.lstat(str(outside)).st_mode & 0o7777
                if mode_after != 0o750:
                    failures.append("case 28: the removal repair changed the mode of an "
                                    "OUTSIDE directory through a symlink (0o750 became "
                                    "{:#o}); nothing outside the removed tree may ever be "
                                    "touched".format(mode_after))
                if state28["refusals"] == 0:
                    failures.append("case 28: the injected rmtree refusal never fired")
                if not ok28 or not _confirmed_absent(str(tree28), "case 28"):
                    failures.append("case 28: the tree with an interior symlink was not "
                                    "removed on the retry")

                # Vector (c): entry-level classification refusal.
                base28c = base28 / "entry-refusal"
                base28c.mkdir()
                outside_c = base28c / "outside"
                outside_c.mkdir()
                os.chmod(str(outside_c), 0o750)
                tree28c = base28c / "tree"
                tree28c.mkdir()
                try:
                    os.symlink(str(outside_c), str(tree28c / "link"))
                except OSError as exc:
                    failures.append("case 28: NOT RUN: the entry-refusal symlink fixture "
                                    "could not be planted ({}); coverage that did not run "
                                    "is a named failure".format(exc))
                else:
                    real_lstat_c = os.lstat
                    state28c = {"refusals": 0}
                    # Every injected fault is recorded as it fires; only entries those
                    # exact objects originated are removed below (_split_injected).
                    injected28c = []

                    def _refusing_once_rmtree_c(path, *args, **kwargs):
                        if state28c["refusals"] == 0:
                            state28c["refusals"] = 1
                            fault = OSError("injected rmtree refusal (self-test fault)")
                            injected28c.append(fault)
                            raise fault
                        return real_rmtree(path, *args, **kwargs)

                    def _refusing_entry_lstat(path, *args, **kwargs):
                        if str(path) == str(tree28c / "link"):
                            fault = PermissionError(
                                "injected entry lstat refusal (self-test fault)")
                            injected28c.append(fault)
                            raise fault
                        return real_lstat_c(path, *args, **kwargs)

                    before28c = len(failures)
                    shutil.rmtree = _refusing_once_rmtree_c
                    os.lstat = _refusing_entry_lstat
                    try:
                        ok28c = _rmtree_verified(tree28c, "case 28 entry refusal")
                    finally:
                        shutil.rmtree = real_rmtree
                        os.lstat = real_lstat_c
                    added28c = failures[before28c:]
                    del failures[before28c:]
                    named28c, kept28c = _split_injected(
                        added28c, injected28c, ("removal classify",))
                    if not any("could not classify" in entry for entry in named28c):
                        failures.append("case 28: an entry the repair cannot classify "
                                        "(lstat refused) must be a NAMED failure, never "
                                        "a chmod and never a silent pass; got entries "
                                        "{!r}".format(added28c))
                    failures.extend(kept28c)
                    mode_after_c = os.lstat(str(outside_c)).st_mode & 0o7777
                    if mode_after_c != 0o750:
                        failures.append("case 28: an entry-level lstat refusal led to a "
                                        "chmod through the symlink (0o750 became {:#o}); "
                                        "an unclassifiable entry must be left alone"
                                        .format(mode_after_c))
                    if state28c["refusals"] == 0:
                        failures.append("case 28: the injected rmtree refusal (entry "
                                        "vector) never fired")
                    if not ok28c or not _confirmed_absent(
                            str(tree28c), "case 28 entry refusal"):
                        failures.append("case 28: the tree was not removed on the retry "
                                        "after the entry-level lstat refusal")

                tree28b = base28 / "tree-b"
                tree28b.mkdir()
                real_lstat = os.lstat
                injected28b = []

                def _refusing_lstat(path, *args, **kwargs):
                    if str(path) == str(tree28b):
                        fault = PermissionError("injected lstat refusal (self-test fault)")
                        injected28b.append(fault)
                        raise fault
                    return real_lstat(path, *args, **kwargs)

                def _refusing_rmtree(path, *args, **kwargs):
                    fault = OSError("injected rmtree refusal (self-test fault)")
                    injected28b.append(fault)
                    raise fault

                before28 = len(failures)
                shutil.rmtree = _refusing_rmtree
                os.lstat = _refusing_lstat
                try:
                    ok28b = _rmtree_verified(tree28b, "case 28 verification")
                finally:
                    shutil.rmtree = real_rmtree
                    os.lstat = real_lstat
                added28 = failures[before28:]
                del failures[before28:]
                # Only the entries the injected refusals originated are removed; any
                # other entry stays a failure whatever its text.
                named28, kept28 = _split_injected(added28, injected28b, ("removal verify",))
                if ok28b or not any("could not be verified" in entry
                                    for entry in named28):
                    failures.append("case 28: an unverifiable removal (lstat refused) must "
                                    "be a NAMED failure, never a silent success; got "
                                    "result={!r} entries={!r}".format(ok28b, added28))
                failures.extend(kept28)
                real_rmtree(str(tree28b))

                # Vector (e): the provenance filter keeps a GENUINE failure whose text
                # carries an injected token. The first rmtree and the interior link's
                # lstat are refused (injected and recorded, as in vector (c)); after
                # the real retry removes the tree, the verification lstat of the root
                # raises a PLANTED genuine error, never recorded as injected, whose
                # text carries vector (c)'s token. The injected classification entry
                # is removed; the planted cannot-verify entry must stay a failure (a
                # message-text or whole-slice filter discards it), and the vector then
                # drops exactly the entries that planted object originated.
                base28e = base28 / "genuine-token"
                base28e.mkdir()
                tree28e = base28e / "tree"
                tree28e.mkdir()
                try:
                    os.symlink(str(base28e), str(tree28e / "link"))
                except OSError as exc:
                    failures.append("case 28: NOT RUN: the genuine-token symlink fixture "
                                    "could not be planted ({}); coverage that did not run "
                                    "is a named failure".format(exc))
                else:
                    injected28e = []
                    planted28e = []
                    state28e = {"refusals": 0}

                    def _refusing_once_rmtree_e(path, *args, **kwargs):
                        if state28e["refusals"] == 0:
                            state28e["refusals"] = 1
                            fault = OSError("injected rmtree refusal (self-test fault)")
                            injected28e.append(fault)
                            raise fault
                        return real_rmtree(path, *args, **kwargs)

                    def _planting_lstat(path, *args, **kwargs):
                        if str(path) == str(tree28e / "link"):
                            fault = PermissionError(
                                "injected entry lstat refusal (self-test fault)")
                            injected28e.append(fault)
                            raise fault
                        try:
                            return real_lstat(path, *args, **kwargs)
                        except FileNotFoundError:
                            if str(path) == str(tree28e) and not planted28e:
                                fault = PermissionError(
                                    "genuine root lstat error: could not classify "
                                    "(self-test fault)")
                                planted28e.append(fault)
                                raise fault
                            raise

                    before28e = len(failures)
                    shutil.rmtree = _refusing_once_rmtree_e
                    os.lstat = _planting_lstat
                    try:
                        ok28e = _rmtree_verified(tree28e, "case 28 genuine token")
                    finally:
                        shutil.rmtree = real_rmtree
                        os.lstat = real_lstat
                    added28e = failures[before28e:]
                    del failures[before28e:]
                    named28e, kept28e = _split_injected(
                        added28e, injected28e, ("removal classify",))
                    planted_kept28e = [entry for entry in kept28e
                                       if any(getattr(entry, "origin", None) is fault
                                              for fault in planted28e)]
                    if not any("could not classify" in entry for entry in named28e):
                        failures.append("case 28 (genuine token): the injected "
                                        "classification refusal was not NAMED; got "
                                        "entries {!r}".format(added28e))
                    if ok28e or not planted_kept28e:
                        failures.append("case 28 (genuine token): a genuine "
                                        "verification error whose text carries an "
                                        "injected token must stay a failure, never be "
                                        "discarded as an injection (result {!r}, "
                                        "planted {}, kept {!r}, all entries {!r})"
                                        .format(ok28e, len(planted28e), kept28e,
                                                added28e))
                    failures.extend(entry for entry in kept28e
                                    if not any(entry is planted_entry
                                               for planted_entry in planted_kept28e))
                    if not _confirmed_absent(str(tree28e), "case 28 genuine token"):
                        failures.append("case 28 (genuine token): the tree was not "
                                        "removed on the retry")

                # Vector (d): the ROOT itself is a symlink to an outside directory and
                # cannot be unlinked (its parent directory is read-only, mode 0o500):
                # _rmtree_verified must NEVER walk it (os.walk follows a root symlink
                # into the outside tree, where the repair would chmod outside entries),
                # must leave the outside subdirectory's mode unchanged, and must name
                # the failure. Skipped, named, where the runner's identity defeats the
                # 0o500 fixture (a DAC bypass such as root), as in cases 5 and 10.
                base28d = base28 / "root-link"
                base28d.mkdir()
                outside_d = base28d / "outside"
                outside_d.mkdir()
                inner_d = outside_d / "sub"
                inner_d.mkdir()
                os.chmod(str(inner_d), 0o750)
                holder_d = base28d / "holder"
                holder_d.mkdir()
                root_link = holder_d / "tree"
                try:
                    os.symlink(str(outside_d), str(root_link))
                except OSError as exc:
                    failures.append("case 28: NOT RUN: the root-symlink fixture could "
                                    "not be planted ({}); coverage that did not run is "
                                    "a named failure".format(exc))
                else:
                    os.chmod(str(holder_d), 0o500)
                    if os.access(str(holder_d), os.W_OK):
                        skipped.append("28 root-symlink-unremovable")
                        os.chmod(str(holder_d), 0o700)
                    else:
                        # This refusal comes from the fixture, not an injection, so the
                        # vector RECORDS the exact exception os.unlink raises for the
                        # root link as it fires; only the entry that object originated
                        # is removed below, never an entry selected by its text.
                        real_unlink_d = os.unlink
                        observed28d = []

                        def _observing_unlink(path, *args, **kwargs):
                            try:
                                return real_unlink_d(path, *args, **kwargs)
                            except OSError as exc:
                                if str(path) == str(root_link):
                                    observed28d.append(exc)
                                raise

                        before28d = len(failures)
                        os.unlink = _observing_unlink
                        try:
                            ok28d = _rmtree_verified(root_link, "case 28 root symlink")
                        finally:
                            os.unlink = real_unlink_d
                            os.chmod(str(holder_d), 0o700)
                        added28d = failures[before28d:]
                        del failures[before28d:]
                        named28d, kept28d = _split_injected(
                            added28d, observed28d, ("removal root unlink",))
                        if ok28d or not any(
                                "is a symlink that could not be unlinked" in entry
                                for entry in named28d):
                            failures.append("case 28: an unremovable ROOT symlink must "
                                            "be a NAMED failure and never a success; "
                                            "got result={!r} entries={!r}"
                                            .format(ok28d, added28d))
                        failures.extend(kept28d)
                        mode_after_d = os.lstat(str(inner_d)).st_mode & 0o7777
                        if mode_after_d != 0o750:
                            failures.append("case 28: an unremovable root symlink led "
                                            "to a walk of the OUTSIDE tree (the outside "
                                            "subdirectory's 0o750 became {:#o}); a root "
                                            "the helper cannot confirm as a directory "
                                            "is never walked".format(mode_after_d))
                        if not os.path.islink(str(root_link)):
                            failures.append("case 28: the unremovable-root fixture did "
                                            "not hold (the root symlink is gone), so "
                                            "the vector proved nothing")

            # 29. The suite's OWN final cleanup: a fault in the final removal of the
            #     suite temporary tree never replaces an escaping ORIGINAL exception and
            #     never skips the printing of the named failures. A nested child suite is
            #     given an escaping original (run itself raises) plus a final removal
            #     that raises; it must still print the escaping-failure block with the
            #     removal fault NAMED inside it, and the last traceback line must be the
            #     ORIGINAL, never the removal fault.
            code, out = _run_bounded(
                "final-removal fault (case 29)",
                "import os\n"
                "import shutil\n"
                "import sys\n"
                "sys.path.insert(0, {tools!r})\n"
                "import gen_hooks\n"
                "_real_rmtree = shutil.rmtree\n"
                "\n"
                "\n"
                "def _faulting_rmtree(path, *args, **kwargs):\n"
                "    if os.path.basename(str(path)).startswith(\"aiqt-gen-hooks-selftest-\"):\n"
                "        raise RuntimeError(\"injected final-removal fault (self-test fault)\")\n"
                "    return _real_rmtree(path, *args, **kwargs)\n"
                "\n"
                "\n"
                "def _raising_run(*args, **kwargs):\n"
                "    raise RuntimeError(\"injected escaping original (self-test fault)\")\n"
                "\n"
                "\n"
                "shutil.rmtree = _faulting_rmtree\n"
                "gen_hooks.run = _raising_run\n"
                "sys.exit(gen_hooks.self_test_main(_nested=True))\n".format(
                    tools=tools_dir))
            if code is not None and (
                    code == 0
                    or "SELF-TEST FAIL (an exception is escaping" not in out
                    or "injected final-removal fault (self-test fault)" not in out
                    or not out.rstrip().endswith(
                        "injected escaping original (self-test fault)")):
                failures.append("case 29: a fault in the final suite removal must be a "
                                "named failure printed beside the escaping ORIGINAL "
                                "exception, never a replacement of it, got exit {!r} "
                                "(tail {!r})".format(code, out[-400:]))

        # 30. The deadline relation. Each case rewrites the stub's two deadline lines; a refused case
        #     exits 2 (fail closed) and an accepted one generates (exit 0).
        def deadline_case(label, text, want):
            tree = tmp / ("deadline-" + label)
            tree.mkdir()
            _build_tree(tree)
            script = tree / ".aiqt" / "core" / "hooks" / "scripts" / SCRIPT_NAME
            body = script.read_text(encoding="utf-8")
            default_lines = _SCRIPT_DEADLINE.format(timeout=TIMEOUT, margin="2.0")
            if default_lines not in body:
                failures.append("self-test setup: the stub carries no deadline lines")
            script.write_text(body.replace(default_lines, text), encoding="utf-8")
            if run_quiet(tree, check=False) != want:
                failures.append("deadline relation ({}): expected exit {}".format(label, want))
        deadline_case("mirror-differs", _SCRIPT_DEADLINE.format(timeout=TIMEOUT + 1, margin="2.0"), 2)
        deadline_case("no-mirror", "PRETOOL_BUDGET_SECONDS = HOOK_TIMEOUT_SECONDS - 2.0\n", 2)
        deadline_case("no-budget", "HOOK_TIMEOUT_SECONDS = {}\n".format(TIMEOUT), 2)
        deadline_case("literal-budget", "HOOK_TIMEOUT_SECONDS = {}\nPRETOOL_BUDGET_SECONDS = 8.0\n"
                      .format(TIMEOUT), 2)
        # A second binding of either name, in any form, fails closed even beside the one accepted line.
        accepted = _SCRIPT_DEADLINE.format(timeout=TIMEOUT, margin="2.0")
        for label, extra in (("budget-rebound", "PRETOOL_BUDGET_SECONDS = 30\n"),
                             ("budget-augmented", "PRETOOL_BUDGET_SECONDS += 30\n"),
                             ("budget-tuple", "PRETOOL_BUDGET_SECONDS, _other = 30, 0\n"),
                             ("budget-global", "def _rebind():\n    global PRETOOL_BUDGET_SECONDS\n"
                                               "    PRETOOL_BUDGET_SECONDS = 30\n"),
                             ("timeout-augmented", "HOOK_TIMEOUT_SECONDS += 50\n"),
                             ("budget-param", "def _probe(argv, PRETOOL_BUDGET_SECONDS=30):\n    return argv\n"),
                             ("budget-posonly-param", "def _probe(PRETOOL_BUDGET_SECONDS, /):\n    return 0\n"),
                             ("budget-kwonly-param", "def _probe(*, PRETOOL_BUDGET_SECONDS=30):\n    return 0\n"),
                             ("budget-vararg", "def _probe(*PRETOOL_BUDGET_SECONDS):\n    return 0\n"),
                             ("budget-kwarg", "def _probe(**PRETOOL_BUDGET_SECONDS):\n    return 0\n"),
                             ("budget-async-param",
                              "async def _probe(PRETOOL_BUDGET_SECONDS=30):\n    return 0\n"),
                             ("budget-lambda-param", "_PROBE = lambda PRETOOL_BUDGET_SECONDS=30: 0\n"),
                             ("budget-typevar", "def _probe[PRETOOL_BUDGET_SECONDS]():\n    return 0\n"),
                             ("budget-paramspec", "class _Probe[**PRETOOL_BUDGET_SECONDS]:\n    pass\n"),
                             ("budget-typevartuple", "type _Probe[*PRETOOL_BUDGET_SECONDS] = tuple\n"),
                             ("timeout-param", "def _probe(HOOK_TIMEOUT_SECONDS=50):\n    return 0\n")):
            deadline_case(label, accepted + extra, 2)
        # A parameter whose default only reads the budget is no binding of it, so it generates.
        deadline_case("budget-param-default-read",
                      accepted + "def _probe(budget=PRETOOL_BUDGET_SECONDS):\n    return budget\n", 0)
        deadline_case("budget-line-in-string", "HOOK_TIMEOUT_SECONDS = {}\n_TEXT = '''\nPRETOOL_BUDGET_SECONDS = "
                      "HOOK_TIMEOUT_SECONDS - 2.0\n'''\nPRETOOL_BUDGET_SECONDS = 30\n".format(TIMEOUT), 2)
        deadline_case("budget-read-only", accepted + "_BUDGET_COPY = PRETOOL_BUDGET_SECONDS\n", 0)
        for margin, want in ((DEADLINE_MIN_MARGIN - 0.1, 2), (DEADLINE_MIN_MARGIN, 0),
                             (DEADLINE_MIN_MARGIN + 0.1, 0), (TIMEOUT - 0.1, 0), (TIMEOUT, 2),
                             (TIMEOUT + 0.1, 2)):
            text = "{:g}".format(margin)
            deadline_case("margin-" + text, _SCRIPT_DEADLINE.format(timeout=TIMEOUT, margin=text), want)

        # 31. The optional per-hook timeout: an integer from TIMEOUT_MIN to TIMEOUT_MAX seconds. Each end
        #     is tested just inside, exactly at, and just outside it; a bool is refused explicitly (a TOML
        #     true parses as a Python bool, an int subclass that would otherwise pass as 1), and a string
        #     and a float are refused as non-integers.
        def timeout_case(label, toml_value, want):
            tree = tmp / ("timeout-" + label)
            tree.mkdir()
            _build_tree(tree)
            _mutate(tree, 'default = "block"', 'default = "block"\ntimeout = {}'.format(toml_value))
            if run_quiet(tree, check=False) != want:
                failures.append("per-hook timeout ({}): expected exit {}".format(label, want))
        for label, toml_value, want in (("below-min", TIMEOUT_MIN - 1, 2), ("at-min", TIMEOUT_MIN, 0),
                                        ("inside-min", TIMEOUT_MIN + 1, 0),
                                        ("inside-max", TIMEOUT_MAX - 1, 0), ("at-max", TIMEOUT_MAX, 0),
                                        ("above-max", TIMEOUT_MAX + 1, 2),
                                        ("bool", "true", 2), ("string", '"10"', 2), ("float", 1.5, 2)):
            timeout_case(label, toml_value, want)
        # The optional [plugin] keys validate fail-closed too. The version strings are STRICT
        # MAJOR.MINOR.PATCH: a non-string, a missing component, a trailing newline (which a $-anchored
        # regex accepts), a leading zero and non-ASCII digits (which \d accepts) are each refused,
        # while "0.0.0" is legal (zero itself is not a leading zero).
        plug_anchor = 'homepage = "https://example.invalid"'
        for label, addition, want in (
                ("switch-nonbool", 'on-failure-render = "yes"', 2),
                ("minver-shape", 'claude-code-min-version = "2.1"', 2),
                ("minver-nonstring", "claude-code-min-version = 2", 2),
                ("minver-trailing-newline", 'claude-code-min-version = "2.1.295\\n"', 2),
                ("minver-leading-zero", 'claude-code-min-version = "02.1.295"', 2),
                ("minver-nonascii-digits",
                 'claude-code-min-version = "\u0662.\u0661.\u0662\u0669\u0665"', 2),
                ("minver-zeros", 'claude-code-min-version = "0.0.0"', 0)):
            tree = tmp / ("plugkey-" + label)
            tree.mkdir()
            _build_tree(tree)
            _mutate(tree, plug_anchor, plug_anchor + "\n" + addition)
            rc = run_quiet(tree, check=(want != 0))
            if rc != want:
                failures.append("[plugin] {}: expected exit {}, got {}".format(label, want, rc))
        # The [plugin] version goes through the same regex; one strictness vector rides along.
        vzero = tmp / "plugkey-version-leading-zero"
        vzero.mkdir()
        _build_tree(vzero)
        _mutate(vzero, 'version = "0.1.0"', 'version = "01.1.0"')
        if run_quiet(vzero, check=True) != 2:
            failures.append("[plugin] version-leading-zero: expected exit 2 (fail-closed)")

        # 32. OFF is byte-identity, for an explicitly false switch AND for an ABSENT one (each its own
        #     tree, so a regression that treats only an explicit false as off is caught): an authored
        #     per-hook timeout and the optional [plugin] keys change NOTHING in the rendered hooks.json,
        #     which stays byte-identical to a tree authoring none of them, with no onFailure key
        #     anywhere. The baseline render itself is pinned to spelled-out expected bytes (the case-16
        #     idiom: never built from the module constants), so a rendering regression shared by both
        #     sides of the byte comparison cannot hide.
        ofr_base = tmp / "ofr-base"
        ofr_base.mkdir()
        _build_tree(ofr_base)
        ofr_off = tmp / "ofr-off"
        ofr_off.mkdir()
        _build_tree(ofr_off)
        _mutate(ofr_off, plug_anchor,
                plug_anchor + '\nclaude-code-min-version = "2.1.295"\non-failure-render = false')
        _mutate(ofr_off, 'default = "block"', 'default = "block"\ntimeout = 45')
        ofr_absent = tmp / "ofr-absent"
        ofr_absent.mkdir()
        _build_tree(ofr_absent)
        _mutate(ofr_absent, plug_anchor, plug_anchor + '\nclaude-code-min-version = "2.1.295"')
        _mutate(ofr_absent, 'default = "block"', 'default = "block"\ntimeout = 45')
        if (run_quiet(ofr_base, check=False) != 0 or run_quiet(ofr_off, check=False) != 0
                or run_quiet(ofr_absent, check=False) != 0):
            failures.append("off-switch byte-identity setup: all three trees expected a clean generate")
        else:
            base_json = (ofr_base / HOOKS_JSON_REL).read_text(encoding="utf-8")
            want_base = (
                '{\n'
                '  "description": "AIQT Guardrails mechanical-enforcement hooks, generated from'
                ' .aiqt/core/hooks/manifest.toml by tools/gen_hooks.py; do not hand-edit.",\n'
                '  "hooks": {\n'
                '    "PreToolUse": [\n'
                '      {\n'
                '        "matcher": "Bash",\n'
                '        "hooks": [\n'
                '          {\n'
                '            "type": "command",\n'
                '            "command": "python3",\n'
                '            "args": [\n'
                '              "-I",\n'
                '              "${CLAUDE_PLUGIN_ROOT}/hooks/scripts/aiqt_hooks.py",\n'
                '              "test_handler"\n'
                '            ],\n'
                '            "timeout": 10\n'
                '          }\n'
                '        ]\n'
                '      }\n'
                '    ]\n'
                '  }\n'
                '}\n')
            if base_json != want_base:
                failures.append("the baseline hooks.json must match the spelled-out expected bytes")
            for label, tree in (("false", ofr_off), ("absent", ofr_absent)):
                other_json = (tree / HOOKS_JSON_REL).read_text(encoding="utf-8")
                if base_json != other_json:
                    failures.append("with on-failure-render {}, an authored timeout and the optional "
                                    "[plugin] keys must render byte-identical hooks.json".format(label))
                if "onFailure" in other_json:
                    failures.append("with on-failure-render {}, no onFailure key may render"
                                    .format(label))

        # 33. ON renders EVERY launcher with its configured timeout (the authored value, or TIMEOUT
        #     where none is authored), and exactly the enforce-stage PreToolUse block hooks also carry
        #     onFailure "block": an implicit-enforce and an explicit-enforce block hook carry it, while
        #     a bake-stage PreToolUse block hook, a PreToolUse warn (bake) hook, a Stop block hook and
        #     a TeammateIdle block hook each render their authored timeout WITHOUT it. The bake-stage
        #     BLOCK hook discriminates the stage clause on its own (the warn hook is excluded by its
        #     default already), and every excluded hook authors a distinct timeout, so "no onFailure"
        #     never collapses into "no authored timeout". The contract is then shown DISCRIMINATING
        #     against three mutant outputs: one dropping every onFailure key, one resetting every
        #     timeout to the default, and one writing an explicit JSON null where the key must be
        #     absent, each of which it must catch.
        ofr_on = tmp / "ofr-on"
        ofr_on.mkdir()
        _build_tree(ofr_on)
        _mutate(ofr_on, plug_anchor,
                plug_anchor + '\nclaude-code-min-version = "2.1.295"\non-failure-render = true')
        _mutate(ofr_on, 'default = "block"', 'default = "block"\ntimeout = 45')
        on_script = ofr_on / ".aiqt" / "core" / "hooks" / "scripts" / SCRIPT_NAME
        on_script.write_text(on_script.read_text(encoding="utf-8")
                             + "def enforce_handler(data):\n    return (0, None, None)\n"
                               "def bake_handler(data):\n    return (0, None, None)\n"
                               "def warn_handler(data):\n    return (0, None, None)\n"
                               "def stop_handler(data):\n    return (0, None, None)\n"
                               "def idle_handler(data):\n    return (0, None, None)\n", encoding="utf-8")
        on_manifest = ofr_on / ".aiqt" / "core" / "hooks" / "manifest.toml"
        on_manifest.write_text(on_manifest.read_text(encoding="utf-8") + (
            '\n[[hook]]\nid = "selftest-enforce-block"\nrules = ["tsthk1"]\nplatform = "claude-code"\n'
            'event = "PreToolUse"\nmatcher = "Bash"\nhandler = "enforce_handler"\ndefault = "block"\n'
            'stage = "enforce"\ntimeout = 20\nclass = "b"\n'
            'residue = "An explicit-enforce block self-test control."\n'
            '\n[[hook]]\nid = "selftest-bake-block"\nrules = ["tsthk1"]\nplatform = "claude-code"\n'
            'event = "PreToolUse"\nmatcher = "Bash"\nhandler = "bake_handler"\ndefault = "block"\n'
            'stage = "bake"\ntimeout = 25\nclass = "b"\n'
            'residue = "A bake block self-test control."\n'
            '\n[[hook]]\nid = "selftest-warn-bake"\nrules = ["tsthk1"]\nplatform = "claude-code"\n'
            'event = "PreToolUse"\nmatcher = "Bash"\nhandler = "warn_handler"\ndefault = "warn"\n'
            'stage = "bake"\ntimeout = 15\nclass = "b"\nresidue = "A warn bake self-test control."\n'
            '\n[[hook]]\nid = "selftest-stop-block"\nrules = ["tsthk1"]\nplatform = "claude-code"\n'
            'event = "Stop"\nhandler = "stop_handler"\ndefault = "block"\ntimeout = 30\nclass = "b"\n'
            'residue = "A Stop self-test control."\n'
            '\n[[hook]]\nid = "selftest-idle-block"\nrules = ["tsthk1"]\nplatform = "claude-code"\n'
            'event = "TeammateIdle"\nhandler = "idle_handler"\ndefault = "block"\ntimeout = 35\n'
            'class = "b"\nresidue = "A TeammateIdle self-test control."\n'), encoding="utf-8")

        def onfailure_findings(text):
            """The case-33 contract over one rendered hooks.json: per (event, handler), the onFailure
            key's PRESENCE, its value (None where absent, so a rendered JSON null is distinguished from
            an absent key by the presence flag, never conflated by get()) and the timeout, compared as
            a whole map."""
            try:
                rendered = json.loads(text)
            except ValueError as exc:
                return ["unparseable hooks.json: {}".format(exc)]
            got = {}
            for event, entries in rendered.get("hooks", {}).items():
                for e in entries:
                    for h in e.get("hooks", ()):
                        got[(event, h["args"][-1])] = ("onFailure" in h, h.get("onFailure"),
                                                       h.get("timeout"))
            want = {("PreToolUse", "test_handler"): (True, "block", 45),
                    ("PreToolUse", "enforce_handler"): (True, "block", 20),
                    ("PreToolUse", "bake_handler"): (False, None, 25),
                    ("PreToolUse", "warn_handler"): (False, None, 15),
                    ("Stop", "stop_handler"): (False, None, 30),
                    ("TeammateIdle", "idle_handler"): (False, None, 35)}
            if got != want:
                return ["rendered onFailure/timeout map {} does not equal the expected {}"
                        .format(got, want)]
            return []

        if run_quiet(ofr_on, check=False) != 0:
            failures.append("on-failure-render true: generation expected exit 0")
        else:
            on_json = (ofr_on / HOOKS_JSON_REL).read_text(encoding="utf-8")
            probs = onfailure_findings(on_json)
            if probs:
                failures.append("on-failure-render true: " + "; ".join(probs))
            mutant = json.loads(on_json)
            for e in mutant["hooks"]["PreToolUse"]:
                for h in e["hooks"]:
                    h.pop("onFailure", None)
            if not onfailure_findings(json.dumps(mutant, indent=2) + "\n"):
                failures.append("a mutant output dropping onFailure must fail the case-33 contract")
            mutant = json.loads(on_json)
            for entries in mutant["hooks"].values():
                for e in entries:
                    for h in e["hooks"]:
                        h["timeout"] = TIMEOUT
            if not onfailure_findings(json.dumps(mutant, indent=2) + "\n"):
                failures.append("a mutant output resetting the configured timeout must fail the "
                                "case-33 contract")
            mutant = json.loads(on_json)
            for entries in mutant["hooks"].values():
                for e in entries:
                    for h in e["hooks"]:
                        if "onFailure" not in h:
                            h["onFailure"] = None
            if not onfailure_findings(json.dumps(mutant, indent=2) + "\n"):
                failures.append("a mutant output writing an explicit null onFailure where the key "
                                "must be absent must fail the case-33 contract")

        # The onFailure render predicate itself, one clause at a time, with direct render_hooks_json
        # calls: the event, default and stage clauses are each discriminated, including the PreToolUse
        # warn + enforce combination, which load_manifest refuses end-to-end (the default clause is
        # defence in depth behind that refusal, so only a render-level vector can reach it).
        def rendered_onfailure(hook):
            launcher = json.loads(render_hooks_json([hook], on_failure_render=True))[
                "hooks"][hook["event"]][0]["hooks"][0]
            return "onFailure" in launcher
        for label, tweaks, want_key in (("enforce-block", {"stage": "enforce"}, True),
                                        ("implicit-enforce-block", {}, True),
                                        ("bake-block", {"stage": "bake"}, False),
                                        ("enforce-warn", {"default": "warn"}, False),
                                        ("stop-block", {"event": "Stop"}, False)):
            hook = {"id": "selftest-direct", "event": "PreToolUse", "matcher": "Bash",
                    "handler": "direct_handler", "default": "block"}
            hook.update(tweaks)
            if hook["event"] != "PreToolUse":
                del hook["matcher"]
            if rendered_onfailure(hook) != want_key:
                failures.append("render-level onFailure predicate ({}): the key was expected to be "
                                "{}".format(label, "present" if want_key else "absent"))

        # 34. The project settings render is OUTSIDE the switch: with on-failure-render true and
        #     authored per-hook timeouts, .claude/settings.json stays byte-identical to a project tree
        #     authoring neither (always the default timeout, never an onFailure key), while the same
        #     tree's hooks.json must show the switch applied to the SAME control, so this case cannot
        #     pass with a switch that silently failed to apply.
        proj_plain = tmp / "ofr-proj-plain"
        proj_plain.mkdir()
        _build_project_tree(proj_plain)
        proj_on = tmp / "ofr-proj-on"
        proj_on.mkdir()
        _build_project_tree(proj_on)
        _mutate(proj_on, plug_anchor,
                plug_anchor + '\nclaude-code-min-version = "2.1.295"\non-failure-render = true')
        _mutate(proj_on, 'default = "block"', 'default = "block"\ntimeout = 45')
        if run_project(proj_plain, check=False) != 0 or run_project(proj_on, check=False) != 0:
            failures.append("project-settings switch case: both trees expected a clean generate")
        else:
            plain_settings = (proj_plain / PROJECT_SETTINGS_REL).read_text(encoding="utf-8")
            on_settings = (proj_on / PROJECT_SETTINGS_REL).read_text(encoding="utf-8")
            if on_settings != plain_settings:
                failures.append("with on-failure-render true, .claude/settings.json must stay "
                                "byte-identical to a project tree authoring no optional keys")
            if "onFailure" in on_settings or '"timeout": 45' in on_settings:
                failures.append("the project settings must never render an onFailure key or an "
                                "authored timeout")
            on_hooks = (proj_on / HOOKS_JSON_REL).read_text(encoding="utf-8")
            if '"onFailure": "block"' not in on_hooks or '"timeout": 45' not in on_hooks:
                failures.append("project-settings switch case: hooks.json must show the switch "
                                "applied (the authored timeout and onFailure on the project control)")

        # 35. With on-failure-render true, an authored timeout at or below the stub's PreToolUse budget
        #     plus the margin its own deadline line reserves (10 seconds with the stub's lines) fails
        #     closed: it exits 2 with a message naming the hook and the minimum, and one second above it
        #     generates and renders. The boundary values and the minimum are spelled literally (never
        #     built from the module constants). Each is tested just below, exactly at and just above the
        #     boundary on a PreToolUse block hook and on a Stop hook (the rule covers every event); a
        #     stub whose margin is 3.5 moves the budget but not the boundary, and its refusal names the
        #     budget and margin read from that stub, so a boundary built from a literal margin is caught.
        #     The rule's scope is pinned by shape: a warn (bake) hook and a bake-stage block hook, which
        #     never carry onFailure, and a second hook behind a first that authors a fitting 11, are each
        #     refused at 9 and generate at 11, so a check narrowed to block defaults, to the enforce
        #     stage or to the first hook is caught. With the switch false or absent, 9, 10 and 11 still
        #     generate and render the default 10 (the off render is unchanged).
        def fit_case(label, switch_line, timeout, want, event="PreToolUse", margin="2.0", needles=(),
                     shape="block"):
            tree = tmp / ("fit-" + label)
            tree.mkdir()
            _build_tree(tree)
            if switch_line:
                _mutate(tree, plug_anchor, plug_anchor + "\n" + switch_line)
            first_lines = {"block": 'default = "block"', "warn": 'default = "warn"\nstage = "bake"',
                           "bake": 'default = "block"\nstage = "bake"', "second": 'default = "block"'}[shape]
            _mutate(tree, 'default = "block"', first_lines + "\ntimeout = {}".format(
                11 if shape == "second" else timeout))
            if shape == "second":
                hooks_dir = tree / ".aiqt" / "core" / "hooks"
                for path, tail in ((hooks_dir / "manifest.toml", (
                        '\n[[hook]]\nid = "selftest-second"\nrules = ["tsthk1"]\nplatform = "claude-code"\n'
                        'event = "PreToolUse"\nmatcher = "Bash"\nhandler = "second_handler"\n'
                        'default = "block"\ntimeout = {}\nclass = "b"\n'
                        'residue = "A second self-test control."\n'.format(timeout))),
                        (hooks_dir / "scripts" / SCRIPT_NAME,
                         "def second_handler(data):\n    return (0, None, None)\n")):
                    path.write_text(path.read_text(encoding="utf-8") + tail, encoding="utf-8")
            if event != "PreToolUse":
                _mutate(tree, 'event = "PreToolUse"\nmatcher = "Bash"', 'event = "{}"'.format(event))
            if margin != "2.0":
                script = tree / ".aiqt" / "core" / "hooks" / "scripts" / SCRIPT_NAME
                body = script.read_text(encoding="utf-8")
                default_lines = _SCRIPT_DEADLINE.format(timeout=TIMEOUT, margin="2.0")
                if default_lines not in body:
                    failures.append("self-test setup: the stub carries no deadline lines")
                script.write_text(body.replace(default_lines, _SCRIPT_DEADLINE.format(
                    timeout=TIMEOUT, margin=margin)), encoding="utf-8")
            out = io.StringIO()
            with redirect_stdout(out):
                rc = run(tree, False, project_ids=())
            if rc != want:
                failures.append("dispatcher-fit timeout ({}): expected exit {}, got {}".format(label, want, rc))
                return
            for needle in needles:
                if needle not in out.getvalue():
                    failures.append("dispatcher-fit timeout ({}): the refusal must name {!r}, got {!r}"
                                    .format(label, needle, out.getvalue().strip()))
            if want == 0:
                rendered = json.loads((tree / HOOKS_JSON_REL).read_text(encoding="utf-8"))
                handler = "second_handler" if shape == "second" else "test_handler"
                launchers = [h for e in rendered["hooks"][event] for h in e["hooks"] if h["args"][-1] == handler]
                got = launchers[0].get("timeout") if len(launchers) == 1 else launchers
                expected = timeout if switch_line == "on-failure-render = true" else 10
                if got != expected:
                    failures.append("dispatcher-fit timeout ({}): expected a rendered timeout of {}, got {!r}"
                                    .format(label, expected, got))
        switch_on = "on-failure-render = true"
        refusal = ("[[hook]] selftest-control", "minimum authored timeout is 11")
        for label, switch_line, timeout, want, event, margin, needles in (
                ("pre-below", switch_on, 9, 2, "PreToolUse", "2.0", refusal + ("timeout 9 ",)),
                ("pre-at", switch_on, 10, 2, "PreToolUse", "2.0",
                 refusal + ("timeout 10 ", "budget of 8 seconds plus its 2-second margin (10 seconds)")),
                ("pre-above", switch_on, 11, 0, "PreToolUse", "2.0", ()),
                ("stop-below", switch_on, 9, 2, "Stop", "2.0", refusal),
                ("stop-at", switch_on, 10, 2, "Stop", "2.0", refusal),
                ("stop-above", switch_on, 11, 0, "Stop", "2.0", ()),
                ("margin-3.5-below", switch_on, 9, 2, "PreToolUse", "3.5", refusal),
                ("margin-3.5-at", switch_on, 10, 2, "PreToolUse", "3.5",
                 refusal + ("budget of 6.5 seconds plus its 3.5-second margin (10 seconds)",)),
                ("margin-3.5-above", switch_on, 11, 0, "PreToolUse", "3.5", ()),
                ("off-below", "on-failure-render = false", 9, 0, "PreToolUse", "2.0", ()),
                ("off-at", "on-failure-render = false", 10, 0, "PreToolUse", "2.0", ()),
                ("off-above", "on-failure-render = false", 11, 0, "PreToolUse", "2.0", ()),
                ("absent-below", None, 9, 0, "PreToolUse", "2.0", ()),
                ("absent-at", None, 10, 0, "PreToolUse", "2.0", ()),
                ("absent-above", None, 11, 0, "PreToolUse", "2.0", ())):
            fit_case(label, switch_line, timeout, want, event, margin, needles)
        for label, shape, timeout, want, needles in (
                ("warn-below", "warn", 9, 2, refusal + ("timeout 9 ",)),
                ("warn-above", "warn", 11, 0, ()),
                ("bake-below", "bake", 9, 2, refusal + ("timeout 9 ",)),
                ("bake-above", "bake", 11, 0, ()),
                ("second-below", "second", 9, 2,
                 ("[[hook]] selftest-second", "timeout 9 ", "minimum authored timeout is 11")),
                ("second-above", "second", 11, 0, ())):
            fit_case(label, switch_on, timeout, want, needles=needles, shape=shape)

        # 36. The licence copies. The six paths are spelled literally (never built from LICENCE_HOMES), so a
        #     dropped home or a renamed file fails here.
        copy_rels = ("plugin/aiqt-hooks/LICENSE", "plugin/aiqt-hooks/NOTICE",
                     "plugin/aiqt/LICENSE", "plugin/aiqt/NOTICE", ".aiqt/LICENSE", ".aiqt/NOTICE")
        # The authoring-scoped roster (gen_gensrc scopes these registry entries "authoring") names exactly the
        # copies plus the skill plugin manifest, the marketplace file and the three core carrier files, which
        # run() generates only in the authoring tree, each a declared GENSRC_OUTPUTS file, and none is on the
        # never-ship AUTHORING_ONLY_REL roster (they ship).
        packaging_rels = ("plugin/aiqt/.claude-plugin/plugin.json", ".claude-plugin/marketplace.json",
                          "plugin/aiqt/hooks/hooks.json", "plugin/aiqt/hooks/scripts/aiqt_core.py",
                          "plugin/aiqt/hooks/core/aiqt-core.md")
        declared_files = {d["target"] for d in GENSRC_OUTPUTS if d["kind"] == "file"}
        if (sorted(AUTHORING_SCOPED_REL) != sorted(copy_rels + packaging_rels)
                or sorted(copy_rels) != sorted("{}/{}".format(home, name) for home in LICENCE_HOMES
                                               for name in LICENCE_FILES)
                or not set(AUTHORING_SCOPED_REL) <= declared_files
                or set(AUTHORING_SCOPED_REL) & set(AUTHORING_ONLY_REL)):
            failures.append("licence copies: AUTHORING_SCOPED_REL must name exactly the six declared copies, "
                            "the two packaging files and the three core carrier files, off AUTHORING_ONLY_REL, got "
                            "{!r}".format(AUTHORING_SCOPED_REL))
        lic = tmp / "licence-copies"
        lic.mkdir()
        _build_project_tree(lic)
        if run_project(lic, check=False) != 0 or run_project(lic, check=True) != 0:
            failures.append("licence copies: an authoring tree expected a clean generate and a clean --check")
        for rel in copy_rels:
            source = _LICENCE_FIXTURES[rel.rsplit("/", 1)[1]]
            copy = lic / rel
            try:
                if copy.read_bytes() != source:
                    failures.append("licence copies: {} must be byte-identical to the root source".format(rel))
            except OSError as exc:
                failures.append("licence copies: {} was not generated ({})".format(rel, exc))
                continue
            # The line-end flip (CRLF to LF, or LF to CRLF) is invisible to a text-mode comparison, which reads
            # both as LF, so it proves the comparison is on bytes.
            flipped = (source.replace(b"\r\n", b"\n") if b"\r\n" in source
                       else source.replace(b"\n", b"\r\n"))
            for label, mutate in (("missing", None), ("one byte different", source + b"x"),
                                  ("with its line ends flipped", flipped)):
                if mutate is None:
                    copy.unlink()
                else:
                    copy.write_bytes(mutate)
                if run_project(lic, check=True) != 1:
                    failures.append("licence copies: {} {} expected --check exit 1".format(rel, label))
                if (run_project(lic, check=False) != 0 or run_project(lic, check=True) != 0
                        or copy.read_bytes() != source):
                    failures.append("licence copies: a write run after {} {} expected the copy restored "
                                    "byte for byte".format(rel, label))
        try:
            if any(rel in build_desired(lic, lic / ".aiqt" / "core" / "hooks") for rel in copy_rels):
                failures.append("build_desired() must not carry the licence copies (adopter C5)")
        except (ValueError, OSError) as exc:
            failures.append("licence copies: build_desired expected to succeed: {}".format(exc))
        for name in ("LICENSE", "NOTICE"):
            for shape in ("absent", "a symlink"):
                bad = tmp / "licence-{}-{}".format(name, shape.replace(" ", "-"))
                bad.mkdir()
                _build_project_tree(bad)
                (bad / name).unlink()
                if shape == "a symlink":
                    (bad / "elsewhere").write_bytes(_LICENCE_FIXTURES[name])
                    try:
                        (bad / name).symlink_to("elsewhere")
                    except OSError as exc:
                        failures.append("NOT RUN: a root {} that is a symlink: the fixture could not be planted "
                                        "({}); coverage that did not run fails the self-test".format(name, exc))
                        continue
                for check in (True, False):
                    if run_project(bad, check=check) != 2:
                        failures.append("a root {} that is {} expected exit 2 (check={})".format(name, shape, check))
        lic_adopter = tmp / "licence-adopter"
        lic_adopter.mkdir()
        _build_project_tree(lic_adopter, authoring=False)
        for name, data in _LICENCE_FIXTURES.items():
            (lic_adopter / name).write_bytes(data)
        planted = {rel: b"adopter-held copy\n" for rel in copy_rels[:2]}
        for rel, data in planted.items():
            (lic_adopter / rel).parent.mkdir(parents=True, exist_ok=True)
            (lic_adopter / rel).write_bytes(data)
        for check in (False, True):
            if run_project(lic_adopter, check=check) != 0:
                failures.append("licence copies: an adopter tree expected exit 0 (check={})".format(check))
        for rel in copy_rels:
            try:
                held = (lic_adopter / rel).read_bytes()
            except FileNotFoundError:
                held = None
            if held != planted.get(rel):
                failures.append("licence copies: an adopter run must never create, overwrite or delete {}".format(rel))

        # 37. The plugin version follows the pack version from the first aligned pack release on. The first
        #     version is pinned literally, so moving it is a deliberate edit of this suite too. The legs below
        #     37b run in AUTHORING trees (the marker written), where the pack version is the root VERSION
        #     (gen_skill.resolve_pack_version). The differing
        #     trees are generated clean at VERSION 1.0.5 first, so their plugin.json faithfully mirrors the
        #     manifest's 0.1.0; adding VERSION 1.1.1 (or 1.2.0) must then fail closed in --check and in a normal
        #     run (exit 2, naming both versions, nothing written), and build_desired itself must refuse it
        #     (conformance.py C5 reuses it). Removing check_plugin_version turns those legs red, since the
        #     mirrored surface is otherwise drift-clean. The equal twins generate and check clean and carry
        #     the pack version in plugin.json; VERSION 1.0.5 leaves the plugin at 0.1.0 (pre-cut main); an
        #     ABSENT VERSION cannot be evaluated (exit 2; treating it as outside the rule turns that leg red);
        #     a malformed, oversized, symlinked, hard-linked or directory VERSION fails closed (exit 2; dropping
        #     the link-count check turns the hard-link leg red).
        if PACK_ALIGN_FIRST_VERSION != "1.1.1":
            failures.append("PACK_ALIGN_FIRST_VERSION must be 1.1.1 (the documented first aligned pack "
                            "release), got {!r}".format(PACK_ALIGN_FIRST_VERSION))

        def pack_run(tree, check):
            out = io.StringIO()
            with redirect_stdout(out):
                rc = run(tree, check, project_ids=())
            return rc, out.getvalue()

        def pack_tree(name, authoring=True):
            tree = tmp / name
            tree.mkdir()
            _build_tree(tree)
            if authoring:
                _write_marker(tree)
            return tree

        for pack in ("1.1.1", "1.2.0"):
            tree = pack_tree("pack-differ-" + pack)
            if pack_run(tree, False)[0] != 0 or pack_run(tree, True)[0] != 0:
                failures.append("pack alignment ({}): the tree must generate and check clean at VERSION "
                                "1.0.5".format(pack))
                continue
            plugin_bytes = (tree / PLUGIN_JSON_REL).read_bytes()
            if json.loads(plugin_bytes).get("version") != "0.1.0":
                failures.append("pack alignment ({}): plugin.json must mirror the manifest version 0.1.0"
                                .format(pack))
            (tree / "VERSION").write_bytes(pack.encode("ascii") + b"\n")
            for check in (True, False):
                rc, out = pack_run(tree, check)
                if rc != 2 or "'0.1.0' differs from the pack version '{}'".format(pack) not in out:
                    failures.append("pack alignment ({}): a plugin at 0.1.0 under pack {} expected exit 2 naming "
                                    "both versions ({}), got {}: {!r}".format(
                                        pack, pack, "--check" if check else "generate", rc, out.strip()))
            if (tree / PLUGIN_JSON_REL).read_bytes() != plugin_bytes:
                failures.append("pack alignment ({}): a refused run must write nothing".format(pack))
            try:
                build_desired(tree, tree / ".aiqt" / "core" / "hooks")
                failures.append("pack alignment ({}): build_desired must refuse a differing plugin version"
                                .format(pack))
            except ValueError as exc:
                if "differs from the pack version" not in str(exc):
                    failures.append("pack alignment ({}): build_desired refused for another reason: {}"
                                    .format(pack, exc))
            twin = pack_tree("pack-equal-" + pack)
            _mutate(twin, 'version = "0.1.0"', 'version = "{}"'.format(pack))
            (twin / "VERSION").write_bytes(pack.encode("ascii") + b"\n")
            if pack_run(twin, False)[0] != 0 or pack_run(twin, True)[0] != 0:
                failures.append("pack alignment ({}): a plugin at the pack version expected a clean generate "
                                "and check".format(pack))
            elif json.loads((twin / PLUGIN_JSON_REL).read_text(encoding="utf-8")).get("version") != pack:
                failures.append("pack alignment ({}): plugin.json must carry the pack version".format(pack))
        below = pack_tree("pack-below-first")
        (below / "VERSION").write_bytes(b"1.0.5\n")
        if pack_run(below, False)[0] != 0 or pack_run(below, True)[0] != 0:
            failures.append("pack alignment: a plugin at 0.1.0 under pack 1.0.5 (below the first aligned "
                            "release) expected a clean generate and check")
        # An absent VERSION cannot be evaluated: VERSION is a declared input, so deleting it must never turn
        # the rule off. The tree is generated clean at 1.0.5 first, so its plugin.json is drift-clean; with
        # VERSION removed both modes exit 2 naming the missing input and write nothing, and build_desired
        # (conformance.py C5) refuses it too.
        absent = pack_tree("pack-absent")
        if pack_run(absent, False)[0] != 0:
            failures.append("pack alignment: the absent-VERSION tree must generate clean at VERSION 1.0.5 first")
        else:
            absent_plugin = (absent / PLUGIN_JSON_REL).read_bytes()
            (absent / "VERSION").unlink()
            for check in (True, False):
                rc, out = pack_run(absent, check)
                if rc != 2 or "the pack VERSION file is absent" not in out:
                    failures.append("pack alignment: an absent VERSION expected exit 2 (cannot evaluate; {}), "
                                    "got {}: {!r}".format("--check" if check else "generate", rc, out.strip()))
            if (absent / PLUGIN_JSON_REL).read_bytes() != absent_plugin:
                failures.append("pack alignment: a run refused for an absent VERSION must write nothing")
            try:
                build_desired(absent, absent / ".aiqt" / "core" / "hooks")
                failures.append("pack alignment: build_desired must refuse a tree with no VERSION")
            except ValueError as exc:
                if "the pack VERSION file is absent" not in str(exc):
                    failures.append("pack alignment: build_desired refused an absent VERSION for another "
                                    "reason: {}".format(exc))

        def hard_link(p):
            # VERSION itself is well-formed and below the first version; only its second link is wrong.
            p.write_bytes(b"1.0.5\n")
            os.link(str(p), str(p.parent.parent / (p.parent.name + "-VERSION-twin")))

        for label, make, needle in (
                ("hardlink", hard_link, "hard links"),
                ("no-newline", lambda p: p.write_bytes(b"1.0.5"), "not a bare MAJOR.MINOR.PATCH"),
                ("crlf", lambda p: p.write_bytes(b"1.0.5\r\n"), "not a bare MAJOR.MINOR.PATCH"),
                ("prefixed", lambda p: p.write_bytes(b"v1.1.1\n"), "not a bare MAJOR.MINOR.PATCH"),
                ("non-ascii-digits", lambda p: p.write_bytes("1.١.1\n".encode("utf-8")),
                 "not a bare MAJOR.MINOR.PATCH"),
                ("non-utf8", lambda p: p.write_bytes(b"\xff1.1.1\n"), "utf-8"),
                ("oversized", lambda p: p.write_bytes(b"1.0.5\n" + b"0" * 64), "over 64 bytes"),
                # A non-regular input is refused naming it an input, never told to git rm it (RELEASING.md).
                ("directory", lambda p: p.mkdir(), "never git rm an input"),
                ("symlink", lambda p: os.symlink(str(below / "VERSION"), str(p)), "never git rm an input"),
                ("dangling-symlink", lambda p: os.symlink(str(tmp / "no-such-VERSION"), str(p)),
                 "never git rm an input"),
                ("fifo", lambda p: os.mkfifo(str(p)), "never git rm an input")):
            tree = pack_tree("pack-bad-" + label)
            (tree / "VERSION").unlink()
            make(tree / "VERSION")
            rc, out = pack_run(tree, True)
            if rc != 2 or needle not in out or "git rm VERSION" in out:
                failures.append("pack alignment: a {} VERSION expected exit 2 naming {!r}, got {}: {!r}".format(
                    label, needle, rc, out.strip()))

        # 37d. The development VERSION (test H). Between release cuts main's VERSION is the planned next version
        #      with the fixed -dev suffix and the alignment rule is a release-time rule, so an authoring tree at
        #      VERSION 1.2.0-dev with the plugin at its own 0.1.0 generates and checks clean, with plugin.json still
        #      at the bare 0.1.0; the same tree at 1.2.0 (the cut) is exit 2 in both modes naming both versions; at
        #      1.2.0-rc1 (or another suffix: -dev.0, -DEV, +dev) it is exit 2 naming the grammar; a refused run
        #      writes nothing. Rejecting the development form turns the first leg red; accepting any suffix turns
        #      the 1.2.0-rc1 and other-suffix legs red.
        dev = pack_tree("pack-dev")
        (dev / "VERSION").write_bytes(b"1.2.0-dev\n")
        for check in (False, True):
            rc, out = pack_run(dev, check)
            if rc != 0:
                failures.append("pack alignment: a plugin at 0.1.0 under the development VERSION 1.2.0-dev expected "
                                "exit 0 ({}; the rule is release-time), got {}: {!r}".format(
                                    "--check" if check else "generate", rc, out.strip()))
        try:
            build_desired(dev, dev / ".aiqt" / "core" / "hooks")
        except (ValueError, OSError) as exc:
            failures.append("pack alignment: build_desired must accept the development VERSION 1.2.0-dev, got: "
                            "{}".format(exc))
        def dev_plugin_bytes():
            # None when the 1.2.0-dev generate was refused (no plugin.json): a named failure, never a traceback.
            return (dev / PLUGIN_JSON_REL).read_bytes() if (dev / PLUGIN_JSON_REL).is_file() else None

        dev_plugin = dev_plugin_bytes()
        if dev_plugin is None or json.loads(dev_plugin).get("version") != "0.1.0":
            failures.append("pack alignment: plugin.json under VERSION 1.2.0-dev must carry the bare manifest "
                            "version 0.1.0")
        for raw, needle in ((b"1.2.0\n", "'0.1.0' differs from the pack version '1.2.0'"),
                            (b"1.2.0-rc1\n", "not a bare MAJOR.MINOR.PATCH"),
                            (b"1.2.0-dev.0\n", "not a bare MAJOR.MINOR.PATCH"),
                            (b"1.2.0-DEV\n", "not a bare MAJOR.MINOR.PATCH"),
                            (b"1.2.0+dev\n", "not a bare MAJOR.MINOR.PATCH")):
            (dev / "VERSION").write_bytes(raw)
            for check in (True, False):
                rc, out = pack_run(dev, check)
                if rc != 2 or needle not in out:
                    failures.append("pack alignment: a plugin at 0.1.0 under VERSION {!r} expected exit 2 naming {!r} "
                                    "({}), got {}: {!r}".format(raw, needle, "--check" if check else "generate", rc,
                                                                out.strip()))
            if dev_plugin_bytes() != dev_plugin:
                failures.append("pack alignment: a run refused under VERSION {!r} must write nothing".format(raw))

        # 37b. The rule is a release-time rule of the authoring repository (gen_skill.resolve_pack_version), so a
        #      tree WITHOUT the authoring marker (an adopter's) is not re-checked and is judged as before the rule
        #      existed: a plugin at 0.1.0 with no installed .aiqt/manifest.toml, with one at 1.0.5 or at 1.1.1, or
        #      with an unparseable, symlinked or hard-linked one, and whatever the adopter's own VERSION is (1.1.1,
        #      1.2.0, another format, CRLF, absent, a dangling symlink, a directory), generates and checks clean,
        #      and build_desired (conformance.py C5) accepts it (red if the adopter's VERSION or manifest is read
        #      for the rule). In the authoring tree the manifest is never consulted: VERSION 1.1.1 under a stale
        #      manifest at 1.0.5 is refused. A deleted marker never switches the authoring repository to adopter
        #      mode where its git index tracks the marker (gen_skill.authoring_marker_tracked): that tree, with
        #      VERSION 1.1.1 and a stale manifest at 1.0.5 (the review's MINOR A tree), is exit 2 in both modes
        #      naming the tracked marker, nothing written (red if the git index is not consulted); its twin whose
        #      index never tracked the marker passes.
        def manifest_link(p):
            p.parent.joinpath("manifest-elsewhere.toml").write_text("format-version = 1\n", encoding="utf-8")
            os.symlink(str(p.parent / "manifest-elsewhere.toml"), str(p))

        def manifest_hardlink(p):
            _write_installed_manifest(p.parent.parent, "1.1.1")
            os.link(str(p), str(p.parent / "manifest-twin.toml"))

        for label, version, manifest in (
                ("no-manifest", b"1.0.5\n", None),
                ("no-manifest-version-1.1.1", b"1.1.1\n", None),
                ("manifest-1.0.5", b"1.0.5\n", "1.0.5"),
                ("manifest-1.1.1", b"0.4.0\n", "1.1.1"),
                ("manifest-unparseable", b"1.0.5\n", lambda p: p.write_text("format-version = [\n",
                                                                            encoding="utf-8")),
                ("manifest-symlink", b"1.0.5\n", manifest_link),
                ("manifest-hardlink", b"1.0.5\n", manifest_hardlink),
                ("version-1.2.0", b"1.2.0\n", "1.0.5"),
                ("version-other-format", b"v2.3\n", None),
                ("version-crlf", b"0.4.0\r\n", None),
                ("version-absent", None, None),
                ("version-dangling-symlink", "link", None),
                ("version-directory", "dir", None)):
            tree = pack_tree("adopter-" + label, authoring=False)
            (tree / "VERSION").unlink()
            if version == "link":
                os.symlink(str(tmp / "no-such-VERSION"), str(tree / "VERSION"))
            elif version == "dir":
                (tree / "VERSION").mkdir()
            elif version is not None:
                (tree / "VERSION").write_bytes(version)
            if isinstance(manifest, str):
                _write_installed_manifest(tree, manifest)
            elif manifest is not None:
                manifest(tree / ".aiqt" / "manifest.toml")
            for check in (False, True):
                rc, out = pack_run(tree, check)
                if rc != 0:
                    failures.append("pack alignment: an adopter tree ({}; plugin 0.1.0) expected exit 0 ({}): the "
                                    "rule is not re-checked outside the authoring tree, got {}: {!r}".format(
                                        label, "--check" if check else "generate", rc, out.strip()))
            try:
                build_desired(tree, tree / ".aiqt" / "core" / "hooks")
            except (ValueError, OSError) as exc:
                failures.append("pack alignment: build_desired must accept the adopter tree ({}), got: {}".format(
                    label, exc))
        tree = pack_tree("authoring-stale-manifest")
        _write_installed_manifest(tree, "1.0.5")
        (tree / "VERSION").write_bytes(b"1.1.1\n")
        for check in (True, False):
            rc, out = pack_run(tree, check)
            if rc != 2 or "differs from the pack version '1.1.1' (VERSION)" not in out:
                failures.append("pack alignment: an authoring tree at VERSION 1.1.1 with a stale installed manifest at "
                                "1.0.5 expected exit 2 reading VERSION ({}), got {}: {!r}".format(
                                    "--check" if check else "generate", rc, out.strip()))
        # The fixture git calls run under the shared fixture scrub (git_fixture_env: every GIT_* variable dropped, a
        # scratch HOME and XDG_CONFIG_HOME, global and system config pinned to os.devnull), so an ambient or system
        # git configuration cannot fail or redirect the fixture's git add.
        if shutil.which("git") is None:
            failures.append("pack alignment: NOT RUN: the deleted-marker legs (no git on PATH)")
        else:
            from _git_fixture_env import git_fixture_env
            git_env = git_fixture_env()
            for label, track_marker, want in (("marker-tracked-deleted", True, 2), ("marker-never-tracked", False, 0)):
                tree = pack_tree("git-" + label)
                if pack_run(tree, False)[0] != 0:
                    failures.append("pack alignment: the {} git tree must generate clean at VERSION 1.0.5".format(
                        label))
                    continue
                tracked = [AUTHORING_MARKER_REL, PACK_VERSION_REL] if track_marker else [PACK_VERSION_REL]
                init = subprocess.run(["git", "-c", "init.defaultBranch=main", "-c", "core.fsmonitor=false", "init",
                                       "-q", str(tree)], capture_output=True, timeout=60, env=git_env, check=False)
                if init.returncode != 0:
                    failures.append("pack alignment: the {} git tree: git init failed ({}): {!r}".format(
                        label, init.returncode, init.stderr))
                add = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(tree), "add", "--", *tracked],
                                     capture_output=True, timeout=60, env=git_env, check=False)
                if add.returncode != 0:
                    failures.append("pack alignment: the {} git tree: git add failed ({}): {!r}".format(
                        label, add.returncode, add.stderr))
                plugin_bytes = (tree / PLUGIN_JSON_REL).read_bytes()
                (tree / AUTHORING_MARKER_REL).unlink()
                _write_installed_manifest(tree, "1.0.5")
                (tree / PACK_VERSION_REL).write_bytes(b"1.1.1\n")
                for check in (True, False):
                    rc, out = pack_run(tree, check)
                    if rc != want or (want == 2 and (
                            "tracked in this tree's git index but absent on disk" not in out
                            or "git checkout -- .aiqt/authoring.toml" not in out)):
                        failures.append("pack alignment: the {} git tree (VERSION 1.1.1, plugin 0.1.0, stale manifest "
                                        "at 1.0.5) expected exit {} ({}), got {}: {!r}".format(
                                            label, want, "--check" if check else "generate", rc, out.strip()))
                if (tree / PLUGIN_JSON_REL).read_bytes() != plugin_bytes:
                    failures.append("pack alignment: the {} git tree run must leave plugin.json unchanged".format(
                        label))

        # 37c. The pack version source changes no output byte, so no GENSRC_OUTPUTS entry declares it (the same in
        #      gen_skill); the content-bearing hooks manifest stays declared for every output rendered from it,
        #      which is every output except the licence copies (case 36), whose sources are LICENSE and NOTICE, and
        #      the core carrier's script, whose source is .aiqt/core/hooks/scripts/aiqt_core.py.
        for out_decl in GENSRC_OUTPUTS:
            if {"VERSION", ".aiqt/manifest.toml"} & set(out_decl["sources"]):
                failures.append("GENSRC_OUTPUTS {}: the pack version source is a check input, not a content "
                                "source; do not declare it".format(out_decl["target"]))
            if (out_decl["target"] not in AUTHORING_SCOPED_REL
                    and ".aiqt/core/hooks/manifest.toml" not in out_decl["sources"]):
                failures.append("GENSRC_OUTPUTS {}: the hooks manifest must stay a declared source".format(
                    out_decl["target"]))

        failures.extend(_packaging_failures(tmp, run_project))
        failures.extend(_core_carrier_failures(tmp, run_project, skipped))
        failures.extend(_version_alignment_failures(tmp, run_project))
        failures.extend(_bridge_failures(tmp, run_project))
    finally:
        try:
            _rmtree_verified(tmp, "suite temp cleanup")
        except BaseException as exc:
            # An OSError inside is named by the helper itself; ANYTHING else out of it
            # (an interruption included) is named here, so a fault in the final removal
            # never replaces an escaping original exception and never skips the printing
            # below (case 29 holds this).
            failures.append("suite temp cleanup: the final removal raised {!r}; a "
                            "removal fault is a named failure that never replaces the "
                            "escaping original or skips the printing of the named "
                            "failures".format(_exc_text(exc)))
        try:
            if failures and sys.exc_info()[0] is not None:
                # An exception is escaping the suite (a re-raised original out of
                # _run_bounded that no case expected, for example): the normal printing
                # below would never run, so the NAMED failure entries (the staged-cleanup
                # and suite-cleanup ones included) are printed here, to stderr beside the
                # traceback, before it propagates. Named cleanup failures survive the
                # exit paths THIS SUITE controls; they do NOT survive an outer SIGTERM or
                # SIGKILL of the suite itself, nor a failure of this printing itself
                # (both guards in this finally keep the ORIGINAL exception propagating
                # instead of replacing it).
                print("SELF-TEST FAIL (an exception is escaping; the named failures so far):",
                      file=sys.stderr)
                for failure in failures:
                    print("  - " + failure, file=sys.stderr)
        except BaseException:
            pass

    # A need, not a skip: 41h and 41i run the python3 on PATH, so they stay red where it is older than 3.14.
    core_py_note = (" NOTE: cases 41h and 41i need a python3 of 3.14 or newer on PATH and fail on an older "
                    "one; they are never skipped for it.")
    if failures:
        print("SELF-TEST FAIL:")
        for failure in failures:
            print("  - " + failure)
        if any(f.startswith(("41h", "41i", "41g-41i")) for f in failures):
            print(core_py_note.strip())
        return 1
    if any(s.startswith("41g-41i ") for s in skipped):
        core_py_note = ""
    note = ("" if not skipped else
            " NOTE: skipped {} case(s) the runner cannot exercise (a chmod-0 path the runner can still "
            "read, a DAC bypass such as root, or a platform with no os.killpg or no /dev/full, which no "
            "fixture can construct around): {}"
            .format(len(skipped), ", ".join(skipped)))
    # Each proof clause is claimed ONLY when the checks behind it (cases 22 to 29) actually
    # ran: a nested suite skips them all, so its PASS line claims none of their proof, and a
    # runner with no os.killpg skips case 24, so the group-kill sentence is dropped there too
    # (the NOTE above names the skip). The wording states what the suite itself RAN; that
    # each guarded regression goes red was shown by mutation runs outside this suite, so the
    # PASS line claims no revert was executed here.
    group_proof = ("a timed-out child is killed with its whole process group (a started "
                   "grandchild included) and its TMPDIR verified removed, "
                   if _case24_ran else "")
    sigkill_proof = (", the cleanup's SIGKILL and never a natural exit"
                     if hasattr(signal, "SIGKILL") else "")
    rootlink_proof = ("" if "28 root-symlink-unremovable" in skipped else
                      " (a root symlink is never walked, also when its unlink fails)")
    proof = ("" if _nested else
             "; a child with symlink construction refused fails with the named NOT RUN entry, an "
             "ordinary write failure in a planter propagates as itself, " + group_proof +
             "an injected communicate OSError and KeyboardInterrupt each kill, REAP (exit "
             "status collected" + sigkill_proof + ") and clean up the live child before "
             "re-raising, a secondary cleanup failure is a named entry that never replaces "
             "the original exception, even one whose own __str__ or __repr__ raises or "
             "whose render returns a raising str subclass from the str fallback or the "
             "repr fallback (the guarded helper renders an "
             "exact built-in str with a constant fallback; its render vectors inject at "
             "the stage-3 close, at the leftover removal and at the spawn launch "
             "diagnostic), a non-timeout wait failure "
             "is a named entry on both stage-2 branches (alone and after a non-timeout "
             "drain failure), a child whose exit status was already collected is not "
             "signalled again by the staged cleanup, an injected fault's entry is removed "
             "only by the identity of the recorded fault that originated it at a declared "
             "stage, never by its text (a genuine failure carrying an injected token stays "
             "a failure in cases 27 and 28), a case-27 rescue or final-collection "
             "failure is a genuine named failure kept structurally apart from the injected "
             "entries and never discarded by the expected-error filter, each rescue and "
             "final-collection step is guarded against any exception (a RuntimeError or "
             "KeyboardInterrupt from the final kill still leaves the bounded final wait to "
             "collect the child) and every rescue and final-collection wait carries "
             "timeout=10, a recorded child "
             "without a collected returncode after that filter is a named failure (so no "
             "case passes "
             "with a live child), an absence check whose lstat is refused is a named "
             "cannot-verify failure driven through the real call sites while the ordinary "
             "case runs, a fault in the final "
             "suite removal is "
             "printed beside the escaping original instead of replacing it, "
             "and the removal helper neither follows a symlink out of its tree" +
             rootlink_proof + ", nor chmods "
             "an entry it cannot classify (a named failure instead), nor counts "
             "an unverifiable absence as removed, up to the disclosed replacement race "
             "between an entry's lstat classification and the chmod or walk that follows")
    print("SELF-TEST PASS: a conformant manifest generates and regenerates drift-clean; every rendered "
          "launcher runs isolated (args[0] == '-I'); hooks.json "
          "drift and a plugin hooks/ orphan fail the check; an unknown corpus-id, an empty residue, "
          "an unreadable source tree, a source path that is not a directory (a symlink to a directory inside "
          "the root is read), a rule corpus symlinked outside the root, a plugin root, plugin hooks/, "
          "plugin/ above it, hooks/scripts/, .claude-plugin/ or authoring .claude/ symlinked outside the root "
          "(nothing written or deleted there; one inside the root is read, except hooks/scripts/, which is "
          "refused inside the root too), a "
          "bad/unknown event, an uncompilable matcher, a handler not in "
          "the script, a missing handler script, an unreadable manifest, and a malformed default keyword "
          "all fail closed; the full 'warn' default policy holds across every known event (rejected on "
          "every non-warn event, accepted on every WARN_EVENTS event, plus warn+stage=bake on "
          "PreToolUse and the SessionStart-cannot-block overclaim); a warn PostToolUseFailure hook with an "
          "all-tools matcher renders between PostToolUse and UserPromptSubmit and one with no matcher "
          "fails closed; a note-only PreToolUse handler must "
          "declare warn and no other PreToolUse handler may without a bake stage; a Stop hook renders "
          "byte-identical hooks.json whether its default is 'block' or 'warn'; the dispatcher's "
          "PreToolUse deadline must mirror TIMEOUT and leave a margin from DEADLINE_MIN_MARGIN up to just "
          "below TIMEOUT (each end refused just outside it), with no second binding of either name; "
          "the repository-local "
          ".claude/settings.json renders one isolated PreToolUse group with the manifest matcher, is "
          "drift-checked by run(), stays out of build_desired(), and fails closed without its control, "
          "in the authoring tree only: an adopter-shaped tree never gets, loses or changes a "
          ".claude/settings.json whatever the cwd, and a malformed authoring marker (a FIFO, an empty, a non-UTF-8 "
          "and a one-byte-oversize one included) fails closed while one of exactly the size bound is accepted; "
          "a marker fixture that cannot be planted is a named NOT RUN failure" + proof + ", and the "
          "FIFO case is time-bounded so a blocking regression is a reported failure, never a hang; an "
          "authored per-hook timeout is accepted only as an integer from TIMEOUT_MIN to TIMEOUT_MAX "
          "(each end refused just outside it, bool/string/float refused), with the optional [plugin] "
          "keys validated fail-closed and the version strings strict MAJOR.MINOR.PATCH (a non-string, "
          "a missing component, a trailing newline, a leading zero and non-ASCII digits each refused); "
          "with on-failure-render false, and separately with the key absent, nothing new renders "
          "(hooks.json stays byte-identical to a baseline pinned as spelled-out bytes, no onFailure "
          "anywhere); with it true every launcher carries its configured timeout and exactly the "
          "enforce-stage PreToolUse block hooks carry onFailure 'block' (a bake-stage block hook "
          "renders its authored timeout without it, so the stage clause is discriminated on its own), "
          "a presence-aware contract shown discriminating against a mutant that drops the key, one "
          "that resets the timeout and one that writes an explicit null, with each render-predicate "
          "clause (event, default, stage) also discriminated by direct render vectors; and the "
          "project .claude/settings.json stays byte-identical whatever the switch, while the same "
          "tree's hooks.json shows the switch applied; with the switch on, an authored timeout at or "
          "below the dispatcher's budget plus its own margin is refused naming the hook and the "
          "minimum (just below, at and just above the boundary, on a PreToolUse and a Stop hook and "
          "under a moved margin), a warn hook, a bake-stage hook and a second hook each refused at 9 "
          "and generating at 11, while with it off or absent 9, 10 and 11 still render the default; "
          "in the authoring tree the root LICENSE and NOTICE are copied byte for byte under both plugin "
          "roots and .aiqt/, each copy missing, one byte different or with its line ends flipped fails "
          "the check and is restored by a write run, an absent or symlinked root source fails closed, "
          "build_desired() never carries them, and an adopter-shaped tree never gets, loses or changes them; "
          "from pack 1.1.1 on a plugin version that differs from VERSION fails closed (exit 2, nothing "
          "written) even when plugin.json mirrors the manifest, while the equal twins generate clean, pack "
          "1.0.5 leaves the plugin independent, a development VERSION (1.2.0-dev) leaves it independent while "
          "its cut (1.2.0) fails closed and any other suffix (1.2.0-rc1, -dev.0, -DEV, +dev) is malformed "
          "(exit 2), an absent VERSION cannot be evaluated (exit 2), and a "
          "malformed, oversized, symlinked, hard-linked, directory or FIFO VERSION fails closed (a non-regular "
          "one refused as an input, never git rm); the rule applies only in the authoring tree: an adopter "
          "tree is not re-checked (no manifest, a manifest at 1.0.5, 1.1.1, unparseable, symlinked or "
          "hard-linked, and an own VERSION of 1.1.1, 1.2.0, another format, CRLF, absent, dangling or a "
          "directory all pass), an authoring tree reads VERSION, never a stale manifest, an authoring "
          "repository whose git-tracked marker was deleted is exit 2 while its never-tracked twin passes, "
          "and no GENSRC_OUTPUTS entry declares the pack version source; the two-plugin layout renders the "
          "marketplace and the skill plugin manifest to spelled-out bytes in the authoring tree only, the hooks "
          "plugin declaring its dependency on the skill plugin, a third, missing or duplicate plugin, an "
          "unresolved, escaping or crossed source, a wrong or missing dependency, and in the skill plugin a hooks key "
          "or a rendered hooks/ path outside the core carrier are each named, run() fails closed (exit 2, nothing "
          "written) on a layout packaging_problems refuses, hand edits and CRLF line ends are drift, a hooks/ "
          "directory under the root of a skill plugin with no core carrier is "
          "drift or a refusal, malformed tables (a skill plugin without a marketplace included) exit 2, "
          "undeclared files are pruned as orphans where the skill plugin has no hooks/ folder on disk, an "
          "adopter tree never gets them and its hooks plugin manifest "
          "declares the dependency, and this repository's manifest renders exactly aiqt and aiqt-hooks in the "
          "marketplace aiqt; a marketplace not named as the skill plugin, a plugin manifest lacking a standard "
          "field, a reserved name prefix and a missing or malformed repository or SPDX license are refused; "
          "under pack 1.1.1 the skill plugin at 1.1.0, a marketplace entry at 1.1.0 and the hooks plugin at 0.7.0 "
          "are refused (exit 2, nothing written), neither of the first two judged under 1.1.1-dev, and a "
          "marketplace entry differing from its plugin.json is refused in every tree state; a declared [bridge] "
          "table is refused in the authoring tree, with or without the packaging tables (exit 2, nothing written), "
          "and a malformed one, or one "
          "naming the [plugin] or [skill-plugin] name as a bridge plugin, is refused (exit 2) naming why, while an "
          "adopter tree accepts a well-formed one unread, and a bridge plugin name with a reserved prefix or a "
          "leading digit is refused there too; a generated target that is a dangling leaf symlink, and an orphan "
          "hooks plugin manifest, marketplace.json or file entry under the hooks plugin's hooks/ subtree that is a "
          "dangling symlink, or a FIFO, socket or directory where a target or orphan is judged, is refused (exit "
          "2) before anything is read through it, written or deleted, a stale target this run would rewrite "
          "keeping its bytes; a directory symlink anywhere under that hooks/ subtree (hooks/scripts/ included, "
          "with or without the hooks source) is refused (exit 2) with nothing written or deleted, and an empty "
          "or orphan-only directory there is drift that a write run removes; a path, problem or exception text that is not UTF-8 is printed escaped on a strict UTF-8 "
          "stdout by each line that can carry one; case 41: the skill plugin's core carrier "
          "renders exactly its three files in the authoring tree only, any other entry under its hooks/ "
          "is refused, so is that hooks/ folder itself, even empty, where no carrier is rendered, an unreadable "
          "folder above the skill source is exit 2, and the core script, run as hooks.json registers it, injects the shipped text at each "
          "start, reports a damaged core file or a bad argument as NOT loaded with exit 0, does not wait on a "
          "standard input left open, and ends 1 on a closed or abandoned stdout"
          + ("" if any(s.startswith("41i ") for s in skipped) else " and on a full one (/dev/full)")
          + note + core_py_note)
    return 0


if __name__ == "__main__":
    sys.exit(main())
