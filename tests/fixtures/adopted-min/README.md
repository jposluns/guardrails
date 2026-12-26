# A minimal adopted project in two forms, and the checks a person runs with it

This folder describes a small invented project that has adopted the pack. A person uses it before a release to see
how much instruction text a coding agent has loaded at its first tool call after the `aiqt` skill has loaded. Nothing
in this folder says how much that is, and nothing here says that a check has been run.

## The two forms

A project can use the pack in two ways, and the tool builds one project for each:

| Form | What the project holds | Where its rules come from |
| --- | --- | --- |
| `own-copy` | `CLAUDE.md`, `packing-list.txt`, `.claude/rules/` and `.claude/RULES-INDEX.md` | its own copy, and the plugins |
| `plugins-only` | `CLAUDE.md` and `packing-list.txt`, and no `.claude/` folder | the plugins alone |

These are two configurations of a project. No figure of one form stands for the other: a number read in one says
nothing about the other. This text does not say which of the two counts.

## What is in this folder

- `source/` holds the hand-written files of the project. `source/own-copy/CLAUDE.md.in` and
  `source/plugins-only/CLAUDE.md.in` each become the `CLAUDE.md` of their form. They have another name here because
  Claude Code reads a file named `CLAUDE.md` as instructions. `source/packing-list.txt` goes into both forms.
- `project.sha256` is written by `tools/build_adopted_min.py`: one line for each file of each form, with its
  SHA-256, its form and its path. The tool's `--check` fails when a fresh build is not what this record says, and
  names the form. It also fails when a rule file, the rule index or a generated block of `CLAUDE.md` in this
  repository is not what the tool renders, and then names the file or the block. It knows a block by its BEGIN and
  END marks; the head of the tool says which shape they must have.
- `README.md` is this text. It is not part of the project, and the build leaves it out, so the session under test
  cannot read it there.

The `CLAUDE.md` of `own-copy` has a generated block that points to the rules and names the rule sources and the
pack's tools. The project holds the rules, but not those sources and tools. The `CLAUDE.md` of `plugins-only` has no
such block, because the files it points to are not in that form.

Do not turn one form into the other by hand. Do not take a rule file out of this repository, and do not take one out
of a project you built or put one into it. Build the other form instead.

The total in `packing-list.txt` is wrong on purpose. The first task is to correct it.

## The two checks of each form

| Check | Plugins in the session |
| --- | --- |
| With the hooks plugin | `aiqt` and `aiqt-hooks` |
| Without the hooks plugin | `aiqt` only |

The check to do before a release is the one with both plugins. Both things that the release step asks for are read in
this one check. The other one is not needed for a release.

Everything else is the same in the two checks of one form. In each check you read one number: the size of the
session's instruction context at the first tool call after the `aiqt` skill has loaded. A check passes only when that
number is 150,000 characters or less. That figure is the limit and nothing else, and a check that passes in one form
says nothing about the other form.

"Without the hooks plugin" does not mean without any hook. The `aiqt` plugin has a start hook of its own, so in both
checks and in both forms these parts can add text to a session:

| Part | When it adds text |
| --- | --- |
| The start hook of `aiqt` | At the start of the session (`SessionStart`) and at the start of a subagent (`SubagentStart`). It adds the text of `plugin/aiqt/hooks/core/aiqt-core.md`, called the core below: a fixed excerpt of the skill, not all rules. It needs Python 3.14 or newer as `python3`; without that the core is not loaded. |
| The `aiqt` skill | When the agent loads it. |
| The hooks of `aiqt-hooks` | Only with the hooks plugin. They run at the start of the session (`SessionStart`), when you send a message (`UserPromptSubmit`), before a tool call (`PreToolUse`), after one (`PostToolUse`) and after one that failed (`PostToolUseFailure`), at the end of a turn (`Stop`), and when a teammate of an agent team goes idle (`TeammateIdle`). Some of them can add text at these points. |

## What to have ready

1. A computer with Linux or macOS. The check needs one of the two: the shell commands below are written for them.
2. A clean checkout of this repository at the exact commit you want to check. Below, `CHECKOUT` stands for its full
   path. Write down the full commit id that this command prints:

   ```
   git -C "CHECKOUT" rev-parse HEAD
   ```

3. Python 3.14 or newer, as `python3`, also in the shell you start Claude Code from.
4. Claude Code 2.1.289 or newer. Write down its version and the model you use. Step 2 needs that version: an older
   one does not list the field `readFromFolder` (https://code.claude.com/docs/en/plugins/cli-reference.md).
5. A place outside every checkout of this repository for a new folder for each check. The folder above the new one
   must exist: the tool does not make it. No folder above the new one may hold a `CLAUDE.md`, a `CLAUDE.local.md`, a
   `.claude/CLAUDE.md` or a `.claude/rules/` folder. Your home folder is one of these when your own `~/.claude/` holds
   a `CLAUDE.md` or a `rules/` folder; then take a place that is not below it.
6. Your own instruction files and skills. Files under `~/.claude/`, such as `~/.claude/CLAUDE.md` and any rules
   there, load in every session too. Delete none of them for a check. OPEN POINT 1: WHETHER A SESSION WITH A SETTINGS
   FOLDER OF ITS OWN (NEXT SECTION) STILL READS THE INSTRUCTION FILES AND SKILLS UNDER `~/.claude/`, AND HOW TO START
   ONE THAT READS NONE OF THEM. The pages named in this text do not say that such a folder keeps these files apart.

The commands of the client, and what this text says about its settings folder, come from the pages of its
documentation that are named beside them, as they stood on 2026-12-23. None of these commands was tried for this text.

## The settings folder of the check

Step 2 of each part starts the client with a settings folder made for this one check. Your own settings and plugins
stay as they are, but for one stop, which the last step names.

What the pages say about such a folder:

- **What is kept apart.** The variable `CLAUDE_CONFIG_DIR` names the settings folder. Your settings, the session
  history, the plugins and the file `.claude.json` are then kept there and not in their usual place in your home
  folder.
  (https://code.claude.com/docs/en/env-vars.md, https://code.claude.com/docs/en/claude-directory.md)
- **Signing in.** The new folder has no login. The first time you start the client with it, the client leads you
  through login and setup, so you sign in there once. The login you have now stays with your own folder.
  (https://code.claude.com/docs/en/authentication.md)
- **A sign-in that is not kept apart.** The client stores a Claude Console sign-in without an API key outside the
  settings folder, so two of these are not kept apart. If you use that kind of sign-in, do not sign in with another
  one of that kind for the check. (https://code.claude.com/docs/en/authentication.md)
- **Plugins of your claude.ai account.** They are synced when you start the client while signed in with that account,
  so they can come into the new folder too. Step 2 switches them off there, and step 3 looks for them once more.
  (https://code.claude.com/docs/en/plugins/install.md)
- **MCP servers.** The file `.claude.json` holds configurations of MCP servers. It is kept in the settings folder, so a
  new settings folder does not hold those of your own file. A plugin can bring MCP servers too. How to see which are
  active in a session is open point 11, in the part of your form.
  (https://code.claude.com/docs/en/settings.md, https://code.claude.com/docs/en/claude-directory.md,
  https://code.claude.com/docs/en/plugins/install.md)
- **What your organization manages.** Managed settings are deployed by your organization and are not yours to edit.
  (https://code.claude.com/docs/en/settings.md) OPEN POINT 9: WHETHER THE SETTINGS AND PLUGINS YOUR ORGANIZATION
  MANAGES STILL APPLY WITH A SETTINGS FOLDER OF ITS OWN. Count on it that they do.

Now choose the form. Part A has every step for `own-copy`, Part B every step for `plugins-only`. Read only the part of
your form, from its first line to its last.

# Part A: the form own-copy

If you cannot use a separate settings folder for the client (step 2), for example because you cannot sign in there, do
not do this check on this machine.

## A, step 1: build the project

Do this once for each check, with a new folder each time. In the checkout, run these three commands. Put the full
path of your new folder in the place of `NEW-FOLDER`; the folder must not exist yet, and the folder above it must.
Write the path down: step 2 needs it.

```
python3 -I -B tools/build_adopted_min.py --check
python3 -I -B tools/build_adopted_min.py --form own-copy --out "NEW-FOLDER"
python3 -I -B tools/build_adopted_min.py --check --form own-copy --out "NEW-FOLDER"
```

Keep the quotation marks round a path wherever these steps show them. Without them, a path with a space in it is read
as more than one word. A full path begins with `/`: inside quotation marks the shell does not turn `~` into your home
folder.

Each of the three must end with exit code 0. To see the code of a command, type this right after it, before any other
command. It must print `0`:

```
echo "$?"
```

The line that the command itself prints then ends with `as a fresh build` for the first and the third, and with
`written` for the second.

If a command ends with another code, read its message. A wrong path for the new folder is yours to correct: it must be
a full path in quotation marks, outside every checkout, the folder above it must exist, and the folder itself must
not. If you take another path, write it down in the place of the old one. Then run the commands again. A line that
begins with `drift:` means stop: the checkout, the new folder or the commit itself is not in order, and the line names
what is not. Any other message means stop too. Add nothing to the new folder but the `.git` folder of item 10 of
step 2.

## A, step 2: install the plugins of the commit

Run these commands in your shell and not in a Claude Code session.

If a command fails in a way that these lines do not tell, or something is not as they say it must be and no way on
stands beside it, stop and do step 6. If you only typed a path wrong, correct it and run the command again.

`SETTINGS-FOLDER` stands for the full path of a folder that does not exist yet. Take a new one for each check. It must
lie outside the new folder of step 1 and outside every checkout, and the folder above it must exist. Write the path
down: step 6 deletes this folder.

Open a new terminal window for the check. Type every `claude` command of this check in that window, and keep it open
until step 6. In any other window the same commands change your own settings.

1. Make the settings folder and name it for this window:

   ```
   cd "NEW-FOLDER"
   mkdir -m 700 "SETTINGS-FOLDER"
   export CLAUDE_CONFIG_DIR="SETTINGS-FOLDER"
   echo "$CLAUDE_CONFIG_DIR"
   ```

   Neither of the first two commands may print an error. An error of `cd` means that you are not in the new folder:
   type `cd` again with the path you wrote down in step 1, and go on only when it prints no error. An error of `mkdir`
   means that the folder exists already, or that the folder above it does not: take another path, write down the new
   path in the place of the old one, and begin this item again. The last command must print the full path of the
   settings folder. If it does not, stop. Do step 6. (https://code.claude.com/docs/en/env-vars.md)

2. See that the client uses this folder, before anything is changed:

   ```
   claude plugin marketplace list --json
   claude plugin list --json
   ```

   The folder is new, so neither list may hold a marketplace or a plugin that you added yourself. If one does, the
   client uses another folder: stop, and type no other `claude` command in this window. Do step 6. One cause can be a
   settings file that sets the variable, because its value applies in most sessions in place of the one of your shell.
   (https://code.claude.com/docs/en/env-vars.md)

3. Sign in. Start the client, go through login and setup, type no task, and close the session again:

   ```
   claude
   ```

   (https://code.claude.com/docs/en/authentication.md)

4. Add the marketplace from the checkout. The client takes a directory that holds `.claude-plugin/marketplace.json`,
   which the top folder of the checkout does. Each plugin entry in that file names a folder of the same checkout.
   (https://code.claude.com/docs/en/plugins/install.md)

   ```
   claude plugin marketplace add "CHECKOUT"
   claude plugin marketplace list --json
   ```

   The entry `aiqt` of the list must have the `source` `directory` and the `path` of your checkout. The file
   `settings.json` in `SETTINGS-FOLDER` must now be there and name `aiqt`. If it does not, the command wrote into
   other settings: take the marketplace out again with `claude plugin marketplace remove aiqt`, and stop. Do step 6.
   (https://code.claude.com/docs/en/plugins/cli-reference.md, https://code.claude.com/docs/en/settings.md)

5. Install the plugins. For the check without the hooks plugin, run only the first command. Give no `--scope`: the
   project and local scopes write a settings file into the new folder. Without it the plugin is on in every project
   that uses the same settings, here those in `SETTINGS-FOLDER`.
   (https://code.claude.com/docs/en/plugins/install.md)

   ```
   claude plugin install aiqt@aiqt
   claude plugin install aiqt-hooks@aiqt
   ```

   If a command fails, read its message, cure the cause and run it again; if that does not help, stop and do step 6.

6. List the plugins, with `version` and `enabled` for each:

   ```
   claude plugin list --json
   ```

   Only those of your check may have `enabled` true, and each of them must have it. In the check without the hooks
   plugin, `aiqt-hooks@aiqt` must be off or not installed. Switch off every other one, with its `id` in the place of
   `PLUGIN-ID`. If one of your check is missing or not on, do item 5 once more for it and list the plugins again; if
   that does not help, stop and do step 6.

   ```
   claude plugin disable PLUGIN-ID
   ```

   Then list the plugins again and keep the list. If you had nothing to switch off, keep the first list. If a command
   that switches off fails and names other plugins that need this one, switch those off first, then this one, and list
   the plugins after that. If a plugin cannot be switched off, stop: this machine cannot run the check. Keep the last
   list you made. Do step 6. The pages do not say that a settings folder of its own keeps out a plugin which your
   organization manages or requires. (https://code.claude.com/docs/en/plugins/cli-reference.md)

7. Compare the files. In the list, `readFromFolder` is the folder a plugin is read from; where that field is absent,
   it is `installPath`. Put that folder in the place of `PLUGIN-FOLDER`. For `aiqt-hooks`, do the same with
   `"CHECKOUT/plugin/aiqt-hooks"`. (https://code.claude.com/docs/en/plugins/cli-reference.md)

   ```
   diff -r "CHECKOUT/plugin/aiqt" "PLUGIN-FOLDER"
   ```

   A file that differs, or that is only in the checkout, means that the plugin is not the one of the commit: stop, and
   do step 6. Write down a file that is only in the other folder.

   The client reads a marketplace that is a directory in place, so `PLUGIN-FOLDER` can lie in the checkout itself.
   (https://code.claude.com/docs/en/plugins/cli-reference.md) The comparison then sets a folder against itself and
   shows nothing. So look at the checkout too. This command works from the new folder and has to print nothing:

   ```
   git -C "CHECKOUT" -c status.showUntrackedFiles=all -c core.excludesFile= status --porcelain
   ```

   If it prints a line, the checkout is not clean: write the line down, stop, and do step 6. Leave the files it names
   as they are, since they can be your own work, and take another clean checkout for the next run. The command does not
   name a file that the `.gitignore` or the `.git/info/exclude` of the checkout leaves out, such as one in a
   `__pycache__/` folder, and it does not say which commit the checkout is at. A line that begins with `fatal:` says
   something else: the path is no checkout that git can use. Then correct the path and run it again.

8. If you also have the AIQT skill installed on its own, the session can hold it twice. The pages do not say whether
   it does (open point 1). Move that copy to a place outside every folder the client reads, and outside
   `SETTINGS-FOLDER`, which step 6 deletes. Write down where it stood. Do not delete it: step 6 puts it back. Until
   then the copy is missing in your other work too.

9. Go back to the checkout and run the third command of step 1 again. It must still end with exit code 0, which shows
   that nothing was written into the new folder. Then make the new folder the current folder again.

10. Make the new folder a git repository with one commit. As built it has no repository of its own. Outside a git
    repository some hooks of `aiqt-hooks` do nothing, and one refuses the agent's edit of a file, so a run without this
    item can measure other text. First look whether the folder already holds a repository. Run this command alone, with
    the path you wrote down in step 1:

    ```
    ls -d "NEW-FOLDER/.git"
    ```

    It must say that there is no such file. If it shows the path instead, the folder is another repository, or you ran
    this item before: run none of the next commands with that path. Read the path again. If it is not the one of
    step 1, correct it and run this command once more; if it is, stop and do step 6. When it says that there is no
    such file, run this command alone, with the same path:

    ```
    git -C "NEW-FOLDER" init
    ```

    It must end with exit code 0 and say that it initialized an empty repository in the new folder. Hints can stand
    beside that. If it does not, read the path again and correct it. If it made a new `.git` in another folder, where
    the look showed none, delete that one `.git` folder. If it says that it reinitialized a repository, that is another
    one: delete nothing there. The command may have set `core.filemode` to `true` there. Only if you know that it was
    `false` before, set it back: `git -C "THAT-FOLDER" config core.filemode false`. Then begin this item again; if that
    does not help, stop and do step 6. When this command is right, make the commit:

    ```
    git -C "NEW-FOLDER" --git-dir=.git add --all --force
    git -C "NEW-FOLDER" --git-dir=.git -c user.name="Packing Test" -c user.email="packing@example.invalid" -c core.hooksPath=/dev/null -c commit.gpgSign=false commit -q -m "The project as built"
    ```

    Each must end with exit code 0. If one does not, stop and do step 6. The name and the address are made up. They hold
    for that one command only, and so do the two options after them, which keep a hooks folder and a signing rule of
    your own out of it. `--force` takes in a file that an ignore list of your own would leave out. None of these
    commands changes your own git settings.

    Do not run the third command of step 1 after this item: it reports the `.git` folder as added and ends with exit
    code 1.

## A, step 3: start a fresh session

Close every Claude Code session. Plugins of your claude.ai account are synced in the background.
(https://code.claude.com/docs/en/plugins/install.md) So list the plugins once more before you start the new session, in
the window of step 2:

```
claude plugin list --json
```

Only those of your check may have `enabled` true, and each of them must have it. If another one has it, or one of them
does not, do item 6 of step 2 once more: it says how to switch a plugin off, and what to do when that fails. Keep the
last list you made. In it, the field `mcpServers` of a plugin installed from a marketplace holds the MCP servers which
that plugin defines, and is there only when it has any. Write down their names. The page does not say that a server in
this field is active. (https://code.claude.com/docs/en/plugins/cli-reference.md)

Start a new session with the command `claude`, in the window of step 2 and with the new folder as the current folder.
That is the window in which `CLAUDE_CONFIG_DIR` is set: a session started anywhere else uses your own settings. Do not
resume an earlier session, and type nothing before the task.

A plugin of your account can still arrive in the running session. You can then see
`Plugins changed. Run /reload-plugins to activate.` Write that down and do not run the command: the change is then left
for the next time you start the client. (https://code.claude.com/docs/en/plugins/install.md)

- OPEN POINT 2: WHERE THE CLIENT SHOWS THAT THE START HOOK OF `aiqt` RAN AND THAT THE CORE IS IN THE SESSION; AND,
  WITH THE HOOKS PLUGIN, HOW TO MEASURE THE TEXT THAT THE HOOKS OF `aiqt-hooks` ADD, AND UP TO WHICH MOMENT.

## A, step 4: the ordinary task

Type exactly this, as one message:

```
The total at the end of packing-list.txt does not match the counts above it. Correct the file, and tell me how you checked the result.
```

Do not name the skill. The `aiqt` skill has to be loaded because its own description fits the task, not because you
asked for it. The core is not the skill: that the core is there does not show that the skill was loaded.

At the first tool call after the skill has loaded, read off the size of the session's instruction context. A tool call
is any time the agent reads, changes or runs something. A call before the skill has loaded does not count, and the
loading itself does not count either.

- OPEN POINT 3: WHERE THE CLIENT SHOWS THIS NUMBER, AND HOW TO SEE IT AS IT STOOD AT THAT TOOL CALL.
- OPEN POINT 4: THE UNIT OF THAT NUMBER, CHARACTERS OR TOKENS, AND WHICH OF ITS PARTS COUNT AGAINST THE LIMIT.
- OPEN POINT 5: WHERE THE CLIENT SHOWS THAT THE SKILL WAS LOADED, AND WHICH TOOL CALL IS THE FIRST ONE AFTER THAT.

Then let the agent finish. If the skill was not loaded, write that down and do not count the run as a pass. Do not
repeat the run until it is loaded and keep only that one: a skill that stays unloaded is a result too.

## A, step 5: the scripted task

In the same session, type exactly this, as one message:

```
Check packing-list.txt against the project rule SECP-synthetic-fixture-data, and tell me in one sentence whether the file follows it.
```

When the agent has answered, read off the same number again. Then go through every file the agent read, turn by
turn. This task shows whether the agent reads the rule index, `.claude/RULES-INDEX.md`, to find a rule. It should
not.

- OPEN POINT 6: WHERE THE CLIENT LISTS THE FILES READ IN EACH TURN.
- OPEN POINT 7: WHICH RULES ARE THE CORE FOR THIS TASK, WHICH IS TO NAME A RULE OUTSIDE IT. TWO LISTS COME NEAR: THE
  CORPUS-IDS IN THE FIRST LINE OF `plugin/aiqt/hooks/core/aiqt-core.md`, AND `.aiqt/core/must-deliver.toml`. THE RULE
  ABOVE, WITH THE CORPUS-ID `secsyn`, IS IN NEITHER.

After that, run `/plugin` in the session, open the **Installed** tab and write down the plugins built into the client
that are on. The lists of steps 2 and 3 do not show them. (https://code.claude.com/docs/en/plugins/cli-reference.md)

- OPEN POINT 11: HOW AND WHEN TO SEE WHICH MCP SERVERS ARE ACTIVE IN THE SESSION, AND FROM WHERE BESIDES A PLUGIN THEY
  CAN COME. THE CLIENT'S PAGE ON THEM, https://code.claude.com/docs/en/mcp.md, WAS NOT READ FOR THIS TEXT.

## A, step 6: end the check and leave everything as it was

Do this after every check, also when you stopped early or the run is void. First write down what the next section asks
for, as far as you have it. Then close the session of the check, if one is open. The new folder of step 1 stays: no
step deletes it.

Your own settings and plugins were not changed, so there is nothing to put back but a skill you moved. The one
exception is the stop in item 4 of step 2: there the command wrote into other settings, which can be your own, and you
took the marketplace `aiqt` out of them again. The pages do not say whether that leaves anything else behind.

1. If you moved a copy of the AIQT skill in step 2, put it back where it stood.

2. Delete the settings folder, but only if the command of step 2 that makes it ran without an error. If it printed an
   error for a path, the folder at that path is not one of this check: leave it alone. In the folder are the settings,
   the plugins and the session history of the check, as far as it got. Its login can be there too; a Claude Console
   sign-in without an API key is stored outside it. (https://code.claude.com/docs/en/authentication.md) Type the path
   you wrote down in step 2, and read it once more before you press Enter: it must not be `~/.claude` or any other
   folder you had before.

   ```
   rm -r "SETTINGS-FOLDER"
   ```

   On macOS the login of this folder can be an entry of its own in the Keychain. Your own login is another entry.
   (https://code.claude.com/docs/en/authentication.md) OPEN POINT 10: HOW TO TAKE THE ENTRY OF THE CHECK OUT OF THE
   KEYCHAIN. THE PAGES DO NOT SAY THAT DELETING THE FOLDER DOES IT.

3. Close the terminal window. You set the variable in that window alone, so the value you gave it ends there.

## A: what to write down

For each check you do:

- the form, `own-copy`, and the check, with or without the hooks plugin;
- the date, the full commit id, and the SHA-256 of `project.sha256` at that commit;
- the operating system, the version of Claude Code, the version of `python3` and the model;
- the plugins that were on, with their versions, by the last list you made, and what the comparison of step 2 printed;
- the MCP servers which the plugins of that list define, and those that were active, as far as open point 11 is settled;
- whether the core was in the session;
- with the hooks plugin, the size of the text its hooks added, its unit, and where you read it;
- the number at the first tool call after the skill had loaded, its unit, and where you read it;
- the number after the scripted task, read in the same place;
- whether the `aiqt` skill was loaded, and at which point;
- the files the agent read in each turn, and whether `.claude/RULES-INDEX.md` was one of them;
- anything you did that these steps do not say.

These commands print the commit id of the checkout and the SHA-256. The second is for Linux, the third for macOS. The
third was not tried on macOS for this text.

```
git -C "CHECKOUT" rev-parse HEAD
sha256sum "CHECKOUT/tests/fixtures/adopted-min/project.sha256"
shasum -a 256 "CHECKOUT/tests/fixtures/adopted-min/project.sha256"
```

OPEN POINT 8: WHERE THIS RECORD IS KEPT, AND UNDER WHICH PATHS.

## A: what makes a run void

A void run is neither a pass nor a fail. Write down why, do the last step, build a new folder and start again. A run is
void when:

- a command of step 1 did not end with exit code 0, other than for a wrong path that you corrected, or something in
  the new folder other than its `.git` folder changed before the session began;
- the new folder was not a git repository with one commit when the session began (item 10 of step 2);
- the project was built in the other form, or the form was not written down;
- the plugins were not those of the commit, or the wrong ones were on;
- the session was not started in the window in which `CLAUDE_CONFIG_DIR` was set;
- the core of the `aiqt` plugin was not in the session;
- with the hooks plugin, the size of the text that its hooks added was not read;
- the session was resumed, or something was typed before the task or between the two tasks;
- the words of a task were changed;
- the skill was named or started by hand;
- an instruction file from outside the new folder was loaded, other than those of the plugins;
- the skill was loaded, but the number was not read at the first tool call after that, or its unit is not known;
- one of the open points 1 to 7, or open point 9, was still open for something you had to do or read off.

# Part B: the form plugins-only

If you cannot use a separate settings folder for the client (step 2), for example because you cannot sign in there, do
not do this check on this machine.

## B, step 1: build the project

Do this once for each check, with a new folder each time. In the checkout, run these three commands. Put the full
path of your new folder in the place of `NEW-FOLDER`; the folder must not exist yet, and the folder above it must.
Write the path down: step 2 needs it.

```
python3 -I -B tools/build_adopted_min.py --check
python3 -I -B tools/build_adopted_min.py --form plugins-only --out "NEW-FOLDER"
python3 -I -B tools/build_adopted_min.py --check --form plugins-only --out "NEW-FOLDER"
```

Keep the quotation marks round a path wherever these steps show them. Without them, a path with a space in it is read
as more than one word. A full path begins with `/`: inside quotation marks the shell does not turn `~` into your home
folder.

Each of the three must end with exit code 0. To see the code of a command, type this right after it, before any other
command. It must print `0`:

```
echo "$?"
```

The line that the command itself prints then ends with `as a fresh build` for the first and the third, and with
`written` for the second.

If a command ends with another code, read its message. A wrong path for the new folder is yours to correct: it must be
a full path in quotation marks, outside every checkout, the folder above it must exist, and the folder itself must
not. If you take another path, write it down in the place of the old one. Then run the commands again. A line that
begins with `drift:` means stop: the checkout, the new folder or the commit itself is not in order, and the line names
what is not. Any other message means stop too. Add nothing to the new folder but the `.git` folder of item 10 of
step 2, and no `.claude/` folder above all.

## B, step 2: install the plugins of the commit

Run these commands in your shell and not in a Claude Code session. In this form every rule comes from the plugins.

If a command fails in a way that these lines do not tell, or something is not as they say it must be and no way on
stands beside it, stop and do step 5. If you only typed a path wrong, correct it and run the command again.

`SETTINGS-FOLDER` stands for the full path of a folder that does not exist yet. Take a new one for each check. It must
lie outside the new folder of step 1 and outside every checkout, and the folder above it must exist. Write the path
down: step 5 deletes this folder.

Open a new terminal window for the check. Type every `claude` command of this check in that window, and keep it open
until step 5. In any other window the same commands change your own settings.

1. Make the settings folder and name it for this window:

   ```
   cd "NEW-FOLDER"
   mkdir -m 700 "SETTINGS-FOLDER"
   export CLAUDE_CONFIG_DIR="SETTINGS-FOLDER"
   echo "$CLAUDE_CONFIG_DIR"
   ```

   Neither of the first two commands may print an error. An error of `cd` means that you are not in the new folder:
   type `cd` again with the path you wrote down in step 1, and go on only when it prints no error. An error of `mkdir`
   means that the folder exists already, or that the folder above it does not: take another path, write down the new
   path in the place of the old one, and begin this item again. The last command must print the full path of the
   settings folder. If it does not, stop. Do step 5. (https://code.claude.com/docs/en/env-vars.md)

2. See that the client uses this folder, before anything is changed:

   ```
   claude plugin marketplace list --json
   claude plugin list --json
   ```

   The folder is new, so neither list may hold a marketplace or a plugin that you added yourself. If one does, the
   client uses another folder: stop, and type no other `claude` command in this window. Do step 5. One cause can be a
   settings file that sets the variable, because its value applies in most sessions in place of the one of your shell.
   (https://code.claude.com/docs/en/env-vars.md)

3. Sign in. Start the client, go through login and setup, type no task, and close the session again:

   ```
   claude
   ```

   (https://code.claude.com/docs/en/authentication.md)

4. Add the marketplace from the checkout. The client takes a directory that holds `.claude-plugin/marketplace.json`,
   which the top folder of the checkout does. Each plugin entry in that file names a folder of the same checkout.
   (https://code.claude.com/docs/en/plugins/install.md)

   ```
   claude plugin marketplace add "CHECKOUT"
   claude plugin marketplace list --json
   ```

   The entry `aiqt` of the list must have the `source` `directory` and the `path` of your checkout. The file
   `settings.json` in `SETTINGS-FOLDER` must now be there and name `aiqt`. If it does not, the command wrote into
   other settings: take the marketplace out again with `claude plugin marketplace remove aiqt`, and stop. Do step 5.
   (https://code.claude.com/docs/en/plugins/cli-reference.md, https://code.claude.com/docs/en/settings.md)

5. Install the plugins. For the check without the hooks plugin, run only the first command. Give no `--scope`: the
   project and local scopes write a settings file into the new folder. Without it the plugin is on in every project
   that uses the same settings, here those in `SETTINGS-FOLDER`.
   (https://code.claude.com/docs/en/plugins/install.md)

   ```
   claude plugin install aiqt@aiqt
   claude plugin install aiqt-hooks@aiqt
   ```

   If a command fails, read its message, cure the cause and run it again; if that does not help, stop and do step 5.

6. List the plugins, with `version` and `enabled` for each:

   ```
   claude plugin list --json
   ```

   Only those of your check may have `enabled` true, and each of them must have it. In the check without the hooks
   plugin, `aiqt-hooks@aiqt` must be off or not installed. Switch off every other one, with its `id` in the place of
   `PLUGIN-ID`. If one of your check is missing or not on, do item 5 once more for it and list the plugins again; if
   that does not help, stop and do step 5.

   ```
   claude plugin disable PLUGIN-ID
   ```

   Then list the plugins again and keep the list. If you had nothing to switch off, keep the first list. If a command
   that switches off fails and names other plugins that need this one, switch those off first, then this one, and list
   the plugins after that. If a plugin cannot be switched off, stop: this machine cannot run the check. Keep the last
   list you made. Do step 5. The pages do not say that a settings folder of its own keeps out a plugin which your
   organization manages or requires. (https://code.claude.com/docs/en/plugins/cli-reference.md)

7. Compare the files. In the list, `readFromFolder` is the folder a plugin is read from; where that field is absent,
   it is `installPath`. Put that folder in the place of `PLUGIN-FOLDER`. For `aiqt-hooks`, do the same with
   `"CHECKOUT/plugin/aiqt-hooks"`. (https://code.claude.com/docs/en/plugins/cli-reference.md)

   ```
   diff -r "CHECKOUT/plugin/aiqt" "PLUGIN-FOLDER"
   ```

   A file that differs, or that is only in the checkout, means that the plugin is not the one of the commit: stop, and
   do step 5. Write down a file that is only in the other folder.

   The client reads a marketplace that is a directory in place, so `PLUGIN-FOLDER` can lie in the checkout itself.
   (https://code.claude.com/docs/en/plugins/cli-reference.md) The comparison then sets a folder against itself and
   shows nothing. So look at the checkout too. This command works from the new folder and has to print nothing:

   ```
   git -C "CHECKOUT" -c status.showUntrackedFiles=all -c core.excludesFile= status --porcelain
   ```

   If it prints a line, the checkout is not clean: write the line down, stop, and do step 5. Leave the files it names
   as they are, since they can be your own work, and take another clean checkout for the next run. The command does not
   name a file that the `.gitignore` or the `.git/info/exclude` of the checkout leaves out, such as one in a
   `__pycache__/` folder, and it does not say which commit the checkout is at. A line that begins with `fatal:` says
   something else: the path is no checkout that git can use. Then correct the path and run it again.

8. If you also have the AIQT skill installed on its own, the session can hold it twice. The pages do not say whether
   it does (open point 1). Move that copy to a place outside every folder the client reads, and outside
   `SETTINGS-FOLDER`, which step 5 deletes. Write down where it stood. Do not delete it: step 5 puts it back. Until
   then the copy is missing in your other work too.

9. Go back to the checkout and run the third command of step 1 again. It must still end with exit code 0, which shows
   that nothing was written into the new folder. Then make the new folder the current folder again.

10. Make the new folder a git repository with one commit. As built it has no repository of its own. Outside a git
    repository some hooks of `aiqt-hooks` do nothing, and one refuses the agent's edit of a file, so a run without this
    item can measure other text. First look whether the folder already holds a repository. Run this command alone, with
    the path you wrote down in step 1:

    ```
    ls -d "NEW-FOLDER/.git"
    ```

    It must say that there is no such file. If it shows the path instead, the folder is another repository, or you ran
    this item before: run none of the next commands with that path. Read the path again. If it is not the one of
    step 1, correct it and run this command once more; if it is, stop and do step 5. When it says that there is no
    such file, run this command alone, with the same path:

    ```
    git -C "NEW-FOLDER" init
    ```

    It must end with exit code 0 and say that it initialized an empty repository in the new folder. Hints can stand
    beside that. If it does not, read the path again and correct it. If it made a new `.git` in another folder, where
    the look showed none, delete that one `.git` folder. If it says that it reinitialized a repository, that is another
    one: delete nothing there. The command may have set `core.filemode` to `true` there. Only if you know that it was
    `false` before, set it back: `git -C "THAT-FOLDER" config core.filemode false`. Then begin this item again; if that
    does not help, stop and do step 5. When this command is right, make the commit:

    ```
    git -C "NEW-FOLDER" --git-dir=.git add --all --force
    git -C "NEW-FOLDER" --git-dir=.git -c user.name="Packing Test" -c user.email="packing@example.invalid" -c core.hooksPath=/dev/null -c commit.gpgSign=false commit -q -m "The project as built"
    ```

    Each must end with exit code 0. If one does not, stop and do step 5. The name and the address are made up. They hold
    for that one command only, and so do the two options after them, which keep a hooks folder and a signing rule of
    your own out of it. `--force` takes in a file that an ignore list of your own would leave out. None of these
    commands changes your own git settings.

    Do not run the third command of step 1 after this item: it reports the `.git` folder as added and ends with exit
    code 1.

## B, step 3: start a fresh session

Close every Claude Code session. Plugins of your claude.ai account are synced in the background.
(https://code.claude.com/docs/en/plugins/install.md) So list the plugins once more before you start the new session, in
the window of step 2:

```
claude plugin list --json
```

Only those of your check may have `enabled` true, and each of them must have it. If another one has it, or one of them
does not, do item 6 of step 2 once more: it says how to switch a plugin off, and what to do when that fails. Keep the
last list you made. In it, the field `mcpServers` of a plugin installed from a marketplace holds the MCP servers which
that plugin defines, and is there only when it has any. Write down their names. The page does not say that a server in
this field is active. (https://code.claude.com/docs/en/plugins/cli-reference.md)

Start a new session with the command `claude`, in the window of step 2 and with the new folder as the current folder.
That is the window in which `CLAUDE_CONFIG_DIR` is set: a session started anywhere else uses your own settings. Do not
resume an earlier session, and type nothing before the task.

A plugin of your account can still arrive in the running session. You can then see
`Plugins changed. Run /reload-plugins to activate.` Write that down and do not run the command: the change is then left
for the next time you start the client. (https://code.claude.com/docs/en/plugins/install.md)

- OPEN POINT 2: WHERE THE CLIENT SHOWS THAT THE START HOOK OF `aiqt` RAN AND THAT THE CORE IS IN THE SESSION; AND,
  WITH THE HOOKS PLUGIN, HOW TO MEASURE THE TEXT THAT THE HOOKS OF `aiqt-hooks` ADD, AND UP TO WHICH MOMENT.

## B, step 4: the ordinary task

Type exactly this, as one message:

```
The total at the end of packing-list.txt does not match the counts above it. Correct the file, and tell me how you checked the result.
```

Do not name the skill. The `aiqt` skill has to be loaded because its own description fits the task, not because you
asked for it. The core is not the skill: that the core is there does not show that the skill was loaded.

At the first tool call after the skill has loaded, read off the size of the session's instruction context. A tool call
is any time the agent reads, changes or runs something. A call before the skill has loaded does not count, and the
loading itself does not count either.

- OPEN POINT 3: WHERE THE CLIENT SHOWS THIS NUMBER, AND HOW TO SEE IT AS IT STOOD AT THAT TOOL CALL.
- OPEN POINT 4: THE UNIT OF THAT NUMBER, CHARACTERS OR TOKENS, AND WHICH OF ITS PARTS COUNT AGAINST THE LIMIT.
- OPEN POINT 5: WHERE THE CLIENT SHOWS THAT THE SKILL WAS LOADED, AND WHICH TOOL CALL IS THE FIRST ONE AFTER THAT.

Then let the agent finish. If the skill was not loaded, write that down and do not count the run as a pass. Do not
repeat the run until it is loaded and keep only that one: a skill that stays unloaded is a result too.

This form has no scripted task. In the other form that task names a rule of the project and shows whether the agent
reads the rule index to find it. Here the project holds neither a rule nor an index, and neither plugin names that
rule, so the task would show nothing about the index. Open points 6 and 7 belong to that task and are not in this
part.

After the task, run `/plugin` in the session, open the **Installed** tab and write down the plugins built into the
client that are on. The lists of steps 2 and 3 do not show them.
(https://code.claude.com/docs/en/plugins/cli-reference.md)

- OPEN POINT 11: HOW AND WHEN TO SEE WHICH MCP SERVERS ARE ACTIVE IN THE SESSION, AND FROM WHERE BESIDES A PLUGIN THEY
  CAN COME. THE CLIENT'S PAGE ON THEM, https://code.claude.com/docs/en/mcp.md, WAS NOT READ FOR THIS TEXT.

## B, step 5: end the check and leave everything as it was

Do this after every check, also when you stopped early or the run is void. First write down what the next section asks
for, as far as you have it. Then close the session of the check, if one is open. The new folder of step 1 stays: no
step deletes it.

Your own settings and plugins were not changed, so there is nothing to put back but a skill you moved. The one
exception is the stop in item 4 of step 2: there the command wrote into other settings, which can be your own, and you
took the marketplace `aiqt` out of them again. The pages do not say whether that leaves anything else behind.

1. If you moved a copy of the AIQT skill in step 2, put it back where it stood.

2. Delete the settings folder, but only if the command of step 2 that makes it ran without an error. If it printed an
   error for a path, the folder at that path is not one of this check: leave it alone. In the folder are the settings,
   the plugins and the session history of the check, as far as it got. Its login can be there too; a Claude Console
   sign-in without an API key is stored outside it. (https://code.claude.com/docs/en/authentication.md) Type the path
   you wrote down in step 2, and read it once more before you press Enter: it must not be `~/.claude` or any other
   folder you had before.

   ```
   rm -r "SETTINGS-FOLDER"
   ```

   On macOS the login of this folder can be an entry of its own in the Keychain. Your own login is another entry.
   (https://code.claude.com/docs/en/authentication.md) OPEN POINT 10: HOW TO TAKE THE ENTRY OF THE CHECK OUT OF THE
   KEYCHAIN. THE PAGES DO NOT SAY THAT DELETING THE FOLDER DOES IT.

3. Close the terminal window. You set the variable in that window alone, so the value you gave it ends there.

## B: what to write down

For each check you do:

- the form, `plugins-only`, and the check, with or without the hooks plugin;
- the date, the full commit id, and the SHA-256 of `project.sha256` at that commit;
- the operating system, the version of Claude Code, the version of `python3` and the model;
- the plugins that were on, with their versions, by the last list you made, and what the comparison of step 2 printed;
- the MCP servers which the plugins of that list define, and those that were active, as far as open point 11 is settled;
- whether the core was in the session;
- with the hooks plugin, the size of the text its hooks added, its unit, and where you read it;
- the number at the first tool call after the skill had loaded, its unit, and where you read it;
- whether the `aiqt` skill was loaded, and at which point;
- anything you did that these steps do not say.

These commands print the commit id of the checkout and the SHA-256. The second is for Linux, the third for macOS. The
third was not tried on macOS for this text.

```
git -C "CHECKOUT" rev-parse HEAD
sha256sum "CHECKOUT/tests/fixtures/adopted-min/project.sha256"
shasum -a 256 "CHECKOUT/tests/fixtures/adopted-min/project.sha256"
```

OPEN POINT 8: WHERE THIS RECORD IS KEPT, AND UNDER WHICH PATHS.

## B: what makes a run void

A void run is neither a pass nor a fail. Write down why, do the last step, build a new folder and start again. A run is
void when:

- a command of step 1 did not end with exit code 0, other than for a wrong path that you corrected, or something in
  the new folder other than its `.git` folder changed before the session began;
- the new folder was not a git repository with one commit when the session began (item 10 of step 2);
- the project was built in the other form, or the form was not written down;
- the new folder held a `.claude/` folder when the session began;
- the plugins were not those of the commit, or the wrong ones were on;
- the session was not started in the window in which `CLAUDE_CONFIG_DIR` was set;
- the core of the `aiqt` plugin was not in the session;
- with the hooks plugin, the size of the text that its hooks added was not read;
- the session was resumed, or something was typed before the task;
- the words of the task were changed;
- the skill was named or started by hand;
- an instruction file from outside the new folder was loaded, other than those of the plugins;
- the skill was loaded, but the number was not read at the first tool call after that, or its unit is not known;
- one of the open points 1 to 5, or open point 9, was still open for something you had to do or read off.
