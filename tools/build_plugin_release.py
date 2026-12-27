#!/usr/bin/env python3
"""Plugin release builder: the byte-deterministic plugin archives and the hosted marketplace. Stdlib only,
offline, fail-closed.

Packaging change 3. It packs each plugin root the repository marketplace (.claude-plugin/marketplace.json)
lists into one zip, and renders the hosted marketplace a url marketplace source points at. The fleet plugin
distribution standard of 2026-11-15 sets the names and places:

  site/downloads/<plugin>-plugin-<V>.zip  served at SITE_ORIGIN + /downloads/<plugin>-plugin-<V>.zip
  site/marketplace.json                   served at SITE_ORIGIN + /marketplace.json (the site root)
  site/downloads/SHA256SUMS               the versioned zips' digests, sha256sum format (no alias, no
                                          unversioned file)
  site/_redirects (one generated block)   /downloads/<plugin>-plugin-latest.zip answering 302 (never 301)
                                          to the current versioned archive; an alias has no bytes of its own

The skill plugin's archive is aiqt-plugin-<V>.zip as the standard names it. The hooks plugin's archive is
aiqt-hooks-plugin-<V>.zip, the same <plugin>-plugin-<V> rule, as the maintainer ruled for the two-plugin
layout (the standard names one plugin per project): each archive has its own SHA256SUMS line and its own
latest alias. The versioned skill archive is aiqt-skill-<V>.zip for every skill version (skill_archive_name,
the one spelling this tool and check_artifact_checksums use, with no change of name at 1.1.1);
tools/gen_skill.py writes the zip, and the 1.1.1 freeze sets its
/downloads/aiqt-latest.zip /downloads/aiqt-skill-N.zip 302 line in site/_redirects by hand (RELEASING.md step 2 says
the freeze adds it and step 3 says this tool keeps it byte for byte; no tool writes that line), one line set by the
maintainer above the generated block. render_redirects keeps every line outside the block in its
order and puts the block at the end of the file, so a line set after the block is moved above it in the render and,
once the record carries the plugin archives, --check reports site/_redirects out of date with the render (exit 1;
self-test row D9). This tool never lists the alias in SHA256SUMS. The file is read as UTF-8 text (redirects_text),
split on LF only and written back with LF line ends and one final line feed, the generated block last
(render_redirects), so a missing final line feed outside the block is normalized, while a carriage return (a CRLF or
lone CR line end) anywhere in the file is refused (exit 2); the text of every line outside the block, and their
order, is kept.

The archive (deterministic_zip). Members are every regular file under the plugin root, sorted by their
ASCII path relative to that root, so the root sits at the top of the zip (.claude-plugin/plugin.json has no
prefix directory). Each member has the date 1980-01-01 00:00:00, STORED (no compression, so the bytes never
depend on the zlib version), create_system 3, mode 0644 and no extra field or comment; there are no
directory entries. These are the settings gen_skill.render_zip pins for the skill zip, and the self-test
compares the bytes with gen_skill._contract_zip, the byte-level oracle. The member walk runs beneath directory
handles (collect_members): it judges each entry by fstatat without following it and refuses (exit 2, writing
nothing) a symlink, a hard link (st_nlink other than 1), a FIFO or other non-regular entry, a name that is not
ASCII or holds a NUL byte or another control character, a backslash, a colon or a `..` component, a file that no
target in .aiqt/gensrc.json covers (a stray such as __pycache__), and any member named marketplace.json (the digest
cycle guard below). Each subdirectory is opened with O_DIRECTORY and O_NOFOLLOW beneath its parent's handle, and
each file with O_NOFOLLOW and O_NONBLOCK beneath its directory's handle and refused when fstat does not show a
regular file, so an entry swapped after the fstatat neither follows a link nor blocks on a FIFO. The self-test T4
asserts each refusal by its own reason, not by the exit code alone.

Confinement. Every file this tool opens for reading or writing under the repository root, in every run
mode, except the FILE of --catalogue, is reached one component at a time beneath the handle of the directory above
it (_open_dir, _open_beneath): each directory is opened with O_DIRECTORY and O_NOFOLLOW relative to its parent's
descriptor and the last component
with O_NOFOLLOW, so a symlink at any component below the root (site/, site/downloads, a release file, changelog.toml,
a plugin root or its .claude-plugin, among others) is exit 2 and is never followed out of the repository. --out
writes the same way beneath the handle of the new directory it creates. The root itself is opened as given and not
judged. The --out path is made absolute lexically, never resolved through a link: one inside the repository
is created and written beneath the root's handle, so a symlinked component there is exit 2. So is one whose
parent directories reach the repository through a symlink (an alias of the root, or a link to site/ or
site/downloads): the parent is resolved one component and one link hop at a time (never os.path.realpath,
which followed the repository's own symlinked site/), the first point that reaches the real root maps the rest of the
path below the root unresolved, and that rest is created and written beneath the root's handle (out_inside_root).
Any other --out path is the operator's own and is opened as
given, its last component made with mkdir. Disclosed race: the walk judges each parent component
by path (os.path.islink, os.readlink) and that verdict decides where the files go, so a link outside the repository
swapped between the walk and the mkdir of an --out path judged outside can redirect that mkdir and the writes below it
(write_set opens that directory as given) into the repository; nothing here prevents it.
A platform without O_DIRECTORY, O_NOFOLLOW and dir_fd support refuses every such
path (exit 2). Some checks still classify an entry with a path-textual lstat before the open beneath a handle (the
hooks manifest and its parent directories, the plugin-root components in plugin_root_link_problem, the bridge-root
walk of preflight leg (e), which also lists directories by path, and skill_dir_problems; site/marketplace.json is
classified by fstatat beneath the site/ handle instead). That
lstat decides which finding to report and, for an entry it shows absent or present, whether there is one: an
absent skills entry (skill_dir_problems) and an absent hooks manifest the gensrc registry does not name
(bridge_declaration) pass on it alone, and a bridge-root entry it lists is a stray on it alone; none of those
entries is ever read, and every byte of the repository's release inputs and outputs this tool
reads or writes goes through a handle. Outside that scope: the FILE of --catalogue, Python's import of tools/gen_skill
(--check and --self-test), its imports of tools/_gen_common and tools/_plugin_release_model at startup in every
mode, its import of tools/check_release_cut (--check, --catalogue and --self-test, for the git environment),
which puts opf/tools first on sys.path and imports opf/tools/_semver, and the self-test's reads of its
sibling tools' sources go by path. The FP git reads (below) are git's own, not this tool's
handle reads.

Identity and dependency gate, read from the plugin.json inside each built archive (never from disk): name
equals the marketplace entry name and the plugin directory name; version equals the release version <V> and
the marketplace entry version when that is present. Each dependency names another plugin of the same
marketplace, written "<name>", "<name>@<marketplace>" or an object with name, an optional marketplace equal
to this marketplace and an optional version equal to <V> exactly; a foreign marketplace (it would escape the
pin), an unknown plugin or any range is refused (exit 2). The range grammar is undocumented (plan U4).
Skill placement, read from the same built archives: only the skill plugin aiqt (SKILL_PLUGIN_NAME) may carry a
member under skills/. The hooks plugin declares a dependency on it instead of carrying a copy, and plugin skills
are namespaced, so a skills/ member in any other archive would load the chat skill twice: refused (exit 2, T15).

Bridge plugins and the preflight. The hooks manifest's optional [bridge] table (plugins = [<name>, ...]) declares
the bridge plugins (bridge_declaration; parse_bridge is the one parser, which gen_hooks load_manifest also calls). An
absent table, or a tree with no hooks manifest whose gensrc registry names none as a source (a source equal to it
or a directory source ending in / above it), declares none; a hooks manifest the registry names that is missing, a
registry entry whose sources is not an array of strings, one that is not a regular file by lstat (a symlink,
dangling or not, a directory or a FIFO), a directory above it that lstat shows is not a directory (a symlink or a
file), a top-level key gen_hooks load_manifest does not accept (a misspelled [bridges] is never read as no table), a
malformed table, a table naming the skill plugin or the enforcement plugin (the [plugin] name) as a bridge, or a
declared table with no [plugin] name of gen_hooks' form ([a-z][a-z0-9-]*) is exit 2. tools/gen_hooks.py renders the
two-plugin marketplace only, so it
refuses (exit 2) a [bridge] table in the authoring tree rather than render a marketplace this preflight fails.
Every marketplace plugin is archived, a bridge plugin included: the declaration filters nothing. preflight_problems
judges each declared bridge plugin: the repository marketplace must list it; from its working-tree plugin.json,
(leg a) the name equals the marketplace entry name and the directory name, (leg b) its dependencies pass the
dependency gate with the release version (in a development tree, the build version: the working-tree plugin.json
version of the first plugin the repository marketplace lists, which --out reads and builds every plugin at; a
missing one or one that is not X.Y.Z is a finding, so a range or other non-X.Y.Z pin never passes), (leg c) they
are exactly the enforcement plugin and the skill plugin, (leg d) its version equals the enforcement plugin's
plugin.json version and the release or build version (an unreadable or malformed plugin.json is exit 2); and
(leg e) its root must hold exactly .claude-plugin/plugin.json, LICENSE and NOTICE, judged by lstat, any other entry
being a stray, each of the three a regular file with one link (st_nlink 1, as the member walk requires) that opens
with O_NOFOLLOW and O_NONBLOCK as a regular file (one that cannot be read or walked is exit 2).
--check runs it in every state, a development tree included (a finding is exit 1); the default run and --out run
it before building the release archives and refuse (exit 2, nothing written) on a finding (--out first builds the
first plugin's archive in memory, only to read the build version from its plugin.json).

The hosted marketplace (render_catalog) copies the repository marketplace, key order kept, and replaces only
each plugin entry's source with {"source": "archive", "url": "https://aiqt.ai/downloads/<plugin>-plugin-
<V>.zip", "sha256": "<64 lowercase hex>"}. The URL prefix is the literal SITE_ORIGIN, never the
AIQT_SITE_HOST override of _gen_common, so the bytes never depend on the environment. The sha256 is copied
from the release record (changelog.toml [release.artifacts] for <V>), never typed and never taken from the
working tree alone; the check also compares it with the archive bytes. The spelling of the archive source
discriminator key is undocumented in the consumer facts (plan U1).

Digest cycle. The archives are built first; the maintainer computes their digests (RELEASING.md step 2) and
records them in changelog.toml (step 3); a second run renders the marketplace, SHA256SUMS and the alias block from that
record. The marketplace sits outside every plugin root and no member may be named marketplace.json, so no
file holds a hash of something that holds it (self-test T9).

Lifecycle. The release files are a frozen record: their bytes are fixed at the cut, and a rerun rewrites a recorded
archive only with identical bytes. A default run at the release version (the step 3 rerun included) rebuilds each
archive and refuses bytes that differ from the recorded digest (overwrite_problem), so a rerun keeps the recorded
bytes but replaces the file itself: an archive whose rebuild matches is still in the write set and is renamed into
place as a new file (its inode, mode and times are the new file's).
  VERSION X.Y.Z-dev, or below PACKAGING_FIRST_VERSION: the default run writes nothing (NOT APPLICABLE).
  VERSION X.Y.Z at or above PACKAGING_FIRST_VERSION (from the freeze to the reopening): the default run
  writes the archives, refusing (exit 2) bytes that differ from a digest already recorded for <V>; once the
  record carries every plugin archive digest it also writes the marketplace, SHA256SUMS and the alias block.
  Every write goes through one write set (write_set): each directory is opened beneath the handle of the one
  above it (a symlinked or non-directory site/ or site/downloads is exit 2 before any temporary exists), each file
  is first written to an exclusive temporary beside it beneath its directory's handle, its earlier bytes are read
  beneath the same handle (a symlink or a non-regular file there is refused, exit 2, and rolled back), then all
  are renamed into place beneath the handle. --check and the next default run read each release file back through
  the MAX_READ_BYTES bound, so an archive (in every mode that builds one, --check and --out included) or another
  output larger than that bound (the hosted marketplace included: --out judges every rendered output before it
  makes its directory) is exit 2 before anything is written (size_problem, row D11). A write error (an OSError: a stale temporary, a full disk) is
  exit 2 and the rollback is attempted, not guaranteed: every temporary this run created is removed, and
  each file already renamed into place is removed when it did not exist before, or else gets its earlier
  bytes back through a second write (its earlier bytes only; its inode, mode and times are not kept). A
  failure in phase 1 renames nothing, so every file of the set keeps its earlier bytes. When a restore
  write, a removal or a temporary's removal itself fails, the rollback is incomplete: the error names each
  such file, that file may hold this run's bytes or a truncated copy of its earlier bytes, and the set on
  disk may be partial. Only an OSError starts the rollback; a run killed or interrupted during the renames
  rolls nothing back and can leave a partial set and its temporaries. An --out run that fails after making its
  directory removes that directory again when it is empty, and otherwise names it for removal (row D11 (e)); one
  removed before the close of its parent's descriptor failed is named as removed, with that close error.
  What each run reads, and where it fails closed (exit 2) on an unreadable or malformed input. Each input below is
  read beneath directory handles (Confinement above), so a symlink at any of its components is exit 2 too.
  - The default run on an X.Y.Z-dev VERSION, or one below PACKAGING_FIRST_VERSION, reads VERSION only (an
    unreadable or malformed VERSION is exit 2) and then exits 0 writing nothing: it reads no manifest, registry or
    changelog.toml, so it judges none of them.
  - The default run in the release state, --check in every state and --out read the repository marketplace and
    refuse a plugin source that is not ./ and then non-empty components, none `.` or `..`, holding no NUL byte or
    other control character (parse_repo_marketplace, name_problem), and a plugin root with a symlink at any
    component (load_repo_marketplace); and they read the gensrc registry whether or not the hooks manifest exists
    and refuse one that cannot be read or is malformed (load_gensrc: a kind outside GENSRC_KINDS, a file or tree
    target of any kind (block included) or a sources entry that does not name a path inside the
    repository, a tree target without a trailing / or a file or block target with one, and a registry nested
    too deeply to parse included). Every JSON input (the repository marketplace, the registry, each plugin.json and the
    hosted marketplace) refuses NaN, Infinity and -Infinity (strict_json), so no non-RFC-8259 constant
    reaches site/marketplace.json, and refuses an object that repeats a key (strict_json, so a repeated
    plugins or source key is never read as whichever came last).
  - The default run in the release state and --check read changelog.toml and refuse a [[release]] whose version is
    missing or not X.Y.Z, or whose version an earlier [[release]] already has (parse_releases), and a
    recorded plugin archive of a release's own version whose value is
    not sha256 and 64 lowercase hex (recorded_archives). --out reads neither VERSION nor changelog.toml.
  - A recorded skill zip value other than sha256 and 64 lowercase hex is refused (recorded_archives, and
    sums_entries, so it is never written into SHA256SUMS) for the release's own versioned skill zip in every armed
    release at or above PACKAGING_FIRST_VERSION: by --check in every state and by the default run in the release
    state (an X.Y.Z-dev default run reads no changelog.toml, above).
  Every run that builds archives, and --check on a development tree when the build version can be told, also
  passes each repository marketplace entry's own dependencies through the dependency gate
  (marketplace_entry_problems), since render_catalog copies them into the hosted marketplace: a range there is
  exit 2 at the build and exit 1 under --check on a development tree (when the build version cannot be told,
  dev_build_problems skips that gate for every plugin, as below). In every armed release at or above PACKAGING_FIRST_VERSION (recorded_archives reads no
  release below it), a plugin archive key under site/downloads/ that names another version is exit 2, and so is
  a versioned skill zip key under site/downloads/ that is not the release's own aiqt-skill-X.Y.Z.zip (another
  version's in either spelling, or the earlier spelling aiqt-X.Y.Z.zip of its own); a key outside
  site/downloads/ is not judged here (check_artifact_checksums A1 refuses it, exit 2, in the latest armed release
  only: armed passes that release's table alone to validate_table).
  --check on a development tree, which builds no archive, runs the identity and dependency gates on every plugin's
  working-tree plugin.json at the build version (dev_build_problems), so it reports --out's identity and dependency
  refusals (T5, T6) whether or not a [bridge] table is declared (exit 1), but not the member-walk refusals (T4, T9)
  or the archive size bound (D11), which --out can still raise after a clean development check; when the build
  version cannot be told (plugin 0's plugin.json missing or its version not X.Y.Z) that is itself the finding
  (exit 1) and none of those T5/T6 gates runs for any plugin
  (the name, directory and dependency-shape checks included), a later plugin's missing plugin.json still being
  named, while the bridge preflight still judges each declared bridge plugin (preflight_problems); a plugin.json that is a symlink or is reached through a symlinked
  plugin root or .claude-plugin is exit 2 there, as --out refuses it, and stays exit 2 when the build version
  cannot be told. --check opens site/downloads/SHA256SUMS beneath the handles in every state, so a
  symlinked or non-regular one is exit 2 on a development tree too, and so is every plugin
  archive listed in site/downloads or recorded by an armed release, an earlier retained one included, and
  site/_redirects, whose generated alias block's structure is judged in every state (a symlinked, non-UTF-8 or
  malformed one, that is two begin or two end markers, unpaired markers or an end before its begin, and one holding
  a carriage return, a NUL byte or another control character but tab and LF, is exit 2; a missing site/_redirects,
  or one with no generated block, passes this structure check). Before VERSION's own record carries its plugin
  archives, and only when newest_hosted_release names a release whose record carries at least one plugin archive
  (recorded_plugins not empty), the block's rules must be that release's 302 aliases compared as sorted lists (rule
  order is not judged, but a repeated rule is an extra rule; a missing block is a finding), else exit 1, redirect_block_problems, and SHA256SUMS must equal the
  render from that release's record, so a deleted or corrupted one is exit 1. When newest_hosted_release is None
  neither is compared; when it names a release whose table records no plugin archive neither is compared either,
  and that state is exit 1 through the hosted marketplace checks below instead (a missing site/marketplace.json, a
  T7 finding, or the T8 finding for that release). Once VERSION's own record carries its plugin archives, the
  hosted marketplace, SHA256SUMS and site/_redirects must equal the render from that record (derived_files; a
  missing one is exit 1 under --check, and the default run refuses a missing site/_redirects, exit 2).
  Before VERSION's own record carries its plugin archives
  (a development tree or the step 1 freeze), --check also applies N4 (hosted_entry_problems) to the hosted
  marketplace once T7 accepts the release it names: the hosted marketplace needs a non-empty string name and lists
  no plugin twice, and each hosted entry needs a plugin name, a version (when
  present) equal to that release, and dependencies (when present) with no range, foreign marketplace or unknown
  plugin (exit 1).
  --check, in every state: an archive on disk that no armed release records (and that is not the current
  release's) is an orphan (exit 1); a recorded archive missing on disk is drift (exit 1); a recorded archive on
  disk whose bytes do not hash to the digest its release records, an earlier retained one included, is drift
  (exit 1, retained_digest_problems); every archive on
  disk or recorded must be in the ownership [checkout] binary list and in check_portability BINARY_ALLOW
  (both read statically: tomllib, and ast without importing the gate) (exit 1); a missing site/marketplace.json is
  a finding (exit 1) once a release records plugin archives or newest_hosted_release is not None, and is not
  judged before that (no T7 runs then); the hosted marketplace on
  disk must name archive sources of its release with the recorded digests, equal to the archive bytes
  (exit 1), and when that release is not VERSION its plugins are the ones its own record carries
  (recorded_plugins, C3'), so a repository marketplace that moved on after the cut is not held against an
  earlier release (a record carrying no plugin archive is a T8 finding); until VERSION's own record carries its
  plugin archives the hosted marketplace must name the newest packaging release other than VERSION that has a
  [release.artifacts] table, or the newest that records plugin archives when that is newer (newest_hosted_release:
  a packaging release always records its plugin archives, so one that records none is not skipped; when VERSION's
  own table records some but not all of its plugin archives, that newest is VERSION itself, and in the release
  state the incomplete table is also its own finding, exit 1), so one left at
  or rolled back to an older retained release is a T7 finding (exit 1), as is one that names no single release
  version (these two T7 findings arise only before VERSION's own record carries its plugin archives; after that the
  hosted marketplace is judged against VERSION and byte-compared with the render instead, while the T7 source
  checks of catalog_source_problems, each plugin source an https archive object of the judged release with a
  well-formed digest, run in every state once neither of those two findings holds); a site/marketplace.json that
  lstat shows is
  not a regular file (a symlink, dangling or not, a directory or a FIFO) or that cannot be examined or read is
  exit 2, never read as absent, and so is a plugin archive of its own release that a record carries with a value
  other than sha256 and 64 lowercase hex (check_artifact_checksums R2 refuses the same), and so is a hosted plugin
  entry name present but not a string (malformed input, exit 2, parse_catalog);
  an entry named skills at the root of any plugin other than the skill plugin (skill_dir_problems,
  T15), which --out refuses, is a finding (exit 1); the versioned skill archive name must be one name across
  its producers and RELEASING.md (skill_name_problems, S0): gen_skill.versioned_zip_basename, skill_archive_name
  and the N form of RELEASING.md step 2's four-file sha256sum command (matched whole, the hooks plugin archive
  included, and only inside step 2, which must end at the step 3 marker) must agree at PACKAGING_FIRST_VERSION and
  at a release VERSION, RELEASING.md must not spell a bare placeholder name (aiqt-<old>.zip and the like), and
  its checklist section must name no bare skill zip (aiqt-<x>.zip with x a placeholder, N or a version) (exit 1; an
  unreadable RELEASING.md is exit 2). In the release state --check also rebuilds the archives and renders the marketplace, SHA256SUMS
  and alias block, and byte-compares each (drift, exit 1), and compares the hosted marketplace with the
  repository marketplace outside the sources (exit 1). Between cuts the repository marketplace may move on,
  so that comparison is not made in the development state. Once the release record carries this release's
  plugin archives, --check also applies N3 (packaging change 6, hosted_alignment_problems): every hosted
  entry version, every X.Y.Z segment of an archive URL path and every archive file name must equal VERSION
  (exit 1), so a hosted marketplace left at the previous release fails by name. N3 skips on an X.Y.Z-dev
  VERSION like the other alignment checks, and before the record (the step 1 freeze, when the hosted file
  still names the previous release until step 3's second run renders it).

This tool is not a gen_*.py generator and registers no GENSRC_OUTPUTS: every gen_*.py must declare a
non-empty output list, a declared target missing on disk fails closed, and no release file exists before the
first cut. The release-state files are protected by the recorded digests, which
tools/check_artifact_checksums.py compares on release commits only, and by this tool's --check.

Folder parity (FP, folder_parity_check). The marketplace catalogue installs a plugin from its folder at a pinned
commit, while the download page serves the archive; FP compares the two by the names, bytes and fields below.
--check runs run_check and then FP (check_main); both always run and the exit is the higher of the two. run_check
itself, the default run and --out are unchanged; FP runs under --check and --self-test, and --catalogue (below)
shares its git launcher, index reader and folder rules. Inputs:
VERSION, the repository marketplace, .aiqt/gensrc.json, .gitattributes, git and, at a bare X.Y.Z VERSION at or above
PACKAGING_FIRST_VERSION, each plugin archive, every file as the git index holds it, through one reader
(_fp_index_files) and the parsers the working-tree readers use (_fp_inputs); a file the index does not hold, holds
unmerged or holds at a mode other than 100644 is exit 2 naming it, as is one that does not parse. In all that follows
on FP and --catalogue, a bare X.Y.Z VERSION is one at or above PACKAGING_FIRST_VERSION, and one below it is judged as
a development VERSION is. FP and --catalogue judge the git index and HEAD
and nothing else. What still touches the disk: the check in _fp_commit that the root is the work tree's top level
(os.path.samefile, which looks at the two folders and reads no file), the look at $GIT_DIR/info/attributes
(below), the tools' own code they import and --catalogue's own FILE. A change that is not staged is not seen here.
gen_manifest.py --check compares the working-tree bytes of the files the release manifest lists (the plugin files,
VERSION, the marketplace, .aiqt/gensrc.json and .gitattributes among them) with the manifest there; neither shows
that the working tree equals the index. git runs as
`git --no-replace-objects --literal-pathspecs` with the commit-graph, fsmonitor,
automatic maintenance (gc.auto, gc.autoDetach, maintenance.auto) and protocol pins of the sibling gates, core.attributesFile
at os.devnull, core.ignoreCase pinned on the command line (false, and for the second check-attr call below true), a
bound of FP_GIT_TIMEOUT seconds per call and the environment of
tools/check_release_cut.py
git_environment (imported) plus GIT_GRAFT_FILE at os.devnull, as tools/check_version_monotonicity.py _git_env adds
it; a missing git, a call past its bound or a non-zero git exit is exit 2, but for the one exit by which git show-ref
--exists answers that a ref is not there (_fp_tag_commit). The commit-graph, fsmonitor, automatic maintenance and
protocol pins are not held by a test here: no row of this self-test turns red without them.
  What FP judges is the git index, the tree the next commit records: where the index equals HEAD, as in a fresh
  checkout, that is HEAD. An entry added with intent only (git add -N) at a path FP compares breaks that (the index
  names it, the next tree leaves it out), so it is exit 2: git diff-index --name-status gives another answer for it
  under --ita-invisible-in-index than without. A release commit is checked before it exists (the staged
  tree), so FP does not require the index to equal HEAD; it prints whether they are equal at the paths it compares, naming each (the four inputs,
  each plugin folder, the .gitattributes files that can apply to them and, at a bare X.Y.Z VERSION, each plugin
  archive; _fp_judged_specs) and, when not, the paths that differ (at most _FP_NOTE_PATHS named), and that never
  changes the exit. The exceptions: at a bare X.Y.Z VERSION, when refs/tags/v<VERSION> peeled to a commit names
  HEAD, the release commit already exists, so a whole index that differs from HEAD is exit 2, through the function
  --catalogue uses (_fp_require_index_at_head); a tag that exists and names no commit is exit 2, and so is one that is
  present and cannot be read (an empty file, garbage, a symbolic ref to nothing or the null id in its place); a tag
  that git confirms is missing (_fp_tag_commit) or one naming another commit changes nothing. Git's error output is
  escaped as names are. Every
  path FP prints from the index, an archive or a file is escaped as ascii() escapes it. The work tree's top level
  must be the repository root and
  HEAD must name a commit (else exit 2). For each plugin root P the repository marketplace lists, from `git
  ls-files -s -z -- P/`: an unmerged entry is exit 2; the index must hold a file under P/; every entry is mode
  100644 (an executable file, a symbolic link or a gitlink is a finding named by its kind); every entry is covered
  by a .aiqt/gensrc.json target; every path of the index, plugin folder or not, passes portable_name_problems
  whole, from the repository root (the portable-name rules of the code of the catalogue's folder gate,
  verify_plugin_folder.py step 3: control characters, < > : " | ? * and a backslash, a part ending in a dot or space,
  the reserved device names CON, PRN, AUX, NUL, CONIN$, CONOUT$, COM1-9 and LPT1-9 in any letter case and with any
  extension (not COM0 or LPT0, which no source we follow lists), a collision after NFC, case folding and NFC,
  ancestors included, a file that is also a folder; and a name that is not ASCII, a path that is not UTF-8 among
  them), since a client's file system may take two names for one, such as plugin/AIQT/extra.md beside
  plugin/aiqt, or refuse a name; the index must hold a .gitattributes; and `git check-attr --cached`, which reads
  the .gitattributes files of the index only (nested files and macros of the root file included), gives for every
  entry filter, working-tree-encoding and ident each unspecified or unset, and eol lf (a non-empty
  $GIT_DIR/info/attributes is exit 2, since it changes check-attr's answer and no clone has it). With eol lf a
  checkout writes the blob's bytes whatever text, crlf or a macro such as binary says, and core.autocrlf does not
  apply. check-attr is asked twice, with core.ignoreCase pinned false and pinned true (the pin decides, whatever the
  repository's own key says), and each answer must pass: a fresh clone or init sets core.ignoreCase by itself on a
  file system that does not tell letter case apart, and set true it lets an attribute line in another case match. A
  finding under one of the two alone ends with the words "where core.ignoreCase is" and that value. A path of the
  index that is, after case folding, a .gitattributes that can apply to a plugin file but is not one by its exact
  name (.GitAttributes in the root, PLUGIN/.gitattributes) is a finding even where no other path collides with it:
  such a file system can give it to git as .gitattributes (_fp_case_attribute_files). A .gitattributes in a folder
  above a plugin root that is a symbolic link in the index is a finding.
  FP prints, in every run that gets that far, the one sentence _FP_SCOPE: "FP judges the git index and HEAD only:
  what is not staged is not judged here; gen_manifest.py --check compares the working-tree bytes of the files the
  release manifest lists with the manifest there; neither shows that the working tree equals the index".
  Nothing is written to the repository.
  At a bare X.Y.Z VERSION FP also reads each plugin archive under site/downloads from the git index, through the
  same git calls and the same MAX_READ_BYTES bound as the plugin files (an archive the index does not hold is exit
  2: it must be staged before --check; one held at a mode other than 100644 is exit 2; a zip that cannot be read is
  exit 2), and compares it with the plugin folder of the index: no repeated member, no member absent from the folder
  and no folder file absent from the archive, equal bytes, version needed to extract 10 or 20, general purpose flags
  0, no extra field in a member's central record (one can give the member another name in a program that unpacks
  it; deterministic_zip writes none) and each member's mode (external_attr >> 16) equal to FP_MEMBER_MODE, 0644,
  the mode deterministic_zip writes. An entry at a mode other
  than 100644 is a finding by its mode; a gitlink names no blob, so its bytes are not compared with the archive's,
  while the blobs of a symbolic link and of an executable file are read and compared. And the archive must be, byte
  for byte, the one deterministic_zip makes from the blobs of the folder; that is not compared for a plugin folder
  that holds a gitlink, which is a finding already; where it is compared, a path that is, from the plugin folder,
  longer than the 65535 bytes a zip can name is exit 2. The bytes come from the zipfile of the running Python, so
  another Python release may write other bytes for a right archive. An archive rebuilt in the
  working tree and not staged is not
  judged. A development VERSION builds and reads no archive, so those comparisons do not run there.
  The rest of --check (run_check) reads the working tree: it compares the recorded digests and SHA256SUMS with the
  archives there, and those archives with the plugin files there, while FP compares the archives of the index with
  the folders of the index. The two halves speak of the same archive only where the index equals the working tree,
  as in a fresh checkout.
  What FP does not show: before a commit it proves the staged tree and no commit; a run in a checkout whose index
  equals HEAD, as CI makes for the pull request that lands the release, proves that commit. It does not show that
  the archive is the one the download page serves (the recorded digests judge the served bytes); that every
  client checks out these bytes, since what a client's own core.autocrlf, core.fileMode, core.attributesFile or
  its info/attributes changes is not shown; file systems that do not keep a name or a mode, or that take two names
  for one in ways portable_name_problems does not judge, such as Windows short names (GITATT~1); the length of a
  path, which is not judged but for the bound of a zip above; and
  which of the archive's container properties is wrong (the low 16 bits of external_attr, the extra field of a local
  header, comments, gaps and overlaps between entries, the local header against the central record, data past a
  member's size, the compression method, member order, dates, the creating system), since only the comparison of the
  whole bytes judges them, but for three: in a member FP reads, an overlap of entries, another local name and a
  compression method zipfile does not know are exit 2, since zipfile refuses them (two central records of one name at
  one offset are the repeated member finding).
--catalogue FILE (catalogue_check). A separate mode, absent from --check and every other run: FILE is the drafted
jposluns/plugins marketplace.json, a path the operator names, read as given (not beneath the root handle; a FIFO
with no writer blocks the run). It runs
at a bare X.Y.Z VERSION only (a development VERSION is exit 2). C is the commit the tag refs/tags/v<VERSION> names,
peeled to a commit through FP's git launcher; a missing tag, one that is present and cannot be read, one that does not
resolve to a commit, one whose commit is not HEAD, and an index that differs from HEAD are each exit 2 with its own
text. An absent, unreadable or
non-JSON FILE is exit 2. Each entry whose name is a plugin of the repository marketplace must have the source
{"source": "git-subdir", "url": CATALOGUE_REPO_URL, "path": plugin/<name>, "sha": C}, the skill plugin's entry must
be present, no such entry may repeat, and an entry that is not an object or has no string name is a finding (exit 1
for each). An entry whose name is a plugin of the repository marketplace may hold only the keys of _FP_ENTRY_KEYS
(name, source, description, version, author, homepage, repository, license, keywords, category and tags), and its
version, when given, must be the release version; any other key in it is a finding that names it, and so is a
pluginRoot key under metadata of the catalogue (exit 1 for each). The values of the entry's other keys are not judged,
nor is any other key under metadata or of the catalogue itself but plugins, and nothing is said here about what a
client does with a key. Since the index equals C, each plugin it judges is held at C to the same rules FP uses
(_fp_folder_problems): its root, and each folder above it, is a folder that holds a file, and every entry in it is
at mode 100644; a failure is a finding (exit 1) led by "FPC at the release commit". Whichever entries
the catalogue lists, every path of the index passes portable_name_problems as in FP, each failure a finding with
the same lead. --catalogue does not judge the attributes of a plugin file, a .gitattributes in other letters or one
above a plugin root that is a symbolic link, the
.aiqt/gensrc.json coverage or an archive; FP, which --check runs, judges each of them in the same git index. FILE's
path is printed escaped as names are. An entry of another name whose source url is CATALOGUE_REPO_URL (case, trailing
slashes and .git aside) or whose source path is the path of a plugin root of the repository (any leading ./ and
trailing slashes aside) is a finding that names which of the two. The path is judged without the url, so an entry of
another project at such a path is a finding too. An entry that matches neither is not seen, even where it points
here: another spelling of the url, a github source that names the repository with repo, a path with a doubled slash
inside it, a .. part or a leading slash, and a source that is not an object.
The catalogue is shared with other plugins: an entry with another name and neither is printed
by name as not judged, and a plugin of this repository other than the skill plugin that has no entry is printed as not judged
(not a failure). The pass line names the plugins it judged and claims nothing for the others.

Not implemented here (stated, not guessed), and this is the one place each residue is stated:
  - The git index mode check on members that the plan's 1.2 lists is built by FP under --check (a tracked mode
    other than 100644 is a finding there). The default run and --out still read the working tree, not the git
    index, and still pack every member at 0644 without judging its tracked mode.
  - Any claude CLI validation or install test (plan section 4, U1 to U7, undocumented and left to change 5).

  build_plugin_release.py                  write the release files for the current release (release state only)
  build_plugin_release.py --check          verify the release files and folder parity (exit 1 on drift)
  build_plugin_release.py --out DIR        build every plugin archive, marketplace.json and SHA256SUMS into a new
                                           directory DIR at the plugins' own version (any state; pre-cut checks)
  build_plugin_release.py --catalogue FILE judge the drafted catalogue entries against the release tag
  build_plugin_release.py --self-test      temp-root fixtures; an unavailable temp directory is a NOT RUN failure

Exit convention: 0 clean or NOT APPLICABLE, 1 drift or a finding, 2 fail-closed (unreadable or malformed
input, a refused member, a refused identity or dependency, a refused overwrite).
"""
import sys

if tuple(sys.version_info[:2]) < (3, 14):
    import os
    try:
        sys.stderr.write(
            "error: build_plugin_release.py requires Python 3.14 or newer; this is Python %d.%d.%d (%s). "
            "Nothing was run (cannot evaluate).\n"
            % (tuple(sys.version_info[:3]) + (sys.executable or "unknown interpreter",)))
        sys.stderr.flush()
    except BaseException:
        pass
    os._exit(2)

import ast
import errno
import io
import json
import os
import re
import stat
import struct
import zipfile
import zlib
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

# The errors of two decompressors zipfile may call (_fp_archive_problems). Python can be built without either module:
# zipfile then loads all the same and refuses a member of that method with a RuntimeError, which stands in here.
try:
    from lzma import LZMAError
except ImportError:
    LZMAError = RuntimeError
try:
    from compression.zstd import ZstdError
except ImportError:
    ZstdError = RuntimeError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _gen_common import repo_root, load_toml  # noqa: E402

# The shared names, versions, confined reads, strict JSON, repository-marketplace model, [bridge] parser and
# release-record parser (split plan component A) come from tools/_plugin_release_model.py; nothing here redefines
# them. The reads this tool makes through its own handles (collect_members, bridge_declaration, working_manifest,
# read_catalog_bytes and the write set's _existing_bytes) hold to the same MAX_READ_BYTES bound (_read_bounded,
# or fstat for the descriptor load_toml reads). CHANGELOG_PARTS and REPO_MARKETPLACE_PARTS are not used here: tools/gen_skill.py reads them through this
# module (build_plugin_release.CHANGELOG_PARTS), so they stay importable from it. Nor are site_origin, VERSION_PARTS,
# _PLAIN_VERSION_RE and _TREE_VERSION_RE: tools/selftest_plugin_release_contract.py reads them through this module
# (its names and grammar rows), so they stay importable from it too.
from _plugin_release_model import (  # noqa: E402
    PACKAGING_FIRST_VERSION, SITE_ORIGIN, DOWNLOADS_PARTS, CATALOG_PARTS, SUMS_PARTS, REDIRECTS_PARTS,
    REPO_MARKETPLACE_PARTS, CHANGELOG_PARTS, VERSION_PARTS, SKILL_PLUGIN_NAME, SKILL_LATEST_NAME, _SEMVER, ARCHIVE_RE,
    _PLAIN_VERSION_RE, _TREE_VERSION_RE, _PLUGIN_NAME_RE, _DIGEST_RE, BuildError, site_origin, archive_name,
    latest_name, skill_archive_name, archive_rel, archive_url, version_tuple, sha256_hex, _O_CLOEXEC, _O_DIRECTORY,
    _O_NOFOLLOW, _FILE_FLAGS, _component_problem, _open_dir,
    _open_beneath, _read_confined, _open_toml_confined, _read_bytes, release_state, load_repo_marketplace,
    parse_tree_version, release_of,
    name_problem, strict_json, parse_repo_marketplace, plugin_roots, parse_bridge, ROLE_SKILL, ROLE_ENFORCEMENT,
    bridge_reserved, load_releases, parse_releases, parse_archive, recorded_plugins, recorded_archives,
    MAX_READ_BYTES, _close_fd_propagating, _close_fd_yielding,
)

GENSRC_PARTS = (".aiqt", "gensrc.json")
OWNERSHIP_PARTS = (".aiqt", "core", "ownership.toml")
PORTABILITY_PARTS = ("tools", "check_portability.py")
RELEASING_PARTS = ("RELEASING.md",)
# The hooks manifest, whose optional [bridge] table declares the bridge plugins (bridge_plugins; gen_hooks
# load_manifest parses the same table through parse_bridge, so there is one parser).
HOOKS_MANIFEST_PARTS = (".aiqt", "core", "hooks", "manifest.toml")
MANIFEST_MEMBER = ".claude-plugin/plugin.json"
# Preflight leg (e): a bridge plugin root holds exactly these entries, judged by lstat (no link is followed).
BRIDGE_ROOT_DIRS = (".claude-plugin",)
BRIDGE_ROOT_FILES = (MANIFEST_MEMBER, "LICENSE", "NOTICE")
CYCLE_MEMBER = "marketplace.json"
ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)
REDIRECT_BEGIN = "# BEGIN plugin latest aliases (generated by tools/build_plugin_release.py; do not edit)"
REDIRECT_END = "# END plugin latest aliases"

_HEX64_RE = re.compile(r"[0-9a-f]{64}", re.ASCII)
# The hooks manifest's [plugin] name as gen_hooks load_manifest accepts it (its ID_RE, ^[a-z][a-z0-9-]*$): a bridge
# declaration names its enforcement plugin by that name, so the builder accepts no wider form than the generator.
# Each bridge plugin name the declaration lists is held to the same form here (parse_bridge alone also takes a
# leading digit), as gen_hooks _check_bridge holds it.
_HOOKS_PLUGIN_NAME_RE = re.compile(r"[a-z][a-z0-9-]*", re.ASCII)
# gen_hooks' RESERVED_NAME_PREFIXES (the fleet distribution standard, section 1): its load_manifest refuses a [plugin]
# name, and its _check_bridge a bridge plugin name, starting with one, so the builder refuses both too. The self-test
# pins this tuple to gen_hooks' own (read statically, never imported here).
RESERVED_NAME_PREFIXES = ("claude-", "anthropic-", "anthropics-", "cc-plugin-")
# The hooks manifest's top-level keys as gen_hooks load_manifest accepts them; any other key is exit 2 here too, so a
# misspelled table (such as [bridges]) is never read as "no [bridge] table". The self-test pins it to gen_hooks.
HOOKS_MANIFEST_KEYS = frozenset({"plugin", "hook", "skill-plugin", "marketplace", "bridge"})


# The documented skill archive name: RELEASING.md step 2's four-file sha256sum command names it first, in its N
# form (N the release version), before the instruction file and the two plugin archives. The whole command is
# matched, ending at the hooks plugin archive and then a backtick, whitespace or the end of the text, and only
# inside step 2 (_DOC_STEP2_START up to _DOC_STEP2_END), so a command that drops the hooks archive, or one
# elsewhere in the document, is no match. A step 2 with no _DOC_STEP2_END after it (the step 3 marker absent,
# reworded or indented) is a finding of its own, never searched on to the end of the text.
_DOC_SKILL_ARCHIVE_RE = re.compile(
    r"sha256sum\s+site/downloads/(\S+)\s+site/downloads/aiqt-instructions\.md\s+site/downloads/aiqt-plugin-N\.zip"
    r"\s+site/downloads/aiqt-hooks-plugin-N\.zip(?=`|\s|$)")
_DOC_STEP2_START = "2. Compute."
_DOC_STEP2_END = "\n3. Record."
# The placeholder spellings of the bare skill zip name, a finding anywhere in RELEASING.md: the producers write
# aiqt-skill-<V>.zip for every skill version, so the bare aiqt-<placeholder>.zip names no file they write. A name
# right after a letter, a digit, _, . or - is part of a longer name (other-aiqt-<old>.zip) and is not read.
_DOC_BARE_SKILL_PLACEHOLDER_RE = re.compile(r"(?<![A-Za-z0-9_.-])aiqt-<(?:skill version|old|new)>\.zip")
# The checklists that run with each cut: from the version bump checklist up to the next checklist that is not about
# the skill or plugin archives. Inside it every bare skill zip name is a finding: aiqt- followed directly by a
# placeholder (<V>, <old>), N or a version in the VERSION shape, X.Y.Z or X.Y.Z-dev (aiqt-1.1.1.zip), and not
# right after a letter, a digit, _, . or - (other-aiqt-1.1.1.zip is part of a longer name; aiqt-2026-notes.zip
# names no version). By its shape the pattern does not match the plugin archives (aiqt-plugin-N.zip,
# aiqt-hooks-plugin-N.zip), the aliases (aiqt-latest.zip, aiqt-skill.zip, aiqt-skill-latest.zip) or any
# aiqt-skill-<x>.zip. A placeholder is 1 to 40 characters other than >, a backtick or a line end (so it may hold a
# space or a slash); a version is digits and dots (and -dev). Neither crosses a line end, so a name broken across a
# line is not read (stated in skill_name_problems).
_DOC_CHECKLIST_START = "Version bump checklist."
_DOC_CHECKLIST_END = "OPF declaration checklist"
_DOC_BARE_SKILL_NAME_RE = re.compile(
    r"(?<![A-Za-z0-9_.-])aiqt-(<[^>`\n]{1,40}>|N|[0-9]+\.[0-9]+\.[0-9]+(?:-dev)?)\.zip")


def skill_name_problems(root, versions):
    """S0: the versioned skill archive name the producers spell must be the one RELEASING.md documents. For each
    version in `versions` (each at or above PACKAGING_FIRST_VERSION), gen_skill.versioned_zip_basename (which
    names the zip gen_skill.py writes), skill_archive_name (SHA256SUMS, the skill alias line and, through it,
    check_artifact_checksums) and the N form of RELEASING.md step 2's four-file sha256sum command must give one
    name. A RELEASING.md without that command is a finding too, and so is one whose step 2 has no step 3 marker
    (_DOC_STEP2_END) after it to end it, one that spells a bare placeholder
    name anywhere (aiqt-<skill version>.zip, aiqt-<old>.zip or aiqt-<new>.zip), one without the checklist section
    (_DOC_CHECKLIST_START up to _DOC_CHECKLIST_END), and one whose checklist section names any bare skill zip
    (_DOC_BARE_SKILL_NAME_RE: aiqt-<placeholder>.zip, aiqt-N.zip or aiqt-<version>.zip, the version X.Y.Z or
    X.Y.Z-dev). Step 2's command is the first match of _DOC_SKILL_ARCHIVE_RE inside step 2 (_DOC_STEP2_START up
    to _DOC_STEP2_END), matched whole up to its fourth file argument aiqt-hooks-plugin-N.zip, and only its first
    file argument (the skill archive) is compared with the producers.
    Residue, not judged: no aiqt-skill-<x>.zip anywhere in the text is judged, whatever x is (a stale
    aiqt-skill-1.0.9.zip in the checklist passes; only the step 2 name is compared with the producers); an
    earlier text inside step 2 matching the command shadows the real one, whose bare name then goes unread; a
    name broken across a line or split by a backtick; a
    case variant of the prefix (AIQT-); a bare name right after a letter, a digit, _, . or - (other-aiqt-1.1.1.zip);
    a bare name whose part after aiqt- is no placeholder, N or version (aiqt-X.Y.Z.zip, aiqt-v1.1.1.zip,
    aiqt-1.1.zip); and a bare name outside the checklist section other than the three placeholders. The patterns
    have no right boundary, so a longer name such as aiqt-1.1.1.zipx is read as aiqt-1.1.1.zip. An unreadable or
    non-UTF-8 RELEASING.md is a BuildError (exit 2)."""
    import gen_skill  # noqa: PLC0415  lazy, as in the self-test: gen_skill is the producer judged here
    raw = _read_bytes(root, RELEASING_PARTS, "the release protocol")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise BuildError("RELEASING.md is not UTF-8")
    findings = []
    step2 = text.find(_DOC_STEP2_START)
    step2_end = text.find(_DOC_STEP2_END, step2 + 1) if step2 != -1 else -1
    unbounded = step2 != -1 and step2_end == -1
    if unbounded:
        # Step 2 has no end without the step 3 marker at a line start (absent, reworded or indented): the search
        # never runs on to the end of the text, where a command in step 3 or later would pass as step 2's.
        findings.append("S0 RELEASING.md has {!r} but no step 3 marker {!r} at a line start after it, so step 2's "
                        "end cannot be found and its four-file sha256sum command cannot be judged".format(
                            _DOC_STEP2_START, _DOC_STEP2_END.lstrip("\n")))
    m = _DOC_SKILL_ARCHIVE_RE.search(text, step2, step2_end) if step2 != -1 and not unbounded else None
    template = m.group(1).strip("`") if m is not None else None
    if not unbounded and (template is None or template.count("N") != 1):
        findings.append("S0 RELEASING.md step 2 gives no four-file sha256sum command naming the skill archive as "
                        "site/downloads/<name with N>, then the instruction file and the aiqt and aiqt-hooks plugin "
                        "archives, so the documented skill archive name cannot be compared")
        template = None
    bare_names = set(_DOC_BARE_SKILL_PLACEHOLDER_RE.findall(text))
    start = text.find(_DOC_CHECKLIST_START)
    end = text.find(_DOC_CHECKLIST_END, start + 1) if start != -1 else -1
    if start == -1 or end == -1:
        findings.append("S0 RELEASING.md has no checklist section from {!r} to {!r}, so the skill zip names the cut "
                        "uses cannot be judged".format(_DOC_CHECKLIST_START, _DOC_CHECKLIST_END))
    else:
        for m in _DOC_BARE_SKILL_NAME_RE.finditer(text, start, end):
            bare_names.add(m.group(0))
    for bare in sorted(bare_names):
        findings.append("S0 RELEASING.md spells the bare skill zip name {} where the checklist needs {}".format(
            bare, skill_archive_name("<V>")))
    for v in versions:
        names = {"gen_skill.versioned_zip_basename": gen_skill.versioned_zip_basename(v),
                 "skill_archive_name": skill_archive_name(v)}
        if template is not None:
            names["RELEASING.md step 2"] = template.replace("N", v)
        if len(set(names.values())) != 1:
            findings.append("S0 the skill archive name for {} disagrees: {}".format(
                v, ", ".join("{} gives {}".format(k, n) for k, n in sorted(names.items()))))
    return findings


def source_problem(source):
    """Why a gensrc registry source string does not name a path inside the repository, or None: one trailing / marks
    a directory source; the rest must be non-empty and pass name_problem (ASCII, no backslash or colon, no leading
    /, no empty, `.` or `..` component)."""
    body = source[:-1] if source.endswith("/") else source
    if not body:
        return "is empty"
    return name_problem(body)


# The registry entry kinds tools/gen_gensrc.py writes (its KINDS); the self-test pins the two together.
GENSRC_KINDS = frozenset({"file", "tree", "block"})


def load_gensrc(root):
    """The generated entries of .aiqt/gensrc.json, validated: the one reader gensrc_coverage and
    hooks_manifest_required share, so every run that reads the registry judges it whole. BuildError (exit 2), never a
    pass: an unreadable registry (read beneath directory handles, _read_confined: a symlink at any component
    included); one that is not UTF-8 JSON or nests too deeply to parse (RecursionError); generated not an array of
    objects; an entry whose kind is not one of GENSRC_KINDS; an entry of any kind (block included) whose target is not
    a non-empty string naming a path inside the repository (source_problem); a tree target not ending with / or a file
    or block target ending with /; NaN or Infinity (strict_json); and an entry whose sources is present
    but not an array of strings, or names a path outside the repository or holds a control character
    (source_problem)."""
    return parse_gensrc(_read_bytes(root, GENSRC_PARTS, "the gensrc registry"))


def parse_gensrc(raw):
    """load_gensrc on the bytes of .aiqt/gensrc.json, wherever they were read."""
    try:
        entries = strict_json(raw.decode("utf-8"))["generated"]
        if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
            raise TypeError("generated is not an array of objects")
        for e in entries:
            if not isinstance(e.get("kind"), str):
                raise TypeError("an entry has no string kind (target {!r})".format(e.get("target")))
            if e["kind"] not in GENSRC_KINDS:
                raise TypeError("an entry has kind {!r}, not one of {} (target {!r})".format(
                    e["kind"], ", ".join(sorted(GENSRC_KINDS)), e.get("target")))
            # A block entry's target is judged as a file or tree target is, although only
            # file and tree targets feed the coverage; a malformed registry is exit 2 whatever the kind.
            if not isinstance(e.get("target"), str) or not e["target"]:
                raise TypeError("a {} entry has no non-empty string target".format(e["kind"]))
            problem = source_problem(e["target"])
            if problem is not None:
                raise TypeError("target {!r} {}; a target names a path inside the repository".format(
                    e["target"], problem))
            # A tree target ends with / (is_covered reads only such a prefix) and a file or
            # block target does not, so neither is accepted and then silently ignored by the coverage.
            if (e["kind"] == "tree") != e["target"].endswith("/"):
                raise TypeError("a {} entry has target {!r}; a tree target ends with / and a file or block target "
                                "does not".format(e["kind"], e["target"]))
            if "sources" not in e:
                continue
            sources = e["sources"]
            if not isinstance(sources, list) or not all(isinstance(s, str) for s in sources):
                raise TypeError("the sources of target {!r} is not an array of strings".format(e.get("target")))
            for s in sources:
                problem = source_problem(s)
                if problem is not None:
                    raise TypeError("source {!r} of target {!r} {}; a source names a path inside the "
                                    "repository".format(s, e.get("target"), problem))
    except (UnicodeDecodeError, ValueError, KeyError, TypeError, RecursionError) as exc:
        raise BuildError("the gensrc registry is malformed: {}".format(exc))
    return entries


def gensrc_coverage(root):
    """(file targets, tree prefixes) of .aiqt/gensrc.json (load_gensrc): what counts as a generated, owned file."""
    return coverage_of(load_gensrc(root))


def coverage_of(entries):
    """gensrc_coverage on the entries of load_gensrc or parse_gensrc."""
    files = {e["target"] for e in entries if e["kind"] == "file"}
    trees = tuple(e["target"] for e in entries if e["kind"] == "tree")
    return files, trees


def is_covered(repo_rel, coverage):
    files, trees = coverage
    return repo_rel in files or any(t.endswith("/") and repo_rel.startswith(t) for t in trees)


# --- the member walk and the archive -------------------------------------------------------------------

def member_problem(repo_rel, rel, st, coverage):
    """T4: why an entry may not be an archive member, or None."""
    if stat.S_ISLNK(st.st_mode):
        return "is a symlink"
    if not stat.S_ISREG(st.st_mode):
        return "is not a regular file"
    if st.st_nlink != 1:
        return "is a hard link (st_nlink {})".format(st.st_nlink)
    problem = name_problem(rel)
    if problem:
        return problem
    if not is_covered(repo_rel, coverage):
        return "is covered by no .aiqt/gensrc.json target (a stray)"
    return None


def cycle_problem(rel):
    """T9: a member named marketplace.json would let an archive hold a hash of itself."""
    if rel.split("/")[-1] == CYCLE_MEMBER:
        return "is named {} (digest cycle guard)".format(CYCLE_MEMBER)
    return None


def _read_bounded(fh, shown):
    """The bytes of the open regular file fh, held to the confined-read bound of tools/_plugin_release_model.py
    (MAX_READ_BYTES, by a read that stops one byte past it, so a file that grows after its fstat is refused too). A
    larger file is OSError (EFBIG), which each caller turns into its own exit 2 (BuildError) or, in the write set,
    into a refusal and a rollback, so no read through this tool's own handles takes more than _read_confined
    accepts."""
    data = fh.read(MAX_READ_BYTES + 1)
    if len(data) > MAX_READ_BYTES:
        raise OSError(errno.EFBIG, "it is larger than {} bytes (MAX_READ_BYTES)".format(MAX_READ_BYTES), str(shown))
    return data


def collect_members(root, plugin_rel, coverage):
    """{member name: bytes} for every regular file under root/plugin_rel. Raises BuildError (exit 2). The walk runs
    beneath directory handles: the plugin root is opened component by component (_open_dir, so a linked or
    non-directory component is refused), each entry is judged by fstatat without following it (member_problem), each
    subdirectory is opened with O_DIRECTORY and O_NOFOLLOW beneath its parent's handle, and each file with O_NOFOLLOW
    and O_NONBLOCK beneath its directory's handle, refused unless fstat shows a regular file."""
    try:
        bfd = _open_dir(root, tuple(plugin_rel.split("/")))
    except BuildError as exc:
        raise BuildError("plugin root {} cannot be read: {}".format(plugin_rel, exc))
    if bfd is None:
        raise BuildError("plugin root {} cannot be read: it is missing".format(plugin_rel))
    members = {}
    dir_flags = os.O_RDONLY | _O_DIRECTORY | _O_NOFOLLOW | _O_CLOEXEC

    def walk(dfd, prefix):
        for name in sorted(os.listdir(dfd)):
            rel = prefix + name
            repo_rel = plugin_rel + "/" + rel
            st = os.stat(name, dir_fd=dfd, follow_symlinks=False)
            if stat.S_ISDIR(st.st_mode):
                sub = os.open(name, dir_flags, dir_fd=dfd)
                try:
                    walk(sub, rel + "/")
                finally:
                    os.close(sub)
                continue
            problem = member_problem(repo_rel, rel, st, coverage) or cycle_problem(rel)
            if problem:
                raise BuildError("{} {}; refused, nothing written".format(repo_rel, problem))
            fd = os.open(name, _FILE_FLAGS, dir_fd=dfd)
            with os.fdopen(fd, "rb") as fh:
                if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
                    raise BuildError("{} changed type after its lstat (not a regular file when opened); "
                                     "refused, nothing written".format(repo_rel))
                members[rel] = _read_bounded(fh, repo_rel)

    try:
        walk(bfd, "")
    except OSError as exc:
        raise BuildError("cannot read plugin root {}: {}".format(plugin_rel, exc))
    finally:
        os.close(bfd)
    if MANIFEST_MEMBER not in members:
        raise BuildError("plugin root {} has no {}".format(plugin_rel, MANIFEST_MEMBER))
    return members


def deterministic_zip(members):
    """The archive for members ({name: bytes}): sorted names, fixed date, STORED, unix, 0644, no
    directory entries, no extra field, no comment."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name in sorted(members):
            info = zipfile.ZipInfo(name, date_time=ZIP_EPOCH)
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o644 << 16
            zf.writestr(info, members[name])
    return buf.getvalue()


def build_archive(root, plugin_rel, coverage):
    return deterministic_zip(collect_members(root, plugin_rel, coverage))


def manifest_from_archive(blob, plugin):
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as zf:
            data = strict_json(zf.read(MANIFEST_MEMBER).decode("utf-8"))
    except (zipfile.BadZipFile, KeyError, UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise BuildError("plugin {}: {} cannot be read from the built archive: {}".format(
            plugin, MANIFEST_MEMBER, exc))
    if not isinstance(data, dict):
        raise BuildError("plugin {}: {} is not an object".format(plugin, MANIFEST_MEMBER))
    return data


def identity_problems(manifest, entry, plugin_rel, version):
    """T5: name and version agreement, read from inside the archive."""
    out = []
    name = entry["name"]
    if manifest.get("name") != name or plugin_rel.split("/")[-1] != name:
        out.append("plugin {}: archive plugin.json name {!r} and directory {!r} must both equal the "
                   "marketplace entry name".format(name, manifest.get("name"), plugin_rel.split("/")[-1]))
    if manifest.get("version") != version:
        out.append("plugin {}: archive plugin.json version {!r} is not the release version {} (a plugin.json "
                   "with no version satisfies no constraint)".format(name, manifest.get("version"), version))
    if "version" in entry and entry["version"] != version:
        out.append("plugin {}: marketplace entry version {!r} is not the release version {}".format(
            name, entry["version"], version))
    return out


def dependency_problems(manifest, plugin, mp_name, plugin_names, version):
    """T6: each dependency names another plugin of this marketplace, pinned to nothing but <V>. The
    dependencies key is judged by presence, as its object keys are, so an explicit JSON null
    is "not an array" (refused) instead of being read as an absent key. A plugin named by
    two entries (in any of the three forms) is refused, so a repeat never passes, and preflight leg (c) can no longer
    be met by the skill plugin named twice when the [plugin] name is the skill plugin."""
    if "dependencies" not in manifest:
        return []
    deps = manifest["dependencies"]
    if not isinstance(deps, list):
        return ["plugin {}: dependencies is not an array".format(plugin)]
    out = []
    seen = set()
    for dep in deps:
        name, market, want = None, None, None
        has_market = has_want = False
        if isinstance(dep, str):
            name, sep, market = dep.partition("@")
            if sep and not market:
                # A trailing @ names an empty marketplace; it is not the bare "<name>" form.
                out.append("plugin {}: dependency {!r} names an empty marketplace after @".format(plugin, dep))
                continue
            market = market if sep else None
            has_market = bool(sep)
        elif isinstance(dep, dict) and set(dep) <= {"name", "marketplace", "version"}:
            name, market, want = dep.get("name"), dep.get("marketplace"), dep.get("version")
            # A key that is present is judged whatever its value, so an explicit JSON null
            # marketplace or version is refused instead of being read as an absent key.
            has_market, has_want = "marketplace" in dep, "version" in dep
        else:
            out.append("plugin {}: dependency {!r} has an unknown shape".format(plugin, dep))
            continue
        if isinstance(name, str) and name in seen:
            out.append("plugin {}: dependency {!r} names plugin {!r} more than once".format(plugin, dep, name))
        if isinstance(name, str):
            seen.add(name)
        if name not in plugin_names or name == plugin:
            out.append("plugin {}: dependency {!r} names no other plugin of marketplace {}".format(
                plugin, dep, mp_name))
        if has_market and market != mp_name:
            out.append("plugin {}: dependency {!r} names marketplace {!r}, which escapes the release pin".format(
                plugin, dep, market))
        if has_want and (version is None or want != version):
            out.append("plugin {}: dependency {!r} carries version {!r}; only absent or exactly {} is accepted "
                       "until the range grammar is settled (U4)".format(plugin, dep, want, version))
    return out


def skill_member_problems(blob, plugin):
    """T15: only SKILL_PLUGIN_NAME carries the chat skill. Any other plugin's archive (the hooks plugin's) with a
    member under skills/ is a problem: that plugin declares a dependency on the skill plugin instead, and plugin
    skills are namespaced, so a second copy would load the skill twice. Read from the built archive."""
    if plugin == SKILL_PLUGIN_NAME:
        return []
    try:
        with zipfile.ZipFile(io.BytesIO(blob)) as zf:
            names = zf.namelist()
    except zipfile.BadZipFile as exc:
        return ["plugin {}: the built archive cannot be read: {}".format(plugin, exc)]
    held = sorted(n for n in names if n.split("/")[0] == "skills")
    if not held:
        return []
    return ["plugin {}: the archive carries {} under skills/ ({}); only the skill plugin {} carries the chat skill, "
            "and a second copy would load it twice; remove plugin/{}/skills/".format(
                plugin, len(held), ", ".join(held), SKILL_PLUGIN_NAME, plugin)]


def skill_dir_problems(root, mp):
    """T15 on the working tree, for --check in every state: any entry named skills (a directory, a file or a
    symlink) at the root of a plugin other than SKILL_PLUGIN_NAME is a problem, as it is to --out, which
    refuses it as a stray or, where a gensrc target covers it, as a skills/ member of the built archive. A
    development tree builds no archive under --check, so this is the check that sees it there."""
    out = []
    for name, rel in plugin_roots(mp):
        if name == SKILL_PLUGIN_NAME:
            continue
        path = root / rel / "skills"
        try:
            os.lstat(path)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as exc:
            out.append("T15 plugin {}: {}/skills cannot be examined ({})".format(name, rel, exc))
            continue
        out.append("T15 plugin {}: {}/skills exists; only the skill plugin {} carries the chat skill, and a second "
                   "copy would load it twice; remove {}/skills".format(name, rel, SKILL_PLUGIN_NAME, rel))
    return out


def hooks_manifest_required(root):
    """True when the gensrc registry (.aiqt/gensrc.json) names the hooks manifest as a source of a generated file:
    the tree authors its hooks from that manifest, so the preflight needs it and its absence is never read as "no
    [bridge] table". A source names it when it equals the manifest path or is a directory source (ending in /) above
    it; an entry with no sources key names nothing. An unreadable or malformed registry (load_gensrc: an entry's
    sources that is present but not an array of repository-relative path strings included) is BuildError (exit 2):
    whether the manifest is needed cannot then be told, so the caller fails closed."""
    rel = "/".join(HOOKS_MANIFEST_PARTS)
    return any(s == rel or (s.endswith("/") and rel.startswith(s))
               for e in load_gensrc(root) for s in e.get("sources", ()))


def bridge_declaration(root):
    """(bridge plugins, enforcement plugin name) from the hooks manifest: the [bridge] table's plugins (parse_bridge,
    sorted) and the [plugin] name, the enforcement plugin each bridge plugin depends on (preflight legs (c) and
    (d)). ((), None) when the table is absent, or when lstat shows no hooks manifest and the gensrc registry names
    none as a source (hooks_manifest_required: a fixture or adopter tree that authors no hooks). Fail-closed
    (BuildError, exit 2), never read as "no bridge declared": a manifest the registry names that is missing; an
    entry there that lstat shows is not a regular file (a symlink, dangling or not, a directory or a FIFO); a file
    that changed type before it was opened (O_NOFOLLOW and O_NONBLOCK, then fstat); a directory above it (.aiqt,
    .aiqt/core, .aiqt/core/hooks) that lstat shows is not a directory (a symlink or a file), so no link above the
    manifest is followed; an unreadable or malformed manifest or table; a top-level key outside HOOKS_MANIFEST_KEYS;
    a declared table with no [plugin] name of gen_hooks' form ([a-z][a-z0-9-]*), or with a bridge plugin name not of
    that form; and a [plugin] or bridge plugin name starting with one of RESERVED_NAME_PREFIXES. The gensrc registry
    is read and judged first on every run (hooks_manifest_required, load_gensrc), whether or not the hooks manifest
    exists, so an unreadable or malformed registry is exit 2 on a development tree too. The root itself is not
    judged."""
    path = root.joinpath(*HOOKS_MANIFEST_PARTS)
    rel = "/".join(HOOKS_MANIFEST_PARTS)
    required = hooks_manifest_required(root)
    missing = False
    for depth in range(1, len(HOOKS_MANIFEST_PARTS)):
        parent = root.joinpath(*HOOKS_MANIFEST_PARTS[:depth])
        try:
            pst = os.lstat(parent)
        except FileNotFoundError:
            missing = True
            break
        except OSError as exc:
            raise BuildError("{} cannot be examined: {}".format("/".join(HOOKS_MANIFEST_PARTS[:depth]), exc))
        if not stat.S_ISDIR(pst.st_mode):
            raise BuildError("{} is not a directory (a symlink or a file); the preflight reads the hooks manifest only "
                             "through real directories, never through a link".format(
                                 "/".join(HOOKS_MANIFEST_PARTS[:depth])))
    st = None
    if not missing:
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            missing = True
        except OSError as exc:
            raise BuildError("{} cannot be examined: {}".format(rel, exc))
    if missing:
        if required:
            raise BuildError("{} is missing, but .aiqt/gensrc.json names it as a source, so this tree authors its "
                             "hooks from it and the preflight needs it; a missing hooks manifest is never read as "
                             "no [bridge] table".format(rel))
        return (), None
    if not stat.S_ISREG(st.st_mode):
        raise BuildError("{} is not a regular file (a symlink, dangling or not, a directory or a FIFO); the preflight "
                         "reads the hooks manifest only as a regular file, never through a link".format(rel))
    try:
        fd = _open_beneath(root, HOOKS_MANIFEST_PARTS)
    except (BuildError, OSError) as exc:
        raise BuildError("cannot read {}: {}".format(rel, exc))
    try:
        fst = os.fstat(fd)
        regular = stat.S_ISREG(fst.st_mode)
    except OSError as exc:
        _close_fd_yielding(fd)                    # P1, #378: a close error never replaces the OSError handled here
        raise BuildError("cannot read {}: {}".format(rel, exc))
    except BaseException:
        _close_fd_yielding(fd)                    # P1, #378: closed once, and the exception in flight propagates
        raise
    if not regular:
        _close_fd_propagating(fd)
        raise BuildError("{} changed type after its lstat (not a regular file when opened)".format(rel))
    if fst.st_size > MAX_READ_BYTES:
        # The confined-read bound, judged by fstat since load_toml reads the descriptor itself (as
        # _open_toml_confined does).
        _close_fd_propagating(fd)
        raise BuildError("cannot read {}: it is larger than {} bytes (MAX_READ_BYTES)".format(rel, MAX_READ_BYTES))
    try:
        # load_toml opens the descriptor (open() takes an int) and closes it when it is done.
        data = load_toml(fd)
    except OSError as exc:
        raise BuildError("cannot read {}: {}".format(rel, exc))
    except ValueError as exc:
        raise BuildError("{} is not valid TOML: {}".format(rel, exc))
    extra = set(data) - HOOKS_MANIFEST_KEYS
    if extra:
        raise BuildError("{}: unknown top-level key(s): {}; gen_hooks load_manifest refuses them, and a misspelled "
                         "table is never read as no [bridge] table".format(rel, ", ".join(sorted(extra))))
    if "bridge" not in data:
        return (), None
    try:
        bridges = parse_bridge(data["bridge"], bridge_reserved(data))
    except BuildError as exc:
        raise BuildError("{}: {}".format(rel, exc))
    plugin = data.get("plugin")
    enforcement = plugin.get("name") if isinstance(plugin, dict) else None
    if not isinstance(enforcement, str) or _HOOKS_PLUGIN_NAME_RE.fullmatch(enforcement) is None:
        raise BuildError("{}: a [bridge] table needs a [plugin] name of the form [a-z][a-z0-9-]* (gen_hooks' own), the "
                         "enforcement plugin a bridge plugin depends on (got {!r})".format(rel, enforcement))
    for name in bridges:
        if _HOOKS_PLUGIN_NAME_RE.fullmatch(name) is None:
            raise BuildError("{}: [bridge] plugins entry {!r} is not of the form [a-z][a-z0-9-]* (gen_hooks' own "
                             "plugin name form)".format(rel, name))
    for role, name in [("[plugin]", enforcement)] + [("[bridge] plugins entry", n) for n in bridges]:
        prefix = next((p for p in RESERVED_NAME_PREFIXES if name.startswith(p)), None)
        if prefix is not None:
            raise BuildError("{}: {} name {!r} must not start with {!r} (a reserved prefix gen_hooks refuses)".format(
                rel, role, name, prefix))
    return bridges, enforcement


def bridge_plugins(root):
    """The bridge plugins the hooks manifest's [bridge] table declares (bridge_declaration), sorted; () when the
    table is absent, or when the tree has no hooks manifest. No plugin is filtered by it: every marketplace plugin
    is archived, the bridge included (Q17 A); the declaration only selects the roots the preflight judges."""
    return bridge_declaration(root)[0]


def _lstat_tree(base):
    """{path relative to base: lstat result} of every entry under the directory base; a directory is descended
    only when lstat shows a directory, so no link is followed."""
    found = {}
    pending = [""]
    while pending:
        sub = pending.pop()
        here = base / sub if sub else base
        for name in sorted(os.listdir(here)):
            rel = sub + "/" + name if sub else name
            st = os.lstat(here / name)
            found[rel] = st
            if stat.S_ISDIR(st.st_mode):
                pending.append(rel)
    return found


def _opens_regular(root, parts):
    """True when root/parts opens beneath directory handles (_open_beneath: O_NOFOLLOW and O_NONBLOCK, so no link at
    any component is followed and no FIFO blocks) and fstat shows a regular file; False when it changed type since its
    lstat. An open or fstat that fails, a missing file and a linked component are BuildError (exit 2): an unreadable
    file is never read as present and fine."""
    path = root.joinpath(*parts)
    try:
        fd = _open_beneath(root, parts)
    except (BuildError, OSError) as exc:
        raise BuildError("cannot read {}: {}".format(path, exc))
    try:
        return stat.S_ISREG(os.fstat(fd).st_mode)
    except OSError as exc:
        raise BuildError("cannot read {}: {}".format(path, exc))
    finally:
        os.close(fd)


def bridge_root_problems(root, name, rel):
    """Preflight leg (e) for one bridge plugin: its root holds exactly .claude-plugin/plugin.json, LICENSE and
    NOTICE (BRIDGE_ROOT_FILES) under the one directory .claude-plugin; any other entry is a stray, and a missing
    one, a non-regular one by lstat, a hard link (st_nlink other than 1, which the member walk refuses) and one that
    fstat does not show as a regular file once opened is named. A root that is absent is named; a root or file that
    cannot be examined, walked or opened is BuildError (exit 2), never a pass."""
    where = "preflight (e) bridge plugin {}".format(name)
    try:
        bst = os.lstat(root / rel)
    except FileNotFoundError:
        return ["{}: plugin root {} is missing".format(where, rel)]
    except OSError as exc:
        raise BuildError("{}: plugin root {} cannot be examined ({})".format(where, rel, exc))
    if not stat.S_ISDIR(bst.st_mode):
        return ["{}: plugin root {} is not a directory (or is a symlink)".format(where, rel)]
    try:
        found = _lstat_tree(root / rel)
    except OSError as exc:
        raise BuildError("{}: plugin root {} cannot be walked ({})".format(where, rel, exc))
    rule = "a bridge plugin root holds exactly {}".format(", ".join(BRIDGE_ROOT_FILES))
    out = []
    for entry in sorted(found):
        mode = found[entry].st_mode
        if entry in BRIDGE_ROOT_DIRS:
            if not stat.S_ISDIR(mode):
                out.append("{}: {}/{} is not a directory (or is a symlink); {}".format(where, rel, entry, rule))
        elif entry in BRIDGE_ROOT_FILES:
            if not stat.S_ISREG(mode):
                out.append("{}: {}/{} is not a regular file (or is a symlink); {}".format(where, rel, entry, rule))
            elif found[entry].st_nlink != 1:
                out.append("{}: {}/{} is a hard link (st_nlink {}); {}".format(
                    where, rel, entry, found[entry].st_nlink, rule))
            elif not _opens_regular(root, tuple(rel.split("/")) + tuple(entry.split("/"))):
                out.append("{}: {}/{} changed type after its lstat (not a regular file when opened); {}".format(
                    where, rel, entry, rule))
        else:
            out.append("{}: {}/{} is a stray; {}".format(where, rel, entry, rule))
    for entry in BRIDGE_ROOT_FILES:
        if entry not in found:
            out.append("{}: {}/{} is missing; {}".format(where, rel, entry, rule))
    return out


def working_manifest(root, rel):
    """The plugin.json of the plugin root rel as the working tree holds it (never an archive), or None when the plugin
    root, its .claude-plugin directory or a regular plugin.json is missing (fstatat without following; leg (e) names
    that for a bridge root); a plugin.json that is a symlink is BuildError (exit 2). The directories are opened beneath directory handles (_open_dir), so a symlink at the
    plugin root, at .claude-plugin or above is BuildError (exit 2), never followed out of the repository; plugin.json
    is opened beneath the .claude-plugin handle with O_NOFOLLOW and O_NONBLOCK and refused when fstat does not show a
    regular file. Unreadable, not UTF-8 JSON (or nested too deeply to parse) or not an object is BuildError (exit 2)."""
    shown = "{}/{}".format(rel, MANIFEST_MEMBER)
    parts = tuple(rel.split("/")) + tuple(MANIFEST_MEMBER.split("/"))
    try:
        dfd = _open_dir(root, parts[:-1])
    except BuildError as exc:
        raise BuildError("{} cannot be examined: {}".format(shown, exc))
    if dfd is None:
        return None
    try:
        try:
            st = os.stat(parts[-1], dir_fd=dfd, follow_symlinks=False)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise BuildError("{} cannot be examined: {}".format(shown, exc))
        if stat.S_ISLNK(st.st_mode):
            # A symlinked plugin.json is exit 2, as --out refuses it (T4), never a missing
            # file (exit 1).
            raise BuildError("{} is a symlink; a plugin.json is never read through a link".format(shown))
        if not stat.S_ISREG(st.st_mode):
            return None
        try:
            fd = os.open(parts[-1], _FILE_FLAGS, dir_fd=dfd)
            with os.fdopen(fd, "rb") as fh:
                if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
                    raise BuildError("{} changed type after its lstat (not a regular file when opened)".format(shown))
                raw = _read_bounded(fh, shown)
        except OSError as exc:
            raise BuildError("{} cannot be read: {}".format(shown, exc))
    finally:
        os.close(dfd)
    try:
        data = strict_json(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise BuildError("{} is not UTF-8 JSON: {}".format(shown, exc))
    if not isinstance(data, dict):
        raise BuildError("{} is not an object".format(shown))
    return data


def _dependency_names(deps):
    """The plugin names a dependencies value names, sorted by repr (None for a shape with no name), or None when
    deps is present and not an array; leg (c) compares them as a multiset, so a repeat is a difference."""
    if deps is None:
        return []
    if not isinstance(deps, list):
        return None
    names = []
    for dep in deps:
        if isinstance(dep, str):
            names.append(dep.partition("@")[0])
        elif isinstance(dep, dict):
            names.append(dep.get("name"))
        else:
            names.append(None)
    return sorted(names, key=repr)


def bridge_manifest_problems(root, mp, name, rel, version, enforcement, basis="the release version"):
    """Preflight legs (a) to (d) for one bridge plugin listed at rel, read from its working-tree plugin.json (never
    from an archive): (a) the plugin.json name equals the marketplace entry name and the directory name; (b)
    dependency_problems against every marketplace plugin, with version (the release version, or in a development
    tree the build version preflight_problems passes, basis naming which; None when that cannot be told, so every
    pinned dependency is then a finding); (c) the dependencies are exactly the enforcement plugin and the skill
    plugin; (d) the version equals the enforcement plugin's working-tree plugin.json version, and version when that
    is not None. A missing or non-regular plugin.json gives nothing here (leg (e) names it)."""
    manifest = working_manifest(root, rel)
    if manifest is None:
        return []
    roots = dict(plugin_roots(mp))
    out = []
    directory = rel.split("/")[-1]
    if manifest.get("name") != name or directory != name:
        out.append("preflight (a) bridge plugin {}: plugin.json name {!r} and directory {!r} must both equal the "
                   "marketplace entry name".format(name, manifest.get("name"), directory))
    have = manifest.get("version")
    # Leg (b)'s <V>: the release version, or in a development tree the build version (preflight_problems: the first
    # marketplace plugin's plugin.json version, which --out reads and builds every plugin at, held to X.Y.Z), so an
    # exact-version dependency object an honest shim carries is judged against what --out and the cut use; never the
    # shim's own unchecked version, which would let a range or a non-X.Y.Z pin agree with itself.
    out += ["preflight (b) bridge " + p for p in dependency_problems(manifest, name, mp["name"], list(roots), version)]
    want = sorted([enforcement, SKILL_PLUGIN_NAME], key=repr)
    got = _dependency_names(manifest.get("dependencies"))
    if got != want:
        out.append("preflight (c) bridge plugin {}: dependencies name {}; a bridge plugin depends on exactly the "
                   "enforcement plugin {} and the skill plugin {}".format(
                       name, "a non-array value" if got is None else got, enforcement, SKILL_PLUGIN_NAME))
    if not isinstance(have, str):
        out.append("preflight (d) bridge plugin {}: plugin.json version {!r} is not a string (a plugin.json with no "
                   "version satisfies no constraint)".format(name, have))
    else:
        ent_rel = roots.get(enforcement)
        ent = working_manifest(root, ent_rel) if ent_rel is not None else None
        if ent_rel is None:
            out.append("preflight (d) bridge plugin {}: the repository marketplace lists no enforcement plugin {} to "
                       "compare its version with".format(name, enforcement))
        elif ent is None:
            out.append("preflight (d) bridge plugin {}: the enforcement plugin's {}/{} is missing or not a regular "
                       "file, so its version cannot be compared".format(name, ent_rel, MANIFEST_MEMBER))
        elif have != ent.get("version"):
            out.append("preflight (d) bridge plugin {}: plugin.json version {!r} is not the enforcement plugin {} "
                       "version {!r}".format(name, have, enforcement, ent.get("version")))
        if version is not None and have != version:
            out.append("preflight (d) bridge plugin {}: plugin.json version {!r} is not {} {}".format(
                name, have, basis, version))
    return out


def build_version(root, mp):
    """(version, problem) for a development tree: the working-tree plugin.json version of the first plugin the
    repository marketplace lists, the version run_out reads and builds every plugin at. problem names a missing or
    non-regular plugin.json, or a version that is not X.Y.Z (version is then None); an unreadable or malformed
    plugin.json is BuildError (exit 2, working_manifest)."""
    first, rel = plugin_roots(mp)[0]
    manifest = working_manifest(root, rel)
    if manifest is None:
        return None, "{}/{} is missing or not a regular file".format(rel, MANIFEST_MEMBER)
    have = manifest.get("version")
    if version_tuple(have) is None:
        return None, "plugin {} plugin.json version {!r} is not X.Y.Z".format(first, have)
    return have, None


def preflight_problems(root, mp, version, bridges, enforcement):
    """The preflight findings for the declared bridge plugins (bridges and enforcement, from bridge_declaration;
    version is the release or build version, None in a development tree): a declared bridge plugin the repository
    marketplace does not list, then legs (a) to (d) (bridge_manifest_problems) and leg (e) (bridge_root_problems)
    on each listed one. With no bridge declared it finds nothing. run_check calls it in every state, a development
    tree included (where no archive is built); run_write and run_out call it before build_archives and refuse
    (exit 2) on a finding."""
    roots = dict(plugin_roots(mp))
    out = []
    basis = "the release version"
    if bridges and version is None:
        # A development tree builds no archive under --check: judge legs (b) and (d) at the build version --out
        # would use (build_version), so --check reports the preflight refusals --out makes; it runs no member walk
        # (T4, T9) and no archive size bound (D11), which --out can still refuse after a clean development check.
        first = plugin_roots(mp)[0][0]
        basis = "the build version (plugin {}'s plugin.json version, which --out builds every plugin at)".format(first)
        version, problem = build_version(root, mp)
        if problem is not None:
            out.append("preflight (b) the development build version cannot be told: {}; --out builds every plugin at "
                       "plugin {}'s plugin.json version, so no bridge pin can be judged against it".format(problem, first))
    for name in bridges:
        if name not in roots:
            out.append("preflight (e) bridge plugin {} is declared in the hooks manifest [bridge] table but the "
                       "repository marketplace lists no such plugin".format(name))
            continue
        out += bridge_manifest_problems(root, mp, name, roots[name], version, enforcement, basis)
        out += bridge_root_problems(root, name, roots[name])
    return out


def dev_build_problems(root, mp, bridges):
    """--check on a development tree, which builds no archive: the identity (T5) and dependency (T6) gates
    build_archives applies, run on every marketplace plugin's working-tree plugin.json (working_manifest, never an
    archive) at the build version (build_version: the version --out reads and builds every plugin at), so --check
    reports --out's identity and dependency refusals (T5, T6) whether or not a [bridge] table is declared: a
    plugin.json version or marketplace entry version other than the build version, and a range or other pin than
    exactly that version; it does not report the member-walk refusals (T4, T9) or the archive size bound (D11),
    which --out can still raise after a clean development check. A build version
    that cannot be told is a finding (preflight_problems already names it when bridges is declared, so it is not
    named twice), and so is a missing or non-regular plugin.json; an unreadable, malformed or symlinked one is
    BuildError (exit 2). When the build version cannot be told, every plugin's plugin.json
    is still opened (working_manifest), so a later plugin's symlinked .claude-plugin or malformed plugin.json stays
    exit 2 instead of hiding behind that one finding, and a later plugin's missing plugin.json is still a finding;
    every T5 and T6 gate is then skipped, the name and directory check and the dependency-shape checks included,
    not only the version-bound ones (preflight_problems still judges the declared bridge plugins). The marketplace
    entry's own dependencies (render_catalog copies them into the hosted marketplace) pass the same T6 gate
    (marketplace_entry_problems)."""
    version, problem = build_version(root, mp)
    out = []
    if problem is not None and not bridges:
        out.append("T5 the development build version cannot be told: {}; --out builds every plugin at plugin {}'s "
                   "plugin.json version".format(problem, plugin_roots(mp)[0][0]))
    names = [n for n, _r in plugin_roots(mp)]
    for index, (entry, (name, rel)) in enumerate(zip(mp["plugins"], plugin_roots(mp))):
        manifest = working_manifest(root, rel)
        if version is None:
            # build_version's problem (plugin 0's plugin.json missing, or its version not X.Y.Z) is named above, or by
            # preflight_problems when bridges is declared; the gates below need the build version.
            if manifest is None and index > 0:
                out.append("T5 plugin {}: {}/{} is missing or not a regular file".format(name, rel, MANIFEST_MEMBER))
            continue
        out += ["T6 (at the build version {}) ".format(version) + p
                for p in marketplace_entry_problems(entry, name, mp, names, version)]
        if manifest is None:
            out.append("T5 plugin {}: {}/{} is missing or not a regular file".format(name, rel, MANIFEST_MEMBER))
            continue
        # identity_problems words its findings for an archive at a release; here the file is the working tree's and
        # the version is the build version.
        for p in identity_problems(manifest, entry, rel, version):
            out.append("T5 " + p.replace("archive plugin.json", "working-tree plugin.json").replace(
                "the release version " + version, "the build version " + version))
        out += ["T6 (at the build version {}) ".format(version) + p
                for p in dependency_problems(manifest, name, mp["name"], names, version)]
    return out


def marketplace_entry_problems(entry, name, mp, names, version):
    """T6 on the repository marketplace entry itself: render_catalog copies
    every field but source into the hosted marketplace, so the entry's own dependencies pass dependency_problems at
    version (no range, no foreign marketplace, no unknown plugin) before any archive or hosted file is written. Each
    problem is worded for the marketplace entry, not the archive plugin.json."""
    return ["marketplace entry " + p for p in dependency_problems(entry, name, mp["name"], names, version)]


def size_problem(rel, data):
    """The refusal for an output of more than MAX_READ_BYTES bytes, or None. Every release file this tool writes is
    read back through a bounded read (--check through _read_confined, a later default run through _existing_bytes),
    and each member is bounded but the archive that combines them is not, so an archive this tool wrote could be one
    that --check and the next run refuse to read (row D11). Each output is judged before anything is written."""
    if len(data) > MAX_READ_BYTES:
        return ("{} would be {} bytes, larger than {} bytes (MAX_READ_BYTES), the bound --check and a later run read "
                "it back with".format(rel, len(data), MAX_READ_BYTES))
    return None


def refuse_oversized(files):
    """BuildError (exit 2) for the first output of files ({name: bytes}) larger than MAX_READ_BYTES (size_problem).
    write_set calls it before opening any directory, and run_out before creating the --out directory, so a size
    refusal leaves nothing behind (row D11)."""
    for rel, data in files.items():
        too_big = size_problem(rel, data)
        if too_big:
            raise BuildError(too_big)


def build_archives(root, mp, version):
    """{plugin name: archive bytes} for every plugin, after the identity, dependency and skill-placement gate
    (exit 2). An archive larger than MAX_READ_BYTES is exit 2 too (size_problem), in every mode that builds one."""
    coverage = gensrc_coverage(root)
    names = [n for n, _r in plugin_roots(mp)]
    out, problems = {}, []
    for entry, (name, rel) in zip(mp["plugins"], plugin_roots(mp)):
        blob = build_archive(root, rel, coverage)
        too_big = size_problem("the archive of plugin {}".format(name), blob)
        if too_big:
            raise BuildError(too_big)
        manifest = manifest_from_archive(blob, name)
        problems += identity_problems(manifest, entry, rel, version)
        problems += dependency_problems(manifest, name, mp["name"], names, version)
        problems += marketplace_entry_problems(entry, name, mp, names, version)
        problems += skill_member_problems(blob, name)
        out[name] = blob
    if problems:
        raise BuildError("; ".join(problems))
    return out


# --- the hosted marketplace, SHA256SUMS and the alias block ------------------------------------------

def render_catalog(mp, version, digests):
    """The hosted marketplace bytes: the repository marketplace with each source replaced by the archive
    source carrying the recorded digest."""
    obj = {}
    for key, value in mp.items():
        if key != "plugins":
            obj[key] = value
            continue
        entries = []
        for entry in value:
            new = {}
            for k, v in entry.items():
                new[k] = {"source": "archive", "url": archive_url(entry["name"], version),
                          "sha256": digests[entry["name"]]} if k == "source" else v
            entries.append(new)
        obj[key] = entries
    # allow_nan=False: a non-finite float is ValueError (exit 2), never written as Infinity.
    return (json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def parse_catalog(raw):
    """The hosted marketplace from its bytes. Raises BuildError (exit 2) when it is not UTF-8 JSON, has no
    plugins array, or has a plugin entry object whose name is present but not a string: a JSON array, object,
    number, boolean or null is no plugin name, and T7, T8 and N3 read the name as a lookup key, in a set and
    in archive names. Every reader of the hosted marketplace (run_check and the self-test) takes it from here,
    so the refusal covers each of them. An entry that is not an object, or has no name, is left to T7 and T8."""
    try:
        obj = strict_json(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise BuildError("the hosted marketplace is not UTF-8 JSON: {}".format(exc))
    if not isinstance(obj, dict) or not isinstance(obj.get("plugins"), list):
        raise BuildError("the hosted marketplace has no plugins array")
    for entry in obj["plugins"]:
        if isinstance(entry, dict) and "name" in entry and not isinstance(entry["name"], str):
            raise BuildError("the hosted marketplace has a plugin entry name that is not a string ({})".format(
                type(entry["name"]).__name__))
    return obj


def catalog_version(catalog):
    """The single release version the hosted marketplace's archive URLs name, or None."""
    found = set()
    for entry in catalog["plugins"]:
        src = entry.get("source") if isinstance(entry, dict) else None
        url = src.get("url") if isinstance(src, dict) else None
        if isinstance(url, str):
            m = ARCHIVE_RE.fullmatch(url.rsplit("/", 1)[-1])
            if m:
                found.add(m.group(2))
    return found.pop() if len(found) == 1 else None


def catalog_source_problems(catalog, version):
    """T7: every plugin source is the archive object for this release, https, with a well-formed digest."""
    out = []
    for entry in catalog["plugins"]:
        name = entry.get("name") if isinstance(entry, dict) else None
        src = entry.get("source") if isinstance(entry, dict) else None
        if not isinstance(src, dict) or set(src) != {"source", "url", "sha256"} or src.get("source") != "archive":
            out.append("T7 hosted plugin {!r}: source {!r} is not an archive source object".format(name, src))
            continue
        if src.get("url") != archive_url(name, version):
            out.append("T7 hosted plugin {!r}: url {!r} is not {}".format(name, src.get("url"),
                                                                          archive_url(name, version)))
        if not isinstance(src.get("sha256"), str) or _HEX64_RE.fullmatch(src["sha256"]) is None:
            out.append("T7 hosted plugin {!r}: sha256 {!r} is not 64 lowercase hex".format(name, src.get("sha256")))
    return out


def catalog_digest_problems(catalog, digests, label):
    """T8: every hosted sha256 equals the digest of the same plugin from `label` (the record, the bytes)."""
    out = []
    names = []
    for entry in catalog["plugins"]:
        name = entry.get("name") if isinstance(entry, dict) else None
        # A non-string name (a list or an object) is never a dict key or set
        # member, so it is a finding here, not a TypeError. A name present but not a string is refused
        # first by parse_catalog (exit 2); a missing name, or an entry that is not an object, reaches here as None.
        if not isinstance(name, str):
            out.append("T8 hosted plugin entry name {!r} is not a string".format(name))
            continue
        names.append(name)
        src = entry.get("source") if isinstance(entry, dict) else None
        got = src.get("sha256") if isinstance(src, dict) else None
        if name not in digests:
            out.append("T8 hosted plugin {!r} has no digest in {}".format(name, label))
        elif got != digests[name]:
            out.append("T8 hosted plugin {!r}: sha256 {!r} differs from {} {}".format(name, got, label,
                                                                                      digests[name]))
    for name in sorted(set(digests) - set(names)):
        out.append("T8 {} names plugin {!r}, which the hosted marketplace lacks".format(label, name))
    return out


def _strip_sources(obj):
    copy = dict(obj)
    copy["plugins"] = [{k: v for k, v in e.items() if k != "source"} if isinstance(e, dict) else e
                       for e in obj.get("plugins", [])]
    return copy


def catalog_shape_problems(catalog, mp):
    """T10: the hosted marketplace equals the repository marketplace outside the sources, in key order."""
    if json.dumps(_strip_sources(catalog)) != json.dumps(_strip_sources(mp)):
        return ["T10 the hosted marketplace differs from the repository marketplace outside the plugin "
                "sources (one marketplace, two routes)"]
    return []


_URL_VERSION_RE = re.compile(r"(?<![0-9.])" + _SEMVER + r"(?![0-9]|\.[0-9])", re.ASCII)


def hosted_alignment_problems(catalog, version):
    """N3 (packaging change 6): in the release state, once the release record carries this release's plugin
    archives, every hosted entry version (when present), every X.Y.Z segment of an archive URL path and every
    archive file name equals the release version, which is VERSION. Catches a hosted marketplace left at the
    previous release. A source that is not an archive object is left to T7."""
    out = []
    fix = ("rerun python3 -I -B tools/build_plugin_release.py, which renders site/marketplace.json from the "
           "repository marketplace and the release record")
    for entry in catalog["plugins"]:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if "version" in entry and entry["version"] != version:
            out.append("N3 hosted plugin {!r}: entry version {!r} is not VERSION {}; {}".format(
                name, entry["version"], version, fix))
        src = entry.get("source")
        url = src.get("url") if isinstance(src, dict) else None
        if not isinstance(url, str):
            continue
        path = url[len(SITE_ORIGIN):] if url.startswith(SITE_ORIGIN + "/") else url
        stale = [m.group(0) for m in _URL_VERSION_RE.finditer(path) if m.group(0) != version]
        if stale:
            out.append("N3 hosted plugin {!r}: url {!r} names version {} in its path, not VERSION {}; {}".format(
                name, url, ", ".join(stale), version, fix))
        base = path.rsplit("/", 1)[-1]
        if base != archive_name(name, version):
            out.append("N3 hosted plugin {!r}: archive name {!r} is not {} for VERSION {}; {}".format(
                name, base, archive_name(name, version), version, fix))
    return out


def hosted_entry_problems(catalog, release):
    """N4: before VERSION's own record carries its plugin archives (a development tree, or the step 1 freeze), when
    the hosted marketplace names one release that --check accepts (T7 passed that far), the hosted marketplace must
    have a non-empty string name and list no plugin twice, and each hosted entry must be an
    object with a plugin name ([a-z0-9][a-z0-9-]*), a version (when present) equal to that release exactly (so a
    non-X.Y.Z version is a finding), and dependencies (when present) that pass dependency_problems at that release
    (no range, no foreign marketplace, no unknown plugin). A finding is exit 1. Once the record carries the plugin
    archives, N3 and T10 judge the hosted entries instead: T10 holds them equal to the repository marketplace
    entries, whose dependencies the build gate judges (marketplace_entry_problems, exit 2)."""
    out = []
    mp_name = catalog.get("name")
    names = [e.get("name") for e in catalog["plugins"] if isinstance(e, dict)]
    # The hosted marketplace needs a non-empty string name, and no plugin is listed twice.
    if not isinstance(mp_name, str) or not mp_name:
        out.append("N4 the hosted marketplace name {!r} is missing or not a non-empty string".format(mp_name))
    strings = [n for n in names if isinstance(n, str)]
    for name in sorted({n for n in strings if strings.count(n) > 1}):
        out.append("N4 hosted plugin {!r} is listed more than once".format(name))
    for entry in catalog["plugins"]:
        if not isinstance(entry, dict):
            out.append("N4 a hosted plugin entry is not an object")
            continue
        name = entry.get("name")
        if not isinstance(name, str) or _PLUGIN_NAME_RE.fullmatch(name) is None:
            out.append("N4 hosted plugin entry name {!r} is missing or malformed".format(name))
        if "version" in entry and entry["version"] != release:
            out.append("N4 hosted plugin {!r}: entry version {!r} is not release {}, the release the hosted "
                       "marketplace names".format(name, entry["version"], release))
        out += ["N4 hosted " + p for p in dependency_problems(entry, name, mp_name, names, release)]
    return out


def render_sums(entries):
    """SHA256SUMS bytes for [(basename, hex)]: sha256sum format, sorted, versioned files only."""
    return "".join("{}  {}\n".format(h, n) for n, h in sorted(entries)).encode("ascii")


def render_redirects(existing, plugins, version):
    """site/_redirects with its generated alias block (one 302 per plugin) removed from where it stood and put at the
    end of the file, every other line kept in its order. A hand-set line after the block (the skill's latest alias,
    which the freeze sets by hand above it, RELEASING.md step 2) therefore renders above it, and --check's byte
    comparison in the release state reports the file out of date (row D9)."""
    lines = existing.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    begins = [i for i, line in enumerate(lines) if line == REDIRECT_BEGIN]
    ends = [i for i, line in enumerate(lines) if line == REDIRECT_END]
    if len(begins) > 1 or len(ends) > 1 or len(begins) != len(ends) or (begins and ends[0] < begins[0]):
        raise BuildError("site/_redirects has a malformed generated alias block")
    if begins:
        del lines[begins[0]:ends[0] + 1]
    block = [REDIRECT_BEGIN] + ["/downloads/{} /downloads/{} 302".format(latest_name(p), archive_name(p, version))
                                for p in plugins] + [REDIRECT_END]
    return "\n".join(lines + block) + "\n"


def redirect_block_problems(existing, plugins, version):
    """Before VERSION's own record carries its plugin archives (a development tree or the
    step 1 freeze), --check holds the generated alias block of site/_redirects to the 302 aliases of the release the
    hosted marketplace must name (newest_hosted_release), with that release's recorded plugins: a missing block, a 301,
    a stale target or an extra rule is a finding (exit 1). Rule order is not judged, since the release-state byte
    comparison renders the repository marketplace's order. existing has passed render_redirects' structure check."""
    lines = existing.split("\n")
    begins = [i for i, line in enumerate(lines) if line == REDIRECT_BEGIN]
    ends = [i for i, line in enumerate(lines) if line == REDIRECT_END]
    if not begins or not ends:
        return ["site/_redirects has no generated alias block, while release {} records plugin archives".format(
            version)]
    rules = lines[begins[0] + 1:ends[0]]
    want = ["/downloads/{} /downloads/{} 302".format(latest_name(p), archive_name(p, version)) for p in plugins]
    if sorted(rules) != sorted(want):
        return ["site/_redirects' generated alias block is not the 302 latest aliases of release {}, the newest "
                "packaging release (a 301, a stale target, or a missing or extra rule)".format(version)]
    return []


# --- the release record and the binary lists ----------------------------------------------------------

def newest_recorded_release(recorded):
    """The newest release version that recorded_archives' map holds a plugin archive of, or None."""
    versions = {rel_version for rel_version, _hx in recorded.values()}
    return max(versions, key=version_tuple, default=None)


def newest_hosted_release(releases, recorded, current):
    """The release the hosted marketplace must name before current's own record carries its plugin archives: the
    newest of newest_recorded_release and every packaging release (at or above the threshold) with a
    [release.artifacts] table other than current (the release being cut, whose record step 3 fills). A packaging
    release always records its plugin archives, so one with a table that records none is not skipped: the hosted
    marketplace must name it and then meets the T8 finding. None when there is neither."""
    first = version_tuple(PACKAGING_FIRST_VERSION)
    versions = {v for v, arts in releases
                if arts is not None and v != current and version_tuple(v) is not None and version_tuple(v) >= first}
    newest = newest_recorded_release(recorded)
    if newest is not None:
        versions.add(newest)
    return max(versions, key=version_tuple, default=None)


def read_catalog_bytes(root):
    """The hosted marketplace's bytes, or None when fstatat beneath the site/ handle shows nothing there (or there is
    no site/). Fail-closed (BuildError, exit 2), never read as absent: an entry that cannot be examined (EACCES,
    ELOOP, a file in place of site/), one that fstatat shows is not a regular file (a symlink, dangling or not, a directory or a FIFO), one that changed type before it
    was opened (O_NOFOLLOW and O_NONBLOCK beneath the site/ handle, then fstat), one that cannot be read, and a site/
    that is not a directory (a symlink, which could lead outside the repository, or a file): site/ is opened with
    O_DIRECTORY and O_NOFOLLOW beneath the root's handle (_open_dir) and the file is opened beneath that handle, so a
    site/ swapped for a link after it was opened is never followed. The entry is classified by fstatat beneath that
    handle without following it, never by a path lstat, so a site/ swapped after the open cannot make the file read
    as absent (row D8); the open beneath the handle is what reads."""
    rel = "/".join(CATALOG_PARTS)
    try:
        dfd = _open_dir(root, CATALOG_PARTS[:-1])
    except BuildError as exc:
        raise BuildError("{}; {} is read only through a real directory, never through a link".format(exc, rel))
    if dfd is None:
        return None
    try:
        try:
            st = os.stat(CATALOG_PARTS[-1], dir_fd=dfd, follow_symlinks=False)
        except FileNotFoundError:
            return None
        except OSError as exc:
            raise BuildError("{} cannot be examined: {}".format(rel, exc))
        if not stat.S_ISREG(st.st_mode):
            raise BuildError("{} is not a regular file (a symlink, dangling or not, a directory or a FIFO); it is never "
                             "read through a link nor read as absent".format(rel))
        try:
            fd = os.open(CATALOG_PARTS[-1], _FILE_FLAGS, dir_fd=dfd)
            with os.fdopen(fd, "rb") as fh:
                if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
                    raise BuildError("{} changed type after its fstatat (not a regular file when opened)".format(rel))
                return _read_bounded(fh, rel)
        except OSError as exc:
            raise BuildError("cannot read {}: {}".format(rel, exc))
    finally:
        os.close(dfd)


def record_digests(releases, version, plugins):
    """{plugin: hex} when the release record for version carries every plugin archive, else None."""
    rec = recorded_archives(releases)
    out = {}
    for p in plugins:
        hit = rec.get(archive_name(p, version))
        if hit is None:
            return None
        out[p] = hit[1]
    return out


def release_downloads(releases, mp):
    """The top-level site/downloads basenames this tool writes for the releases changelog.toml records, by the
    rules run_write and run_check use: the archive of every plugin the repository marketplace lists, at the
    newest [[release]] version when that is at or above PACKAGING_FIRST_VERSION and its record carries no plugin
    archive yet (the release the cut folds in; run_write writes these once VERSION is that plain version, before
    their digests are recorded); every archive an armed release records (recorded_archives: earlier releases'
    archives stay published, and lifecycle_problems requires each on disk); and SHA256SUMS once a release records
    archive digests (derived_files renders it from that record). Once the newest release records its plugin
    archives, its names come from that record alone, so a plugin added to the repository marketplace after the cut
    (development reopened) has no archive admitted, as lifecycle_problems admits none. Empty while no release at or
    above the threshold is recorded (the development state before the first packaging cut, when run_write writes
    nothing). tools/gen_skill.py admits exactly these names beside its own outputs. The rule reads only the release
    record and the repository marketplace (the two inputs gen_skill passes), never VERSION, so its names equal what
    run_write leaves in the development state before the first cut, the freeze, the release state with a complete
    record and the next cut's freeze (row T16), and match what lifecycle_problems admits after the cut (row D7);
    without VERSION it cannot tell two transient states from those, and there the names differ (row D10), each
    with a finding that fails the builder's own --check (exit 1): the freeze with a partial record of VERSION's
    plugin archives, whose record and marketplace have the shape development reopened with an added plugin has,
    where an unrecorded archive run_write wrote is not admitted and SHA256SUMS is admitted though at the first cut
    no run has written it (finding: the record is incomplete); and VERSION still N-dev after the fold made N the newest [[release]]
    (RELEASING.md step 1, before gen_changelog runs), whose record and marketplace equal the freeze's, where N's
    archives are admitted though run_write writes none (finding: T11 names each one on disk an orphan). An exact
    rule needs the tree's VERSION from the caller, a change to tools/gen_skill.py."""
    names = set()
    versions = [version_tuple(v) for v, _arts in releases]
    newest = max((vt for vt in versions if vt is not None), default=None)
    if newest is not None and newest >= version_tuple(PACKAGING_FIRST_VERSION):
        version = ".".join(str(n) for n in newest)
        if not recorded_plugins(releases, version):
            names.update(archive_name(p, version) for p, _r in plugin_roots(mp))
    recorded = recorded_archives(releases)
    names.update(recorded)
    if recorded:
        names.add(SUMS_PARTS[-1])
    return names


def binary_lists(root):
    """(ownership [checkout] binary, check_portability BINARY_ALLOW), both read statically and beneath directory
    handles (a symlink at any component is BuildError, exit 2). A list holding anything but strings is BuildError
    (exit 2), never a crash."""
    try:
        own = load_toml(_open_toml_confined(root, OWNERSHIP_PARTS, "the ownership list"))["checkout"]["binary"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise BuildError("cannot read the ownership [checkout] binary list: {}".format(exc))
    src = _read_bytes(root, PORTABILITY_PARTS, "the portability gate")
    allow = None
    try:
        for node in ast.parse(src).body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "BINARY_ALLOW"
                                                    for t in node.targets):
                allow = ast.literal_eval(node.value)
    except (SyntaxError, ValueError, TypeError, RecursionError, MemoryError) as exc:
        # TypeError: a set literal holding an unhashable element ({[1]}).
        # RecursionError and MemoryError: ast.parse raises MemoryError ("Parser stack
        # overflowed") on a deeply nested expression such as a long run of unary minus signs, and the compiler or
        # literal_eval can raise RecursionError on deep nesting; neither is a ValueError.
        raise BuildError("cannot read BINARY_ALLOW: {}".format(exc))
    if not isinstance(own, list) or not isinstance(allow, (set, frozenset, list, tuple)):
        raise BuildError("the ownership binary list or BINARY_ALLOW is missing or not a literal collection")
    if not all(isinstance(x, str) for x in own) or not all(isinstance(x, str) for x in allow):
        raise BuildError("the ownership binary list or BINARY_ALLOW holds an entry that is not a string")
    return set(own), set(allow)


def list_problems(rels, own, allow):
    """T13: every plugin archive is in both binary lists."""
    out = []
    for rel in sorted(rels):
        if rel not in own:
            out.append("T13 {} is missing from the ownership [checkout] binary list".format(rel))
        if rel not in allow:
            out.append("T13 {} is missing from check_portability BINARY_ALLOW".format(rel))
    return out


def archives_on_disk(root):
    """The plugin archive names listed in site/downloads, opened beneath directory handles (_open_dir): a symlinked or
    non-directory site/ or site/downloads is BuildError (exit 2), never listed through; a missing one is empty."""
    try:
        dfd = _open_dir(root, DOWNLOADS_PARTS)
    except BuildError as exc:
        raise BuildError("cannot list site/downloads: {}".format(exc))
    if dfd is None:
        return set()
    try:
        names = os.listdir(dfd)
    except OSError as exc:
        raise BuildError("cannot list site/downloads: {}".format(exc))
    finally:
        os.close(dfd)
    return {n for n in names if ARCHIVE_RE.fullmatch(n)}


def read_release_file(root, rel):
    """The bytes of the repository-relative release file rel (an archive, the marketplace, SHA256SUMS or
    site/_redirects) read beneath directory handles, or None when it is missing; a symlink at any component, a
    non-regular file and an unreadable one are BuildError (exit 2)."""
    return _read_confined(root, tuple(rel.split("/")), "release file {}".format(rel), missing_ok=True)


def lifecycle_problems(on_disk, recorded, current, plugins):
    """T11: orphans and missing retained archives."""
    out = []
    current_names = {archive_name(p, current) for p in plugins} if current else set()
    for name in sorted(on_disk - set(recorded) - current_names):
        out.append("T11 site/downloads/{} is an orphan: no armed release records it".format(name))
    for name in sorted(set(recorded) - on_disk):
        out.append("T11 site/downloads/{} is recorded by release {} but missing (a pinned catalog would point "
                   "at a dead link)".format(name, recorded[name][0]))
    return out


def retained_digest_problems(held, recorded):
    """T11, in every state: each plugin archive an armed release records (recorded_archives) that is on disk must
    hash to the digest its release records, an earlier retained release's archive included, so one changed byte in
    a published archive is a finding (exit 1) and not only an archive of VERSION or of the hosted release. held is
    {basename: sha256 hex or None}, the digest of the bytes run_check read beneath the handles (None when missing);
    a recorded archive missing on disk is lifecycle_problems' finding, not repeated here."""
    out = []
    for name in sorted(recorded):
        got = held.get(name)
        if got is None:
            continue
        rel_version, want = recorded[name]
        if got != want:
            out.append("T11 site/downloads/{} is recorded by release {} as sha256:{} but its bytes on disk give "
                       "sha256:{}; a released archive is never rewritten".format(name, rel_version, want, got))
    return out


def overwrite_problem(rel, data, recorded_hex):
    """T11: a recorded release's archive is never rewritten with other bytes."""
    if recorded_hex is not None and sha256_hex(data) != recorded_hex:
        return "{} is recorded as sha256:{} but the build gives sha256:{}; a released archive is never " \
               "rewritten".format(rel, recorded_hex, sha256_hex(data))
    return None


def sums_entries(releases, version, plugins, record):
    """The versioned files SHA256SUMS lists: every retained recorded plugin archive, plus the current
    release's versioned skill zip when its record carries one. A recorded skill zip value other than sha256 and 64
    lowercase hex is BuildError (exit 2), as recorded_archives refuses it for a plugin archive: it is never written
    into SHA256SUMS, nor dropped as though not recorded."""
    entries = {name: hx for name, (_v, hx) in recorded_archives(releases).items()}
    for v, arts in releases:
        if v == version and arts:
            skill = "/".join(DOWNLOADS_PARTS + (skill_archive_name(version),))
            if skill not in arts:
                continue
            value = arts[skill]
            d = _DIGEST_RE.fullmatch(value) if isinstance(value, str) else None
            if d is None:
                raise BuildError("release {} records {} as {!r}, not sha256 and 64 lowercase hex".format(
                    version, skill, value))
            entries[skill.rsplit("/", 1)[-1]] = d.group(1)
    for p in plugins:
        entries[archive_name(p, version)] = record[p]
    return sorted(entries.items())


# --- writing ------------------------------------------------------------------------------------------

TMP_SUFFIX = ".tmp-build-plugin-release"


def _replace_beneath(src, dst, dir_fd):
    """Rename src over dst, both names in the directory dir_fd (renameat: neither name is resolved through a link)."""
    os.replace(src, dst, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)


def _restore_beneath(name, data, dir_fd):
    """Write data over the existing file name in the directory dir_fd, opened with O_NOFOLLOW (never through a link)."""
    fd = os.open(name, os.O_WRONLY | os.O_TRUNC | _O_NOFOLLOW | _O_CLOEXEC, dir_fd=dir_fd)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)


# The rename the write set uses, called as (temporary name, name, directory descriptor); a module seam so the
# self-test can inject a rename failure (T11).
_REPLACE = _replace_beneath
# The write that puts a renamed file's earlier bytes back, called as (name, bytes, directory descriptor); a module
# seam so the self-test can inject a restore failure (T11).
_RESTORE = _restore_beneath


class WriteSetError(BuildError):
    """A write_set failure (exit 2). Its message states what the rollback left on disk, so a caller never
    adds "nothing written" to it."""


def _existing_bytes(dfd, name, shown):
    """The bytes of name in the directory dfd before this run, or None when it does not exist. It is opened with
    O_NOFOLLOW and O_NONBLOCK beneath the handle; a symlink there (ELOOP) or an entry that fstat does not show as a
    regular file is an OSError, so the write set refuses it and rolls back instead of reading or writing through it."""
    try:
        fd = os.open(name, _FILE_FLAGS, dir_fd=dfd)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as fh:
        if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
            raise OSError(errno.EINVAL, "is not a regular file; a release file is written only as a regular file",
                          str(shown))
        return _read_bounded(fh, shown)


def write_set(base, files):
    """Write {path relative to the directory base: bytes} as one set, rolling back on an OSError. Every directory
    is opened beneath the handle of the one above it (_open_dir with create, so a missing one is made with mkdir
    beneath its parent's handle), before any temporary is created: a symlinked or non-directory component (site/,
    site/downloads) is BuildError (exit 2) with no temporary written. Phase 1 writes every file to an exclusive
    temporary beside it (O_CREAT, O_EXCL and O_NOFOLLOW beneath the directory handle; a stale temporary is refused,
    never reused or removed) and reads the file's earlier bytes beneath the same handle (_existing_bytes: a symlink
    or non-regular file there is refused); phase 2 renames each into place (renameat beneath the handle, _REPLACE).
    On an OSError the rollback is attempted: the temporaries this call created are removed, and each file already
    renamed is removed when it did not exist before, or else gets its earlier bytes back through _RESTORE, a second
    write beneath the handle (bytes only: the inode, mode and times are the new file's). Then WriteSetError (exit 2)
    is raised. Its message says the rollback completed, or names every file whose restore or removal failed: such a
    file may hold this run's bytes or a truncated copy of its earlier bytes, so the set may be partial. Any other
    exception (an interrupt) skips the rollback. Every descriptor this call opened is closed once, each directory
    descriptor even when an earlier one's close fails (_close_dir_fds): a close error never replaces the exception in
    flight, and after every rename succeeded the first one is WriteSetError saying so. Before any directory is
    opened or made, a file larger than MAX_READ_BYTES (refuse_oversized) is BuildError (exit 2), nothing written."""
    refuse_oversized(files)
    dirs = {}
    try:
        targets = {}
        for rel in files:
            parts = tuple(rel.split("/"))
            problem = _component_problem(parts)
            if problem is not None:
                raise BuildError(problem)
            if parts[:-1] not in dirs:
                dirs[parts[:-1]] = _open_dir(base, parts[:-1], create=True)
            targets[rel] = (dirs[parts[:-1]], parts[-1], base.joinpath(*parts))
        _write_set_phases(files, targets)
    except BaseException:
        _close_dir_fds(dirs.values())             # every one closed; the exception in flight is kept
        raise
    err = _close_dir_fds(dirs.values())
    if err is not None:
        raise WriteSetError("every file was renamed into place, but closing a directory descriptor failed ({}); the "
                            "set on disk is this run's".format(err)) from err


def _close_dir_fds(fds):
    """Close each descriptor in fds exactly once, every one even when a close raises (P1, #378: a close that raises
    has still released its number, so it is never closed again), and return the first close error, or None."""
    first = None
    for fd in fds:
        try:
            os.close(fd)
        except OSError as exc:
            if first is None:
                first = exc
    return first


def _write_set_phases(files, targets):
    """write_set's two phases and rollback over targets ({rel: (directory descriptor, name, shown path)})."""
    made, done, before = [], [], {}
    try:
        for rel, data in files.items():
            dfd, name, shown = targets[rel]
            fd = os.open(name + TMP_SUFFIX, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW | _O_CLOEXEC, 0o666,
                         dir_fd=dfd)
            made.append(rel)
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            before[rel] = _existing_bytes(dfd, name, shown)
        for rel in files:
            dfd, name, _shown = targets[rel]
            _REPLACE(name + TMP_SUFFIX, name, dfd)
            done.append(rel)
    except OSError as exc:
        problems = []
        for rel in done:
            dfd, name, path = targets[rel]
            if before[rel] is None:
                try:
                    os.unlink(name, dir_fd=dfd)
                except OSError as undo:
                    problems.append("{} could not be removed ({}); it holds this run's bytes".format(path, undo))
            else:
                try:
                    _RESTORE(name, before[rel], dfd)
                except OSError as undo:
                    problems.append("{} could not be restored ({}); it may hold this run's bytes or a truncated "
                                    "copy of its earlier bytes".format(path, undo))
        for rel in made:
            dfd, name, path = targets[rel]
            try:
                os.unlink(name + TMP_SUFFIX, dir_fd=dfd)
            except FileNotFoundError:
                pass
            except OSError as undo:
                problems.append("{} could not be removed ({}); remove it before a rerun".format(
                    str(path) + TMP_SUFFIX, undo))
        if problems:
            raise WriteSetError("write failed ({}); rollback incomplete, so the set on disk may be partial: "
                                "{}".format(exc, "; ".join(problems)))
        if not done:
            raise WriteSetError("write failed ({}) before any file was renamed into place; every temporary "
                                "this run created is removed, nothing written".format(exc))
        raise WriteSetError("write failed ({}) after {} file(s) were renamed into place; rolled back: each "
                            "was removed (new) or rewritten with its earlier bytes, and every temporary this "
                            "run created is removed".format(exc, len(done)))


def failure_text(exc):
    """The stderr line for a refused run: a write-set error states what its rollback left, so only another
    BuildError is reported as nothing written."""
    if isinstance(exc, WriteSetError):
        return "error: {}; fail-closed".format(exc)
    return "error: {}; fail-closed, nothing written".format(exc)


def _printable(text):
    """text with every character UTF-8 cannot encode (a surrogateescape byte of a non-UTF-8 POSIX name) written as a
    backslash escape, so printing it on a strict UTF-8 stdout never raises UnicodeEncodeError."""
    return text.encode("utf-8", "backslashreplace").decode("utf-8")


def redirects_text(root):
    """The text of site/_redirects ("" when it is missing; run_write refuses a missing one before it renders the
    derived files, so only --check reads a missing one as empty), read beneath directory handles: a symlinked, non-regular
    or unreadable one, and one that is not UTF-8, is BuildError (exit 2). So is one holding
    a carriage return, a NUL byte or another control character but tab and LF. render_redirects splits on LF only,
    so a CRLF marker line never matched the generated block's markers: the default run appended a second block after
    the stale one, and --check judged the stale CRLF block as no block."""
    raw = read_release_file(root, "/".join(REDIRECTS_PARTS))
    try:
        text = raw.decode("utf-8") if raw is not None else ""
    except ValueError as exc:
        raise BuildError("cannot read site/_redirects: {}".format(exc))
    bad = _REDIRECTS_CONTROL_RE.search(text)
    if bad is not None:
        raise BuildError("site/_redirects holds the control character {!r} at offset {} (a carriage return, a NUL "
                         "byte or another control character but tab and LF); only LF line ends are read".format(
                             bad.group(0), bad.start()))
    return text


# Every C0 control character but tab and LF, and DEL.
_REDIRECTS_CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


def derived_files(root, mp, version, releases, record):
    """{repo-relative path: bytes} of the marketplace, SHA256SUMS and the alias block for version."""
    plugins = [n for n, _r in plugin_roots(mp)]
    existing = redirects_text(root)
    return {
        "/".join(CATALOG_PARTS): render_catalog(mp, version, record),
        "/".join(SUMS_PARTS): render_sums(sums_entries(releases, version, plugins, record)),
        "/".join(REDIRECTS_PARTS): render_redirects(existing, plugins, version).encode("utf-8"),
    }


def run_write(root):
    try:
        version = release_state(root)
        if version is None:
            print("plugin-release: NOT APPLICABLE (development tree or a pack version below {}): nothing "
                  "written".format(PACKAGING_FIRST_VERSION))
            return 0
        mp = load_repo_marketplace(root)
        plugins = [n for n, _r in plugin_roots(mp)]
        releases = load_releases(root)
        preflight = preflight_problems(root, mp, version, *bridge_declaration(root))
        if preflight:
            raise BuildError("; ".join(preflight))
        archives = build_archives(root, mp, version)
        recorded = recorded_archives(releases)
        problems = []
        for p in plugins:
            hit = recorded.get(archive_name(p, version))
            problem = overwrite_problem(archive_rel(p, version), archives[p], hit[1] if hit else None)
            if problem:
                problems.append(problem)
        if problems:
            raise BuildError("; ".join(problems))
        record = record_digests(releases, version, plugins)
        if record and read_release_file(root, "/".join(REDIRECTS_PARTS)) is None:
            # derived_files keeps every rule outside the generated block from the existing file, so writing one
            # in place of a missing file would silently drop those rules (such as the skill's latest alias).
            raise BuildError("site/_redirects is missing; the default run renders it from its existing rules plus "
                             "the generated alias block, so it cannot write it without them; restore it and rerun")
        derived = derived_files(root, mp, version, releases, record) if record else {}
        files = {archive_rel(p, version): archives[p] for p in plugins}
        files.update(derived)
        write_set(root, files)
    except BuildError as exc:
        print(failure_text(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        # A backstop: an os call given a path with a NUL byte raises ValueError. name_problem refuses a NUL in every
        # manifest path first, so this is never the expected route; it keeps the run fail-closed (exit 2). An OSError
        # that reaches here (a failing directory close in _open_dir propagates as itself) is exit 2 too, as run_check
        # reports it, never an uncaught traceback.
        print("error: {}; fail-closed".format(exc), file=sys.stderr)
        return 2
    if record:
        print("plugin-release: wrote release {}: {} archive(s), the hosted marketplace, SHA256SUMS and the "
              "latest aliases".format(version, len(plugins)))
    else:
        print("plugin-release: wrote release {}: {} archive(s); record their digests in changelog.toml "
              "[release.artifacts] (RELEASING.md step 3), then rerun to write the hosted marketplace, "
              "SHA256SUMS and the latest aliases".format(version, len(plugins)))
    return 0


def run_check(root):
    findings = []
    try:
        version = release_state(root)
        mp = load_repo_marketplace(root)
        plugins = [n for n, _r in plugin_roots(mp)]
        releases = load_releases(root)
        recorded = recorded_archives(releases)
        on_disk = archives_on_disk(root)
        # SHA256SUMS is opened beneath the handles in every state, so a symlinked or
        # non-regular retained one is exit 2 on a development tree and in the step 1 freeze too (its bytes are compared
        # below: with VERSION's render once the record carries its plugin archives, and before that with
        # the render of newest_hosted_release's record).
        read_release_file(root, "/".join(SUMS_PARTS))
        # Every plugin archive listed on disk or recorded by any armed release is opened
        # beneath the handles too, so an earlier retained archive replaced by a symlink (dangling or not), a directory
        # or a FIFO is exit 2 in every state, not only the archives of VERSION and of the hosted release.
        # site/_redirects is read in every state as well and its generated alias block judged (render_redirects
        # refuses a malformed one), so a symlinked, non-UTF-8 or malformed one is exit 2 on a development tree and in
        # the step 1 freeze. Each archive is hashed as it is read and only its digest is kept, so at most one archive
        # read from site/downloads is held at a time, not the whole release history: every recorded archive on disk is
        # judged against the digest its release records (retained_digest_problems), an earlier retained one included,
        # and the release-state build comparison and the hosted marketplace's archive digests below reuse these, so
        # each archive listed or recorded is read once. In the release state VERSION's archives are also built in
        # memory below, every plugin's at once (build_archives).
        held = {}
        for name in sorted(on_disk | set(recorded)):
            data = read_release_file(root, "/".join(DOWNLOADS_PARTS + (name,)))
            held[name] = None if data is None else sha256_hex(data)
            del data
        render_redirects(redirects_text(root), plugins, version or PACKAGING_FIRST_VERSION)
        findings += lifecycle_problems(on_disk, recorded, version, plugins)
        findings += retained_digest_problems(held, recorded)
        findings += skill_dir_problems(root, mp)
        # The preflight runs in every state, before the version branch, so a development tree (which builds no
        # archive under --check) is judged too.
        bridges, enforcement = bridge_declaration(root)
        findings += preflight_problems(root, mp, version, bridges, enforcement)
        if version is None:
            # No archive is built below, so the identity and dependency gates run on the working tree (T5, T6).
            findings += dev_build_problems(root, mp, bridges)
        findings += skill_name_problems(root, sorted({PACKAGING_FIRST_VERSION} | ({version} if version else set()),
                                                     key=version_tuple))
        own, allow = binary_lists(root)
        findings += list_problems({"site/downloads/" + n for n in on_disk | set(recorded)}, own, allow)
        record = None
        if version is not None:
            # VERSION's archives are built in memory, every plugin's at once, and each is compared by digest with the
            # bytes on disk: an archive hashed above (held) is not read again; one that is neither listed nor
            # recorded is read here, and is then missing (None) or refused.
            archives = build_archives(root, mp, version)
            for p in plugins:
                rel = archive_rel(p, version)
                name = archive_name(p, version)
                if name in held:
                    disk = held[name]
                else:
                    data = read_release_file(root, rel)
                    disk = None if data is None else sha256_hex(data)
                    del data
                if disk != sha256_hex(archives[p]):
                    findings.append("{} is {} the build; run tools/build_plugin_release.py".format(
                        rel, "missing from" if disk is None else "out of date with"))
            record = record_digests(releases, version, plugins)
            missing = [p for p in plugins if archive_name(p, version) not in recorded]
            if missing and recorded_plugins(releases, version):
                # A partial record of VERSION's own plugin archives: newest_hosted_release then names VERSION
                # (newest_recorded_release), so the checks below judge the hosted files against an incomplete
                # record; this finding names the incomplete table itself.
                findings.append("release {} records a plugin archive but not one for every plugin of the repository "
                                "marketplace (missing: {}); its [release.artifacts] table must record every plugin "
                                "archive of the release".format(version, ", ".join(missing)))
            if record:
                for rel, data in derived_files(root, mp, version, releases, record).items():
                    disk = read_release_file(root, rel)
                    if disk != data:
                        findings.append("{} is {} the render from the release record".format(
                            rel, "missing from" if disk is None else "out of date with"))
        if not record:
            # The alias block's rules are judged before VERSION's record too.
            hosted = newest_hosted_release(releases, recorded, version)
            hosted_plugins = recorded_plugins(releases, hosted) if hosted is not None else ()
            if hosted_plugins:
                findings += redirect_block_problems(redirects_text(root), hosted_plugins, hosted)
                # So is SHA256SUMS, byte for byte against the render from that release's
                # record, so a deleted, corrupted or stale one is a finding on a development tree and in the freeze.
                want_sums = render_sums(sums_entries(releases, hosted, hosted_plugins,
                                                     record_digests(releases, hosted, hosted_plugins)))
                disk = read_release_file(root, "/".join(SUMS_PARTS))
                if disk != want_sums:
                    findings.append("{} is {} the render from the record of release {}, the newest packaging "
                                    "release".format("/".join(SUMS_PARTS),
                                                     "missing from" if disk is None else "out of date with", hosted))
        catalog_raw = read_catalog_bytes(root)
        if catalog_raw is not None:
            catalog = parse_catalog(catalog_raw)
            cv = version if record else catalog_version(catalog)
            # Before this release's record (the development state, or the step 1 freeze) the hosted catalogue must
            # name the newest packaging release (newest_hosted_release): one left at, or rolled back to, an older
            # retained release would otherwise be judged against that release's own record and pass.
            newest = newest_hosted_release(releases, recorded, version)
            if cv is None:
                findings.append("T7 the hosted marketplace names no single release version")
            elif not record and newest is not None and cv != newest:
                findings.append("T7 the hosted marketplace names release {}, not {}, the newest packaging release "
                                "(newest_hosted_release; a stale or rolled-back hosted marketplace)".format(cv, newest))
            else:
                findings += catalog_source_problems(catalog, cv)
                # C3': a hosted catalogue of another release than VERSION (the development state, or a freeze
                # before its record) is judged against the plugin set that release recorded, since the
                # repository marketplace may have moved on since that cut.
                cat_plugins = plugins if cv == version else recorded_plugins(releases, cv)
                rec = record_digests(releases, cv, cat_plugins) if cat_plugins else None
                if not cat_plugins:
                    findings.append("T8 release {} records no plugin archive".format(cv))
                elif rec is None:
                    findings.append("T8 release {} records no digest for every plugin archive".format(cv))
                else:
                    findings += catalog_digest_problems(catalog, rec, "the release record")
                disk = {}
                for p in cat_plugins:
                    # Every archive listed in site/downloads or recorded was hashed above (held); one that is neither
                    # is read here, and is then missing (None) or refused.
                    name = archive_name(p, cv)
                    if name in held:
                        digest = held[name]
                    else:
                        data = read_release_file(root, archive_rel(p, cv))
                        digest = None if data is None else sha256_hex(data)
                    if digest is not None:
                        disk[p] = digest
                findings += catalog_digest_problems(catalog, disk, "the archive bytes")
                if record:
                    findings += catalog_shape_problems(catalog, mp)
                else:
                    findings += hosted_entry_problems(catalog, cv)
            if record:
                findings += hosted_alignment_problems(catalog, version)
        elif recorded or newest_hosted_release(releases, recorded, version) is not None:
            findings.append("site/marketplace.json is missing while a release records plugin archives (or a "
                            "packaging release other than VERSION has a [release.artifacts] table)")
    except (BuildError, OSError, ValueError) as exc:
        # ValueError is a backstop for an os call given a path with a NUL byte; name_problem refuses a NUL in every
        # manifest path first.
        print("error: {}; fail-closed".format(exc), file=sys.stderr)
        return 2
    if findings:
        print("FAIL: {} plugin-release finding(s)".format(len(findings)))
        for f in findings:
            # A finding can name an entry listed from disk (a bridge-root stray), which
            # may carry surrogateescape characters; _printable keeps a strict UTF-8 stdout from raising.
            print(_printable("  " + f))
        return 1
    print("PASS: plugin release files hold ({})".format(
        "release {}".format(version) if version
        else "development state: retained release files and the working tree; no archive built"))
    return 0


# --- FP: folder parity (the plugin folders of the git index against the archives) ----------------------------

# The git launcher's program name (a self-test seam: FPB sets it to a missing program to show git absent is exit 2).
FP_GIT = "git"
# The bound on each FP git call, in seconds: tools/check_release_cut.py TIMEOUT (30), the bound its own git reads use;
# FP's calls read one index, one tree comparison and the plugin blobs, well inside it on this repository.
FP_GIT_TIMEOUT = 30
GITATTRIBUTES_PARTS = (".gitattributes",)
# The repository the marketplace catalogue entry must name for each plugin it lists from this repository (the
# pinned-folder model: url, path plugin/<name>, sha C).
CATALOGUE_REPO_URL = "https://github.com/jposluns/guardrails.git"
FP_VERSION_NEEDED = frozenset({10, 20})
# The member mode deterministic_zip writes (external_attr >> 16); a tree entry's mode stays 100644.
FP_MEMBER_MODE = 0o644
FP_ATTRS = ("filter", "working-tree-encoding", "eol", "ident")
# The only keys an entry that --catalogue judges may hold.
_FP_ENTRY_KEYS = ("name", "source", "description", "version", "author", "homepage", "repository", "license", "keywords",
                  "category", "tags")
# The kind of an index entry, by its mode.
_FP_KINDS = {"100644": "a regular file", "100755": "an executable file", "120000": "a symbolic link",
             "160000": "a gitlink (submodule)"}
# At most this many paths are named in each FP note.
_FP_NOTE_PATHS = 10
# The one sentence on what FP does not judge, printed with every FP run that gets as far as its notes.
_FP_SCOPE = ("FP judges the git index and HEAD only: what is not staged is not judged here; gen_manifest.py --check "
             "compares the working-tree bytes of the files the release manifest lists with the manifest there; "
             "neither shows that the working tree equals the index")
_FP_BAD_CHARS = frozenset('<>:"|?*\\')
_FP_RESERVED = frozenset(["CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"]
                         + ["COM{}".format(i) for i in range(1, 10)] + ["LPT{}".format(i) for i in range(1, 10)])


def _fp_git_env():
    """The environment of every git launch FP makes: tools/check_release_cut.py git_environment() (imported, the
    one definition: every inherited GIT_ variable dropped, system and global config and the system attributes file
    off, HOME and XDG_CONFIG_HOME at os.devnull, replace objects and lazy fetches off), plus GIT_GRAFT_FILE at
    os.devnull, as tools/check_version_monotonicity.py _git_env adds it."""
    from check_release_cut import git_environment  # noqa: PLC0415  only --check, --catalogue and --self-test
    env = git_environment()
    env["GIT_GRAFT_FILE"] = os.devnull
    return env


def _fp_git(root, args, stdin=b"", env=None, ignore_case=False, absent_exit=None):
    """stdout bytes of `git -C root <args>` under _fp_git_env() with the sibling gates' option pins, literal
    pathspecs, no attributes file from any config, and core.ignoreCase pinned on the command line to ignore_case
    (false unless the caller asks; that pin, not the repository's own key, decides, and set true it lets an attribute
    line in another case match). A missing git, an OSError, a call that runs past
    FP_GIT_TIMEOUT or a non-zero exit is BuildError (exit 2): a git read that fails is never read as empty. The one
    exception is absent_exit, the exit by which the command asked answers that a thing is not there: it gives None."""
    import subprocess  # noqa: PLC0415  only --check, --catalogue and --self-test launch git
    # f-strings, so that the scan of tools/selftest_git_fixture_env.py reads the key of every -c option.
    argv = [FP_GIT, "--no-replace-objects", "--literal-pathspecs", "-c", "core.commitGraph=false",
            "-c", "core.fsmonitor=false", "-c", "gc.auto=0", "-c", "gc.autoDetach=false",
            "-c", "maintenance.auto=false", "-c", "protocol.allow=never", "-c", f"core.attributesFile={os.devnull}",
            "-c", f"core.ignoreCase={'true' if ignore_case else 'false'}", "-C", str(root)] + list(args)
    try:
        proc = subprocess.run(argv, input=stdin, capture_output=True, env=env or _fp_git_env(),
                              timeout=FP_GIT_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise BuildError("FP git {} ran past its {} s bound (FP_GIT_TIMEOUT) and was stopped".format(
            args[0], FP_GIT_TIMEOUT))
    except OSError as exc:
        raise BuildError("FP git is not available: {}".format(exc))
    if absent_exit is not None and proc.returncode == absent_exit:
        return None
    if proc.returncode != 0:
        raise BuildError("FP git {} failed (exit {}): {}".format(
            args[0], proc.returncode, _fp_show(proc.stderr.decode("utf-8", "replace").strip()[:300])))
    return proc.stdout


def _fp_path(raw):
    """The one path git printed on a line of its own (rev-parse), as the name the file system calls take: os.fsdecode
    keeps a byte that is not UTF-8, and exactly one final newline, git's own, is dropped, so a name that ends in a
    newline keeps it."""
    return os.fsdecode(raw[:-1] if raw.endswith(b"\n") else raw)


def _fp_commit(root):
    """The HEAD commit of the work tree whose top level is root. Exit 2 (BuildError) outside a git work tree, when
    the top level is not root, or when HEAD names no commit."""
    top = _fp_path(_fp_git(root, ["rev-parse", "--show-toplevel"]))
    try:
        same = os.path.samefile(top, root)
    except OSError as exc:
        raise BuildError("FP cannot compare the git top level {!r} with the root: {}".format(top, exc))
    if not same:
        raise BuildError("FP the git work tree's top level {!r} is not the repository root".format(top))
    out = _fp_git(root, ["rev-parse", "--verify", "--end-of-options", "HEAD^{commit}"]).decode("ascii", "replace")
    commit = out.strip()
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit):
        raise BuildError("FP HEAD names no commit ({!r})".format(commit[:80]))
    return commit


def _fp_names(raw):
    """The paths of NUL-separated git --name-only -z output, each decoded as UTF-8 (BuildError otherwise)."""
    out = []
    for rec in raw.split(b"\0"):
        if rec:
            try:
                out.append(rec.decode("utf-8"))
            except UnicodeDecodeError:
                raise BuildError("FP git printed a path that is not UTF-8: {!r}".format(rec[:120]))
    return out


def _fp_entries(raw):
    """{path: (mode, oid)} from `git ls-files -s -z` output (the index). An entry at a stage other than 0 (an
    unmerged path) is BuildError (exit 2): the tree a commit would record cannot be established, so it is never
    judged as a file."""
    out = {}
    for rec in raw.split(b"\0"):
        if not rec:
            continue
        head, sep, path = rec.partition(b"\t")
        fields = head.split(b" ")
        if not sep or len(fields) != 3:
            raise BuildError("FP git printed a malformed entry {!r}".format(rec[:120]))
        try:
            name = path.decode("utf-8")
        except UnicodeDecodeError:
            raise BuildError("FP git printed a path that is not UTF-8: {!r}".format(path[:120]))
        mode, oid, stage = (f.decode("ascii", "replace") for f in fields)
        if stage != "0":
            raise BuildError("FP {} is unmerged in the git index (stage {}); the tree a commit would record "
                             "cannot be established".format(_fp_show(name), _fp_show(stage)))
        out[name] = (mode, oid)
    return out


def _fp_blobs(root, oids):
    """{oid: bytes} for each blob, read with one `git cat-file --batch`; a missing or non-blob object, a size that is
    not an integer or above MAX_READ_BYTES or output that does not parse is BuildError (exit 2). The whole output of
    the call is held in memory before any size is compared with MAX_READ_BYTES, so that bound does not limit the
    memory this read uses."""
    want = sorted(set(oids))
    raw = _fp_git(root, ["cat-file", "--batch"], stdin="".join(o + "\n" for o in want).encode("ascii"))
    out, pos = {}, 0
    for oid in want:
        end = raw.find(b"\n", pos)
        fields = raw[pos:end].split(b" ") if end != -1 else []
        if len(fields) != 3 or fields[0].decode("ascii", "replace") != oid or fields[1] != b"blob":
            raise BuildError("FP git cat-file did not give blob {} ({!r})".format(oid, raw[pos:pos + 120]))
        if not re.fullmatch(rb"[0-9]+", fields[2]):
            raise BuildError("FP git cat-file --batch printed a size that is not an integer for object {}: "
                             "{!r}".format(oid, fields[2][:40]))
        size = int(fields[2])
        if size > MAX_READ_BYTES:
            raise BuildError("FP blob {} is larger than {} bytes (MAX_READ_BYTES)".format(oid, MAX_READ_BYTES))
        data = raw[end + 1:end + 1 + size]
        if len(data) != size or raw[end + 1 + size:end + 2 + size] != b"\n":
            raise BuildError("FP git cat-file output for blob {} is truncated".format(oid))
        out[oid] = data
        pos = end + 2 + size
    return out


def _fp_attributes(root, paths, ignore_case=False):
    """{path: {attribute: value}} for FP_ATTRS, read by `git check-attr --cached` with core.ignoreCase pinned to
    ignore_case, which reads the .gitattributes files of the git index only (never the working tree's), so the
    attributes are the ones the commit made from that index holds. A repository-local attributes file
    ($GIT_DIR/info/attributes) that is present and not empty can change what check-attr reports while no clone has
    it, so it is exit 2, as is any output that does not parse."""
    local = _fp_path(_fp_git(root, ["rev-parse", "--git-path", "info/attributes"]))
    local_path = os.path.join(str(root), local)
    try:
        st = os.lstat(local_path)
    except FileNotFoundError:
        st = None
    except OSError as exc:
        raise BuildError("FP cannot examine {}: {}".format(_fp_show(local), _fp_show(exc)))
    if st is not None and (not stat.S_ISREG(st.st_mode) or st.st_size != 0):
        raise BuildError("FP {} is present and not an empty file; a repository-local attributes file can change "
                         "check-attr's answer, so the clone's attributes cannot be established".format(
                             _fp_show(local)))
    raw = _fp_git(root, ["check-attr", "-z", "--stdin", "--cached"] + list(FP_ATTRS),
                  stdin=b"".join(p.encode("utf-8") + b"\0" for p in paths), ignore_case=ignore_case)
    parts = raw.split(b"\0")
    if parts[-1] != b"" or (len(parts) - 1) % 3:
        raise BuildError("FP git check-attr printed output that does not parse")
    out = {p: {} for p in paths}
    for i in range(0, len(parts) - 1, 3):
        path, attr, value = (x.decode("utf-8", "replace") for x in parts[i:i + 3])
        if path not in out or attr not in FP_ATTRS:
            raise BuildError("FP git check-attr answered for {!r} {!r}, which was not asked".format(path, attr))
        out[path][attr] = value
    for p in paths:
        if set(out[p]) != set(FP_ATTRS):
            raise BuildError("FP git check-attr gave no answer for every attribute of {}".format(_fp_show(p)))
    return out


def _fp_attribute_place(path, rels):
    """Whether path's last part is .gitattributes and its folder is the root, a folder above a plugin root in rels,
    a plugin root or a folder inside one: where git reads a .gitattributes that can apply to a plugin file."""
    folder, _sep, last = path.rpartition("/")
    return last == ".gitattributes" and any(
        not folder or (rel + "/").startswith(folder + "/") or folder.startswith(rel + "/") for rel in rels)


def _fp_index_names(root):
    """Every path of the git index, from the repository root (one `git ls-files -z`), decoded with surrogateescape:
    a path that is not UTF-8 then holds a character that is not ASCII, which portable_name_problems refuses."""
    return sorted({raw.decode("utf-8", "surrogateescape") for raw in _fp_git(root, ["ls-files", "-z"]).split(b"\0")
                   if raw})


def _fp_case_attribute_files(names, rels):
    """FP: a path of names (_fp_index_names) that is such a .gitattributes after str.casefold of the whole path, and
    not one by its exact name, is a finding: a file system that does not tell letter case apart can give it to git as
    .gitattributes. portable_name_problems sees an ASCII such name only where it collides with another path;
    this sees one that stands alone, such as plugin/.GITATTRIBUTES. A name that differs from .gitattributes by a
    character that is not ASCII is refused there; Windows short names are not judged."""
    folded = [rel.casefold() for rel in rels]
    return ["FP {} is a .gitattributes in other letters where git reads one for a plugin file; a file system that "
            "does not tell letter case apart can give it to git as .gitattributes".format(_fp_show(p))
            for p in sorted(names) if _fp_attribute_place(p.casefold(), folded) and not _fp_attribute_place(p, rels)]


def portable_name_problems(paths):
    """FP: the portable-name rules of the marketplace catalogue's folder gate (verify_plugin_folder.py, the code of
    its step 3, whose docstring names fewer device names; restated here, no code taken from it): no control
    character or < > : " | ? * \\ in a part, no part ending in a dot or a space, no reserved Windows device name
    (CON, PRN, AUX, NUL, CONIN$, CONOUT$, COM1-9, LPT1-9, in any letter case, with or without an extension; COM0
    and LPT0 are not refused, as no source we follow lists them), no two names, ancestors included, equal after NFC
    normalization, case folding and NFC again, and no file that is also a folder; and, beyond that gate, no
    character that is not ASCII, for which the archive builder would set another flag. FP and --catalogue call it
    on every path of the git index (_fp_index_names), whole, from the repository root."""
    import unicodedata  # noqa: PLC0415
    out = []
    keys = {}
    files = set(paths)
    for path in sorted(files):
        parts = path.split("/")
        if any(ord(c) > 127 for c in path):
            out.append("FP {} is not a portable name: it holds a character that is not ASCII".format(_fp_show(path)))
        for part in parts:
            if any(ord(c) < 32 or ord(c) == 127 or c in _FP_BAD_CHARS for c in part):
                out.append("FP {} is not a portable name: a part holds a control character or one of "
                           "< > : \" | ? * \\".format(_fp_show(path)))
            if part.endswith((".", " ")):
                out.append("FP {} is not a portable name: part {} ends in a dot or a space".format(
                    _fp_show(path), ascii(part)))
            if part.split(".")[0].rstrip(" ").upper() in _FP_RESERVED:
                out.append("FP {} is not a portable name: part {} is a reserved device name".format(
                    _fp_show(path), ascii(part)))
        for i in range(1, len(parts) + 1):
            name = "/".join(parts[:i])
            if i < len(parts) and name in files:
                out.append("FP {} is both a file and a folder".format(_fp_show(name)))
            key = unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())
            keys.setdefault(key, set()).add(name)
    for key in sorted(keys):
        if len(keys[key]) > 1:
            out.append("FP names collide after case folding: {}".format(
                ", ".join(_fp_show(n) for n in sorted(keys[key]))))
    return sorted(set(out))


def _fp_archive_problems(label, data, tree, blobs):
    """FP on one archive (data) against tree ({member name: (mode, oid)}, the plugin folder of the git index): names
    (repeated, only in the archive, only in the tree), each member's version needed to extract (in
    FP_VERSION_NEEDED), general purpose flags (none), extra field of its central record (none), mode
    (external_attr >> 16 equal to FP_MEMBER_MODE, the mode
    deterministic_zip writes; the low 16 bits are not judged here) and bytes. A zip that cannot be read
    is BuildError (exit 2)."""
    # Every warning of this block is hidden. The zipfile module of Python 3.14 warns, when it reads, of two central
    # records at one offset (a repeated member, a finding here) and of an empty unicode path field 0x7075 (an extra
    # field, a finding here); its other warnings come from writing an archive or setting its comment.
    import warnings  # noqa: PLC0415
    out = []
    label = _fp_show(label)
    try:
        with warnings.catch_warnings(action="ignore"), zipfile.ZipFile(io.BytesIO(data)) as zf:
            infos = zf.infolist()
            # orig_filename: zipfile cuts filename at a NUL, so the name as the archive records it is judged.
            names = [i.orig_filename for i in infos]
            for n in sorted({n for n in names if names.count(n) > 1}):
                out.append("FP {} names member {} more than once".format(label, _fp_show(n)))
            for info in infos:
                n = info.orig_filename
                shown = _fp_show(n)
                if info.extract_version not in FP_VERSION_NEEDED:
                    out.append("FP {} member {} has version needed to extract {}, not 10 or 20".format(
                        label, shown, info.extract_version))
                if info.flag_bits:
                    out.append("FP {} member {} has general purpose flags {:#06x}, not 0".format(
                        label, shown, info.flag_bits))
                if info.extra:
                    out.append("FP {} member {} has an extra field in its central record, which the builder does not "
                               "write".format(label, shown))
                if info.external_attr >> 16 != FP_MEMBER_MODE:
                    out.append("FP {} member {} has mode {:o}, not {:o} (the mode the builder writes)".format(
                        label, shown, info.external_attr >> 16, FP_MEMBER_MODE))
                if n not in tree:
                    out.append("FP {} member {} is not in the plugin folder in the git index (a name "
                               "difference)".format(label, shown))
                elif tree[n][1] in blobs and zf.read(info) != blobs[tree[n][1]]:
                    out.append("FP {} member {} bytes differ from its file in the git index".format(label, shown))
    except (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, RuntimeError, ValueError, EOFError,
            OSError, zlib.error, LZMAError, ZstdError, OverflowError) as exc:
        raise BuildError("FP {} is not a readable zip: {}".format(label, _fp_show(str(exc))))
    for n in sorted(set(tree) - set(names)):
        out.append("FP {} has no member {} that the plugin folder in the git index holds (a name "
                   "difference)".format(label, _fp_show(n)))
    return out


def _fp_show(name):
    """name with every character outside printable ASCII escaped as ascii() escapes it, without the quotes, so a
    name holding a newline or a control character prints on its own line as one escaped field."""
    return ascii(str(name))[1:-1]


def _fp_bounded(paths):
    """At most _FP_NOTE_PATHS of paths, printable, with a count of the rest."""
    shown = ", ".join(ascii(p) for p in paths[:_FP_NOTE_PATHS])
    rest = len(paths) - _FP_NOTE_PATHS
    return shown + (" and {} more".format(rest) if rest > 0 else "")


def _fp_tag_commit(root, version):
    """(tag, oid, C) for refs/tags/v<version>: oid is the object the tag ref names (None when the tag does not exist)
    and C that object peeled to a commit (None when the tag is absent or does not resolve to a commit, with the git
    error as the fourth item). The tag is absent only when git show-ref --exists answers so; a ref of that name that is
    present and cannot be read, or a look-up that fails, is BuildError (exit 2). Shared by --catalogue and FP."""
    tag = "refs/tags/v" + version
    out = _fp_git(root, ["for-each-ref", "--format=%(refname)%00%(objectname)", tag])
    oids = [rec.split(b"\0", 1)[1].decode("ascii", "replace") for rec in out.split(b"\n")
            if rec.split(b"\0", 1)[0] == tag.encode("ascii") and b"\0" in rec]
    if not oids:
        # for-each-ref leaves out a ref it cannot read and still exits 0, so an empty list does not show that the tag is
        # absent. git show-ref --exists looks up this one name and reads no object: exit 2 where no ref of that name is
        # there, 0 where one is (a symbolic ref to nothing and the null id included), another exit where the look-up
        # fails (an empty file, garbage, a file it may not read, a git without that option).
        try:
            there = _fp_git(root, ["show-ref", "--exists", tag], absent_exit=2)
        except BuildError as exc:
            raise BuildError("FP the release tag {} is present and cannot be read, or git cannot look it up: {}".format(
                tag, exc))
        if there is not None:
            raise BuildError("FP the release tag {} is present and cannot be read: git show-ref --exists finds it and "
                             "git for-each-ref lists no object for it".format(tag))
        return tag, None, None, None
    try:
        peeled = _fp_git(root, ["rev-parse", "--verify", "--end-of-options", oids[0] + "^{commit}"])
    except BuildError as exc:
        return tag, oids[0], None, exc
    return tag, oids[0], peeled.decode("ascii", "replace").strip(), None


def _fp_require_index_at_head(root, head, lead):
    """BuildError (exit 2) when the whole git index differs from HEAD: lead, the paths that differ (at most
    _FP_NOTE_PATHS named, ascii-escaped), and a path that is not UTF-8 named with its own text. Shared by
    --catalogue and FP at the commit the release tag names."""
    # Both calls: one added with intent only (git add -N) is listed by the first alone where HEAD lacks the path, and
    # by the second alone where HEAD holds an empty regular file of the same mode there. Without
    # --ignore-submodules=none, a submodule's ignore = all, in .gitmodules or the repository config, would hide from
    # both calls a staged gitlink that is added, taken out or moved to another commit.
    raw = b"".join(_fp_git(root, ["diff-index", "--cached", "--name-only", "-z", "--no-renames",
                                  "--ignore-submodules=none"] + f + [head])
                   for f in ([], ["--ita-invisible-in-index"]))
    recs = sorted({rec for rec in raw.split(b"\0") if rec})
    for rec in recs:
        try:
            rec.decode("utf-8")
        except UnicodeDecodeError:
            raise BuildError("{}: the git index differs from HEAD at a path that is not UTF-8 ({}); it judges C "
                             "only in a checkout whose index equals HEAD".format(lead, ascii(rec[:120])))
    if recs:
        staged = [rec.decode("utf-8") for rec in recs]
        raise BuildError("{}: the git index differs from HEAD at {} path(s) ({}); it judges C only in a "
                         "checkout whose index equals HEAD".format(lead, len(staged), _fp_bounded(staged)))


_FP_INPUTS = ("/".join(VERSION_PARTS), "/".join(REPO_MARKETPLACE_PARTS), "/".join(GENSRC_PARTS),
              "/".join(GITATTRIBUTES_PARTS))


def _fp_index_files(root, rels, why):
    """{rel: bytes} of each repository path in rels as the git index holds it: the one reader of the inputs of FP
    and --catalogue and of the plugin archives. A path the index does not hold (named with why), holds unmerged
    (_fp_entries) or holds at a mode other than 100644 is BuildError (exit 2); the bytes come through _fp_blobs and
    its MAX_READ_BYTES bound."""
    index = _fp_entries(_fp_git(root, ["ls-files", "-s", "-z", "--"] + list(rels)))
    oids = {}
    for rel in rels:
        if rel not in index:
            raise BuildError("FP {} is not staged in the git index{}".format(_fp_show(rel), why))
        mode, oid = index[rel]
        if mode != "100644":
            raise BuildError("FP {} is in the git index at mode {}, not 100644 ({})".format(
                _fp_show(rel), mode, _FP_KINDS.get(mode, "an unknown kind")))
        oids[rel] = oid
    blobs = _fp_blobs(root, list(oids.values()))
    return {rel: blobs[oid] for rel, oid in oids.items()}


def _fp_inputs(root):
    """(version, marketplace, coverage) from VERSION, the repository marketplace and .aiqt/gensrc.json as the git
    index holds them (_fp_index_files, .gitattributes included), parsed by the parsers the working-tree readers use
    (parse_tree_version and release_of, parse_repo_marketplace, parse_gensrc and coverage_of), with their refusals."""
    got = _fp_index_files(root, _FP_INPUTS, "; FP and --catalogue read it from the git index only")
    version = release_of(parse_tree_version(got[_FP_INPUTS[0]]))
    return version, parse_repo_marketplace(got[_FP_INPUTS[1]]), coverage_of(parse_gensrc(got[_FP_INPUTS[2]]))


def _fp_judged_specs(roots, version):
    """The literal pathspecs FP compares between the git index and HEAD: the inputs (_FP_INPUTS),
    each plugin folder, every .gitattributes that can apply to a file in one (the root file and one in each folder
    above a plugin root; those inside a plugin folder are under its pathspec) and, at a bare X.Y.Z VERSION at or above
    PACKAGING_FIRST_VERSION, each plugin archive."""
    specs = set(_FP_INPUTS)
    for name, rel in roots:
        parts = rel.split("/")
        for i in range(1, len(parts)):
            specs.add("/".join(parts[:i]) + "/.gitattributes")
        specs.add(rel + "/")
        if version is not None:
            specs.add(archive_rel(name, version))
    return sorted(specs)


def _fp_folder_problems(name, rel, index):
    """(tree, findings) for the plugin root rel of plugin name, from index ({path: (mode, oid)}, `git ls-files -s`):
    tree holds the entries under rel/. No entry there is a finding: rel, or a folder above it, is then not a folder
    that holds a file (a symbolic link in its place included). Every entry at a mode other than 100644 is a finding
    named by its kind. The one set of these rules, shared by FP and --catalogue."""
    prefix = rel + "/"
    tree = {p: v for p, v in index.items() if p.startswith(prefix)}
    findings = []
    if not tree:
        findings.append("FP plugin {}: the git index holds no file under {}".format(_fp_show(name), _fp_show(prefix)))
    for p, (mode, _oid) in sorted(tree.items()):
        if mode != "100644":
            findings.append("FP {} is tracked at mode {}, not 100644 ({})".format(
                _fp_show(p), mode, _FP_KINDS.get(mode, "an unknown kind")))
    return tree, findings


def folder_parity_problems(root):
    """FP: the findings (exit 1) and notes (printed, no exit) of the plugin folders of the git index, the tree the
    next commit records (an entry added with intent only is exit 2), against the rules a pinned-folder install
    needs and, at a bare X.Y.Z VERSION at or above PACKAGING_FIRST_VERSION, against the archive each would be served as.
    Raises BuildError (exit 2) on any input it cannot establish. See the module
    docstring (FP) for what runs in which state."""
    commit = _fp_commit(root)
    version, mp, coverage = _fp_inputs(root)
    findings, notes = [], []
    roots = list(plugin_roots(mp))
    if version is not None:
        tag, oid, tagged, exc = _fp_tag_commit(root, version)
        if oid is not None and tagged is None:
            raise BuildError("FP the release tag {} names no commit: {}".format(tag, exc))
        if tagged == commit:
            # HEAD is the tagged release commit C: what is judged must be C itself, so the whole index must equal it.
            _fp_require_index_at_head(root, commit, "FP at the commit the release tag {} names".format(tag))
    specs = _fp_judged_specs(roots, version)
    diff = ["diff-index", "--cached", "--name-status", "-z", "--no-renames", "--ignore-submodules=none", commit,
            "--"] + specs
    seen, hidden = (_fp_names(_fp_git(root, diff[:6] + f + diff[6:])) for f in ([], ["--ita-invisible-in-index"]))
    # An entry added with intent only (git add -N) makes the (path, status) sets of the two calls differ: a path HEAD
    # lacks is in the first alone; a path HEAD holds is D in the second and, in the first, has another status or, for
    # a regular file that is empty in HEAD, at the same mode, no line.
    ita = sorted(set(zip(seen[1::2], seen[::2])) ^ set(zip(hidden[1::2], hidden[::2])))
    if ita:
        raise BuildError("FP entries added with intent only (git add -N): {}; the git index names each and holds no "
                         "content for it, and the tree the next commit records leaves it out".format(
                             _fp_bounded(sorted({p for p, _status in ita}))))
    staged = seen[1::2]
    what = ", ".join(ascii(s) for s in specs)
    if staged:
        notes.append("FP judged the git index, which differs from HEAD {} at {} of the path(s) it compares ({}): "
                     "{}".format(commit, len(staged), what, _fp_bounded(staged)))
    else:
        notes.append("FP judged the git index, which equals HEAD {} at every path it compares ({})".format(
            commit, what))
    notes.append(_FP_SCOPE)
    index = _fp_entries(_fp_git(root, ["ls-files", "-s", "-z", "--"] + specs))
    trees = {}
    for name, rel in roots:
        prefix = rel + "/"
        tree, found = _fp_folder_problems(name, rel, index)
        findings += found
        for p in sorted(tree):
            if not is_covered(p, coverage):
                findings.append("FP {} is covered by no .aiqt/gensrc.json target".format(_fp_show(p)))
        trees[name] = (prefix, tree)
    findings += ["FP {} is a symbolic link".format(_fp_show(p)) for p, v in index.items() if p in specs and v[0] == "120000"]
    names = _fp_index_names(root)
    findings += portable_name_problems(names)
    findings += _fp_case_attribute_files(names, [rel for _n, rel in roots])
    paths = sorted(p for _n, (_pre, tree) in trees.items() for p in tree)
    if paths:
        # The attributes are asked with core.ignoreCase pinned false and pinned true; a finding under one alone says so.
        by_case = {}
        for case in (False, True):
            got_case = by_case[case] = []
            for p, got in sorted(_fp_attributes(root, paths, case).items()):
                for attr in ("filter", "working-tree-encoding"):
                    if got[attr] not in ("unspecified", "unset"):
                        got_case.append("FP {} has the {} attribute ({}); its checked-out bytes would depend on the "
                                        "client".format(_fp_show(p), attr, _fp_show(got[attr])))
                if got["ident"] not in ("unspecified", "unset"):
                    got_case.append("FP {} has the ident attribute ({}); a checkout would expand $Id$ in it".format(
                        _fp_show(p), _fp_show(got["ident"])))
                if got["eol"] != "lf":
                    got_case.append("FP {} has eol {}, not lf".format(_fp_show(p), _fp_show(got["eol"])))
        findings += [f for f in by_case[False] if f in by_case[True]]
        for case in (False, True):
            findings += ["{}, where core.ignoreCase is {}".format(f, str(case).lower()) for f in by_case[case]
                         if f not in by_case[not case]]
    if version is not None:
        arcs = _fp_index_files(root, [archive_rel(name, version) for name, _rel in roots], "; at release {} each "
                               "plugin archive must be staged (git add it) before --check, which reads it from the "
                               "index".format(version))
        # A gitlink (160000) names a commit, not a blob; its mode finding is already made.
        blobs = _fp_blobs(root, [oid for _n, (_pre, tree) in trees.items() for m, oid in tree.values()
                                 if m != "160000"])
        for name, (prefix, tree) in trees.items():
            rel = archive_rel(name, version)
            members = {p[len(prefix):]: v for p, v in tree.items()}
            findings += _fp_archive_problems(rel, arcs[rel], members, blobs)
            # The whole bytes: an unpacking program can read what zipfile does not (a local header, data past a
            # member's size). Only a gitlink, itself a finding, leaves a blob not held.
            if all(oid in blobs for _m, oid in members.values()):
                try:
                    built = deterministic_zip({n: blobs[oid] for n, (_m, oid) in members.items()})
                except struct.error as exc:
                    # Only a member name too long for its 16-bit length field raises this there.
                    raise BuildError("FP {} cannot be built from the plugin folder in the git index: a path there is "
                                     "longer than the 65535 bytes a zip can name ({})".format(_fp_show(rel), exc))
                if arcs[rel] != built:
                    findings.append("FP {} is not, byte for byte, the archive the builder makes from the plugin folder "
                                    "in the git index; stage the plugin folder, rebuild the archive and stage it, "
                                    "with the Python that built the release".format(_fp_show(rel)))
    return version, commit, findings, notes


def folder_parity_check(root):
    """--check's folder parity leg (FP): 0 clean, 1 on a finding, 2 when an input cannot be established. The notes
    (whether the judged index equals HEAD, and _FP_SCOPE) are printed in every case that gets that far and never
    change the exit."""
    try:
        version, commit, findings, notes = folder_parity_problems(root)
    except (BuildError, OSError, ValueError) as exc:
        print("error: folder parity: {}; fail-closed".format(exc), file=sys.stderr)
        return 2
    for n in notes:
        print(_printable("(note) " + n))
    if findings:
        print("FAIL: {} folder parity finding(s)".format(len(findings)))
        for f in findings:
            print(_printable("  " + f))
        return 1
    print("PASS: plugin folder parity holds in the git index (HEAD {}; {})".format(
        commit, "release {}: each archive equals its folder in the index".format(version) if version
        else "development state: folders in the index only; no archive compared"))
    return 0


def check_main(root):
    """--check: run_check, then FP (folder_parity_check); both always run, and the exit is the higher of the two."""
    return max(run_check(root), folder_parity_check(root))


def _fp_release_commit(root, version, head):
    """C for --catalogue: refs/tags/v<version> peeled to a commit, which must be HEAD, in a checkout whose index
    equals HEAD. Each refusal is BuildError (exit 2) with its own text."""
    tag, oid, c, exc = _fp_tag_commit(root, version)
    if oid is None:
        raise BuildError("--catalogue: the release tag {} does not exist (C is the commit it names)".format(tag))
    if c is None:
        raise BuildError("--catalogue: the release tag {} does not resolve to a commit: {}".format(tag, exc))
    if c != head:
        raise BuildError("--catalogue: the release tag {} names commit {}, not HEAD {}; run it at the tagged "
                         "commit".format(tag, _fp_show(c[:80]), head))
    _fp_require_index_at_head(root, head, "--catalogue")
    return c


def _fp_source_ours(source, ours):
    """Which of two tests a catalogue source object matches, as words for the finding, or None: its url is
    CATALOGUE_REPO_URL (case, trailing slashes and .git aside), or its path is the path of a plugin root of ours (any
    leading ./ and trailing slashes aside; the url is not looked at). The module docstring (--catalogue) lists the
    forms that point here and match neither."""
    def key(url):
        url = url.lower().rstrip("/")
        return url[:-4] if url.endswith(".git") else url
    if not isinstance(source, dict):
        return None
    url, path = source.get("url"), source.get("path")
    if isinstance(url, str) and key(url) == key(CATALOGUE_REPO_URL):
        return "its source url {} is this repository".format(_fp_show(url))
    if isinstance(path, str) and re.sub(r"^(\./)+", "", path).rstrip("/") in ours.values():
        return "its source path {} is the path of a plugin root of this repository".format(_fp_show(path))
    return None


def catalogue_problems(root, path):
    """--catalogue FILE: the drafted jposluns/plugins marketplace.json (FILE, a path the operator names, read as
    given) judged against C, the commit the release tag v<VERSION> names, which must be HEAD, at a bare X.Y.Z
    VERSION at or above PACKAGING_FIRST_VERSION. Every entry whose name is a plugin of the repository marketplace must
    have source {"source": "git-subdir", "url": CATALOGUE_REPO_URL, "path": plugin/<name>, "sha": C}, no key outside
    _FP_ENTRY_KEYS and, when it has a version, the release version; the catalogue must have no pluginRoot key under
    metadata; the skill plugin's entry must be present; an entry that is not an object or has no string name, or has
    another name and a source that
    _fp_source_ours matches, is a finding; and, at C, each plugin it judges
    must pass _fp_folder_problems (its root a folder that holds a file, every entry at mode 100644), each
    failure a finding, and every path of the index passes portable_name_problems. Returns (version, C, findings,
    notes, judged). Raises BuildError (exit 2) on an absent, unreadable or non-JSON FILE, a development VERSION or a
    bare one below PACKAGING_FIRST_VERSION, a missing, unreadable or wrong tag, an index that differs from HEAD, or a
    git read that fails."""
    try:
        with open(path, "rb") as fh:
            raw = _read_bounded(fh, path)
    except OSError as exc:
        raise BuildError("--catalogue {} cannot be read: {}".format(_fp_show(path), _fp_show(exc)))
    try:
        catalogue = strict_json(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise BuildError("--catalogue {} is not JSON: {}".format(_fp_show(path), _fp_show(exc)))
    head = _fp_commit(root)
    version, mp, _coverage = _fp_inputs(root)
    if version is None:
        raise BuildError("--catalogue runs at a bare X.Y.Z VERSION at or above {} only (C is the release commit)".format(
            PACKAGING_FIRST_VERSION))
    commit = _fp_release_commit(root, version, head)
    # Every path of the index, which equals C, whichever entries the catalogue lists.
    named = ["FPC at the release commit: " + f for f in portable_name_problems(_fp_index_names(root))]
    if not isinstance(catalogue, dict) or not isinstance(catalogue.get("plugins"), list):
        return version, commit, ["FPC the catalogue has no plugins array"] + named, [], []
    ours = dict(plugin_roots(mp))
    findings, notes, seen = named, [], []
    for i, entry in enumerate(catalogue["plugins"]):
        if not isinstance(entry, dict):
            findings.append("FPC catalogue entry {} is not an object".format(i))
            continue
        name = entry.get("name")
        if not isinstance(name, str):
            findings.append("FPC catalogue entry {} has no string name".format(i))
            continue
        if name not in ours:
            why = _fp_source_ours(entry.get("source"), ours)
            if why:
                findings.append("FPC entry {} is not a plugin name of this repository, but {}; the catalogue lists "
                                "this repository's plugins under their own names ({})".format(
                                    _fp_show(name), why, ", ".join(sorted(ours))))
            else:
                notes.append("catalogue entry {} is not a plugin of this repository; not judged".format(ascii(name)))
            continue
        seen.append(name)
        want = {"source": "git-subdir", "url": CATALOGUE_REPO_URL, "path": ours[name], "sha": commit}
        if entry.get("source") != want:
            findings.append("FPC entry {} source is {}, not {}".format(
                _fp_show(name), ascii(entry.get("source")), ascii(want)))
        for key in sorted(set(entry) - set(_FP_ENTRY_KEYS)):
            findings.append("FPC entry {} has the key {}, which is not one of {}".format(
                _fp_show(name), _fp_show(key), ", ".join(_FP_ENTRY_KEYS)))
        if "version" in entry and entry["version"] != version:
            findings.append("FPC entry {} has version {}, not the release version {}".format(
                _fp_show(name), ascii(entry["version"]), version))
    metadata = catalogue.get("metadata")
    if isinstance(metadata, dict) and "pluginRoot" in metadata:
        findings.append("FPC the catalogue has the key pluginRoot under metadata")
    if SKILL_PLUGIN_NAME not in seen:
        findings.append("FPC the catalogue has no {} entry".format(SKILL_PLUGIN_NAME))
    for name in sorted(ours):
        if name not in seen and name != SKILL_PLUGIN_NAME:
            notes.append("plugin {} of this repository has no catalogue entry; not judged".format(_fp_show(name)))
    for name in sorted({n for n in seen if seen.count(n) > 1}):
        findings.append("FPC the catalogue lists {} more than once".format(_fp_show(name)))
    judged = sorted(set(seen))
    if judged:
        # The index equals HEAD, which is C (_fp_release_commit), so its entries are those of the pinned commit.
        index = _fp_entries(_fp_git(root, ["ls-files", "-s", "-z", "--"] + [ours[n] + "/" for n in judged]))
        for name in judged:
            findings += ["FPC at the release commit: " + f
                         for f in _fp_folder_problems(name, ours[name], index)[1]]
    return version, commit, findings, notes, judged


def catalogue_check(root, path):
    """--catalogue FILE: 0 when every judged entry pins C, 1 on a finding, 2 when an input cannot be established."""
    try:
        version, commit, findings, notes, judged = catalogue_problems(root, path)
    except (BuildError, OSError, ValueError) as exc:
        print("error: {}; fail-closed".format(exc), file=sys.stderr)
        return 2
    for n in notes:
        print(_printable("(note) " + n))
    if findings:
        print("FAIL: {} catalogue finding(s)".format(len(findings)))
        for f in findings:
            print(_printable("  " + f))
        return 1
    print("PASS: the catalogue pins {} of release {} at {}; no other entry is judged".format(
        ", ".join(_fp_show(n) for n in judged), version, commit))
    return 0


def _below(path, bases):
    """The components of path below the first of bases it lies under lexically, () for a base itself, else None."""
    for base in bases:
        rel = os.path.relpath(path, base)
        if rel == ".":
            return ()
        if rel != ".." and not rel.startswith(".." + os.sep) and not os.path.isabs(rel):
            return tuple(rel.split(os.sep))
    return None


def out_inside_root(root, out_dir):
    """The components of the absolute --out path out_dir below the repository root, else None; () is the root itself.
    out_dir lies below the root when it does lexically (below root as given or below its resolved path), or
    when one of its parent prefixes resolves, one component and one link hop at a time (_walk_to_root), to the root
    or a path below it: an alias of the root or a link to site/ then maps that prefix to its place below the root and keeps the
    rest of out_dir lexically, so the caller opens every component of that rest beneath the root's handle and a
    symlinked component there (site/, site/downloads) is exit 2 instead of being followed. The last component is
    never resolved, so a link there is still refused as existing.

    The parent is resolved one component and one link hop at a time (_walk_to_root), never
    with os.path.realpath, which followed the repository's own symlinked site/ or site/downloads when an --out parent
    linked to that component itself and so judged the path outside. The walk stops as soon as the path it has
    resolved so far is the real root or below it, and hands every remaining component (the rest of a link target
    included) to the caller unresolved, so a symlink below the root is never followed."""
    hit = _below(out_dir, (os.path.abspath(root), os.path.realpath(root)))
    if hit is not None:
        return hit
    out_dir = Path(out_dir)
    hit = _walk_to_root(out_dir.parent, os.path.realpath(root))
    return None if hit is None else hit + (out_dir.name,)


_MAX_LINK_HOPS = 40


def _walk_to_root(path, real_root):
    """The components below real_root at which a component-by-component resolution of the absolute path first reaches
    real_root or a path below it, followed by every component still unresolved there; None when it never does. Each
    component is examined with lstat semantics (os.path.islink); a symlink outside the root is followed one hop at a
    time (its target's components are put in front of the rest, an absolute target restarting at /). A `..` left in
    the unresolved rest, or more than _MAX_LINK_HOPS hops, is BuildError (exit 2): the rest is opened beneath the root's
    handle, where `..` is never followed."""
    pending = [p for p in str(path).split(os.sep) if p]
    resolved = os.sep
    hops = 0
    while True:
        hit = _below(resolved, (real_root,))
        if hit is not None:
            rest = tuple(p for p in pending if p != ".")
            if ".." in rest:
                raise BuildError("--out path {} reaches the repository through a link whose target holds `..`; give a "
                                 "path without links".format(path))
            return hit + rest
        if not pending:
            return None
        name = pending.pop(0)
        if name == ".":
            continue
        if name == "..":
            resolved = os.path.dirname(resolved)
            continue
        candidate = os.path.join(resolved, name)
        if not os.path.islink(candidate):
            resolved = candidate
            continue
        hops += 1
        if hops > _MAX_LINK_HOPS:
            raise BuildError("--out path {} has more than {} symlink hops".format(path, _MAX_LINK_HOPS))
        target = os.readlink(candidate)
        if os.path.isabs(target):
            resolved = os.sep
        pending = [p for p in target.split(os.sep) if p] + pending


def _remove_out_dir(root, inside, out_dir):
    """Remove the --out directory this run made, after the run failed, so it never refuses the retry as existing.
    Returns None when it is gone, else the clause the failure message adds: the directory named for removal before a
    retry with why it remains, or, when the rmdir removed it and only the close of its parent's descriptor then
    failed, the directory named as removed with that close error, never as one to remove. Inside the repository it
    is removed beneath its parent's handle (_open_dir, then rmdir with dir_fd); any other path is removed as given.
    rmdir removes only an empty directory and never follows a link, so a directory still holding a file (a rollback
    that could not remove one) is kept and reported, never emptied here."""
    try:
        if inside is None:
            os.rmdir(out_dir)
            return None
        pfd = _open_dir(root, inside[:-1])
        if pfd is None:
            return None
        try:
            os.rmdir(inside[-1], dir_fd=pfd)
        except BaseException:
            _close_fd_yielding(pfd)               # P1, #378: a close error never replaces the rmdir error in flight
            raise
        try:
            _close_fd_propagating(pfd)
        except OSError as exc:
            return ("the --out directory {} this run made was removed, but closing its parent's descriptor then "
                    "failed ({})".format(out_dir, exc))
    except FileNotFoundError:
        return None
    except (BuildError, OSError) as exc:
        return "the --out directory {} this run made could not be removed ({}), so remove it before a retry".format(
            out_dir, exc)
    return None


def run_out(root, out_dir):
    """Build the release set into a new directory at the plugins' own version (pre-cut validation). out_dir is made
    absolute lexically (os.path.abspath, never resolved through a link), inside
    the try, so a NUL byte or an OSError there is exit 2. An --out path inside the repository is created and written
    beneath the root's handle one component at a time (_open_dir, write_set), so a symlinked component (site/, a
    dangling site/downloads) is exit 2 and never followed out of the repository; an existing entry there is refused.
    A path whose parent prefix reaches the repository through a symlink counts as inside it
    (out_inside_root: resolved one link hop at a time, and the new directory made with an exclusive mkdir
    beneath its parent's handle). Any other --out path is the operator's own and is opened as given: its missing parents are made
    with mkdir (which resolves the existing ones as given) and its last component with mkdir, which never follows a
    link (a dangling link there is refused as existing). Once this run has made the --out directory, every refusal
    after that (a write error the write set rolled back, or any other exit 2) removes it again before returning
    (_remove_out_dir), so the retry at the same path is not refused as existing (row D11 (e)); a directory that cannot
    be removed (a file the rollback could not remove is still in it) is named in the message, with the instruction to
    remove it before a retry, and the message never says nothing written; one the cleanup removed before the close of
    its parent's descriptor failed is named as removed, with that close error. Missing parents this run made are left: they
    do not refuse a retry. The closing line shows the path
    through _printable, so a non-UTF-8 name decoded with surrogateescape is no traceback on a strict UTF-8 stdout."""
    made = False
    try:
        out_dir = Path(os.path.abspath(out_dir))
        inside = out_inside_root(root, out_dir)
        if inside == ():
            raise BuildError("--out directory {} is the repository root; give a new path".format(out_dir))
        if inside is not None:
            fd = _open_dir(root, inside)
            if fd is not None:
                os.close(fd)
                raise BuildError("--out directory {} already exists; give a new path".format(out_dir))
        elif os.path.lexists(out_dir):
            raise BuildError("--out directory {} already exists; give a new path".format(out_dir))
        mp = load_repo_marketplace(root)
        plugins = [n for n, _r in plugin_roots(mp)]
        coverage = gensrc_coverage(root)
        first = collect_members(root, plugin_roots(mp)[0][1], coverage)
        first_manifest = manifest_from_archive(deterministic_zip(first), plugins[0])
        version = first_manifest.get("version")
        if version_tuple(version) is None:
            raise BuildError("plugin {} version {!r} is not X.Y.Z".format(plugins[0], version))
        preflight = preflight_problems(root, mp, version, *bridge_declaration(root))
        if preflight:
            raise BuildError("; ".join(preflight))
        archives = build_archives(root, mp, version)
        digests = {p: sha256_hex(b) for p, b in archives.items()}
        files = {archive_name(p, version): archives[p] for p in plugins}
        files["marketplace.json"] = render_catalog(mp, version, digests)
        files["SHA256SUMS"] = render_sums([(archive_name(p, version), digests[p]) for p in plugins])
        if inside is not None:
            files = {"/".join(inside + (name,)): data for name, data in files.items()}
        # Every rendered output, the catalog included, is held to the bound before the --out directory exists, so a
        # size refusal leaves no directory that would refuse the retry (row D11 (d)).
        refuse_oversized(files)
        if inside is not None:
            # The new directory is made with an exclusive mkdir beneath its parent's handle, so
            # one another process made after the check above is refused (exit 2) instead of written into.
            pfd = _open_dir(root, inside[:-1], create=True)
            try:
                os.mkdir(inside[-1], 0o777, dir_fd=pfd)
                made = True                       # before the close, so a close error still removes it
            except FileExistsError:
                raise BuildError("--out directory {} already exists; give a new path".format(out_dir))
            finally:
                _close_fd_yielding(pfd)           # P1, #378: a close error never replaces an exception in flight
            write_set(root, files)
        else:
            try:
                out_dir.parent.mkdir(parents=True, exist_ok=True)
                os.mkdir(out_dir)
            except OSError as exc:
                raise BuildError("cannot create --out directory {}: {}".format(out_dir, exc))
            made = True
            write_set(out_dir, files)
    except (BuildError, ValueError, OSError) as exc:
        text = failure_text(exc)
        if made:
            left = _remove_out_dir(root, inside, out_dir)
            if left is not None:
                text = "error: {}; {}; fail-closed".format(exc, left)
        print(text, file=sys.stderr)
        return 2
    print(_printable("plugin-release: built version {} into {}".format(version, out_dir)))
    return 0


# --- self-test ----------------------------------------------------------------------------------------

_FX_V = "1.1.1"


def _fx_manifest(name, version, deps=None):
    obj = {"name": name, "version": version, "description": "d", "license": "Apache-2.0"}
    if deps is not None:
        obj["dependencies"] = deps
    return json.dumps(obj, indent=2) + "\n"


def _fx_marketplace(version, description="skill"):
    return json.dumps({"name": "mk", "owner": {"name": "o"}, "plugins": [
        {"name": "aiqt", "source": "./plugin/aiqt", "description": description, "version": version},
        {"name": "aiqt-hooks", "source": "./plugin/aiqt-hooks", "description": "hooks", "version": version},
    ]}, indent=2) + "\n"


def _fx_changelog(records):
    """records: [(version, {basename: hex} or None)]."""
    lines = ['title = "c"', 'note = "n"', ""]
    for version, arts in records:
        lines += ["[[release]]", 'title = "r"', 'version = "{}"'.format(version), 'date = "2026-01-01"',
                  'items = ["x"]']
        if arts is not None:
            lines.append("[release.artifacts]")
            for name, hx in sorted(arts.items()):
                lines.append('"site/downloads/{}" = "sha256:{}"'.format(name, hx))
        lines.append("")
    return "\n".join(lines)


def _fx_lists(names):
    rels = ["site/downloads/" + n for n in names]
    own = '[checkout]\nbinary = [{}]\n'.format(", ".join('"{}"'.format(r) for r in rels))
    allow = "BINARY_ALLOW = {{{}}}\n".format(", ".join('"{}"'.format(r) for r in rels) or "\"x\"")
    return own, allow


# The fixture release protocol: the checklist section naming a published zip and the placeholders, and step 2's
# four-file command, then the step 3 marker that ends step 2, in the shape RELEASING.md gives them (S0).
_FX_RELEASING = ("   Version bump checklist. Remove the stale zip with `git rm site/downloads/aiqt-skill-<old>.zip` (at\n"
                 "   the 1.1.1 cut, `git rm site/downloads/aiqt-skill-1.0.6.zip`), then stage `aiqt-skill-<new>.zip`.\n"
                 "   OPF declaration checklist.\n"
                 "2. Compute. From the 1.1.1 pack\n   release on, compute over four files: "
                 "`sha256sum site/downloads/aiqt-skill-N.zip\n"
                 "   site/downloads/aiqt-instructions.md site/downloads/aiqt-plugin-N.zip\n"
                 "   site/downloads/aiqt-hooks-plugin-N.zip`.\n"
                 "3. Record. Record the digests.\n")


def _fx_tree(base, tree_version="1.1.1\n", plugin_version=_FX_V, deps=("aiqt",), records=(), listed=()):
    files = {
        "VERSION": tree_version,
        ".claude-plugin/marketplace.json": _fx_marketplace(plugin_version),
        "plugin/aiqt/.claude-plugin/plugin.json": _fx_manifest("aiqt", plugin_version),
        "plugin/aiqt/LICENSE": "licence\n",
        "plugin/aiqt/skills/aiqt/SKILL.md": "# skill\n",
        "plugin/aiqt-hooks/.claude-plugin/plugin.json": _fx_manifest("aiqt-hooks", plugin_version,
                                                                     list(deps) if deps is not None else None),
        "plugin/aiqt-hooks/LICENSE": "licence\n",
        "plugin/aiqt-hooks/hooks/hooks.json": "{}\n",
        ".aiqt/gensrc.json": json.dumps({"version": 1, "generated": [
            {"kind": "file", "target": t} for t in (
                "plugin/aiqt/.claude-plugin/plugin.json", "plugin/aiqt/LICENSE",
                "plugin/aiqt-hooks/.claude-plugin/plugin.json", "plugin/aiqt-hooks/LICENSE")] + [
            {"kind": "tree", "target": t} for t in (
                "plugin/aiqt/skills/", "plugin/aiqt-hooks/hooks/")]}),
        "changelog.toml": _fx_changelog(list(records) or [("1.0.5", None)]),
        "site/_redirects": "/rule1 /rules/#rule1 301\n",
        "RELEASING.md": _FX_RELEASING,
    }
    own, allow = _fx_lists(listed)
    files[".aiqt/core/ownership.toml"] = own
    files["tools/check_portability.py"] = allow
    for rel, text in files.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return base


def _quiet(fn, *args):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return fn(*args)


def _released_tree(base):
    """A tree in the release state with both archives written and recorded, and the derived files written."""
    names = [archive_name("aiqt", _FX_V), archive_name("aiqt-hooks", _FX_V)]
    return _released_tree_from(_fx_tree(base, listed=names), names)


def _released_tree_from(base, names):
    """Bring a fixture tree in the release state through both runs (archives, then the derived files)."""
    if _quiet(run_write, base) != 0 or not all((base / "site/downloads" / n).is_file() for n in names):
        return None
    digests = {n: sha256_hex((base / "site/downloads" / n).read_bytes()) for n in names}
    (base / "changelog.toml").write_text(_fx_changelog([("1.0.5", None), (_FX_V, digests)]), encoding="utf-8")
    if _quiet(run_write, base) != 0:
        return None
    return base


_FX_BRIDGE = '[bridge]\nplugins = ["aiqt-hooks"]\n'
_FX_BRIDGE_PLUGINS = ("aiqt", "aiqt-enforcement", "aiqt-hooks")
# The hooks manifest's [plugin] table in the bridge fixture, after the [bridge] text: the enforcement plugin.
_FX_HOOKS_PLUGIN = '\n[plugin]\nname = "aiqt-enforcement"\n'


def _fx_bridge_tree(base, tree_version="1.1.1\n", listed=(), bridge=_FX_BRIDGE, plugin_table=_FX_HOOKS_PLUGIN):
    """The three-plugin bridge layout: the skill plugin aiqt, the enforcement plugin aiqt-enforcement (the hooks,
    depending on aiqt) and the bridge plugin aiqt-hooks (only its manifest, LICENSE and NOTICE, depending on
    aiqt-enforcement and aiqt, preflight leg (c)), with the hooks manifest holding bridge (the [bridge] table text;
    empty for none) and then plugin_table (the [plugin] table naming the enforcement plugin). The registry also
    covers three paths a bridge root must not hold (README.md, .claude-plugin/extra.json and a hooks/ tree), so
    preflight leg (e), not the T4 stray rule, is what refuses them there."""
    _fx_tree(base, tree_version=tree_version, listed=listed)
    os.unlink(base / "plugin/aiqt-hooks/hooks/hooks.json")
    os.rmdir(base / "plugin/aiqt-hooks/hooks")
    v = _FX_V
    files = {
        ".claude-plugin/marketplace.json": json.dumps({"name": "mk", "owner": {"name": "o"}, "plugins": [
            {"name": n, "source": "./plugin/" + n, "description": "d", "version": v}
            for n in _FX_BRIDGE_PLUGINS]}, indent=2) + "\n",
        "plugin/aiqt-enforcement/.claude-plugin/plugin.json": _fx_manifest("aiqt-enforcement", v, ["aiqt"]),
        "plugin/aiqt-enforcement/LICENSE": "licence\n",
        "plugin/aiqt-enforcement/hooks/hooks.json": "{}\n",
        "plugin/aiqt-hooks/.claude-plugin/plugin.json": _fx_manifest("aiqt-hooks", v, ["aiqt-enforcement", "aiqt"]),
        "plugin/aiqt-hooks/NOTICE": "notice\n",
        ".aiqt/core/hooks/manifest.toml": bridge + plugin_table,
        ".aiqt/gensrc.json": json.dumps({"version": 1, "generated": [
            {"kind": "file", "target": t} for t in (
                "plugin/aiqt/.claude-plugin/plugin.json", "plugin/aiqt/LICENSE",
                "plugin/aiqt-enforcement/.claude-plugin/plugin.json", "plugin/aiqt-enforcement/LICENSE",
                "plugin/aiqt-hooks/.claude-plugin/plugin.json", "plugin/aiqt-hooks/LICENSE",
                "plugin/aiqt-hooks/NOTICE", "plugin/aiqt-hooks/README.md",
                "plugin/aiqt-hooks/.claude-plugin/extra.json")] + [
            {"kind": "tree", "target": t} for t in (
                "plugin/aiqt/skills/", "plugin/aiqt-enforcement/hooks/", "plugin/aiqt-hooks/hooks/")]}),
    }
    for rel, text in files.items():
        p = base / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return base


# Self-test rows that could not run as this user (a mode-000 fixture this user can still read, as root can) or on this
# file system (one that refuses a name that is not UTF-8): each is named in the self-test's own output, never passed
# silently.
_SELF_TEST_NOT_RUN = []


def _fx_unreadable(path, label):
    """True when path (chmod 0 by the caller) really is unreadable to this user, so a fail-closed row can run;
    otherwise False, recording label in _SELF_TEST_NOT_RUN so the self-test names the row it did not run."""
    if not os.access(path, os.R_OK):
        return True
    _SELF_TEST_NOT_RUN.append("{} (a mode-000 fixture is still readable by this user, euid {})".format(
        label, os.geteuid()))
    return False


def _captured(fn, *args):
    """(exit, stdout, stderr) of fn(*args)."""
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = fn(*args)
    return rc, out.getvalue(), err.getvalue()


def self_test_main(_mkdtemp=None, _cases=None):
    """The self-test. _mkdtemp and _cases are self-test seams: _cases stands for _self_test_cases, so row D2 can run
    this function with a case set that only records a NOT RUN row and judge the exit it returns."""
    import shutil
    import tempfile
    failures = []

    def expect(tag, cond, text):
        if not cond:
            failures.append("{} {}".format(tag, text))

    import gen_skill
    expect("constant", PACKAGING_FIRST_VERSION == gen_skill.PACK_ALIGN_FIRST_VERSION,
           "PACKAGING_FIRST_VERSION must equal gen_skill.PACK_ALIGN_FIRST_VERSION")

    try:
        tmp = Path((_mkdtemp or tempfile.mkdtemp)(prefix="aiqt-plugin-release-selftest-"))
    except OSError as exc:
        failures.append("NOT RUN: the temp-root cases T1..T13: no writable temp directory ({}); coverage that "
                        "did not run FAILS the self-test".format(exc))
        tmp = None
    del _SELF_TEST_NOT_RUN[:]
    if tmp is not None:
        try:
            (_cases or _self_test_cases)(tmp, expect, gen_skill)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    # A row that could not run is coverage that did not run, so it fails the self-test as an
    # unavailable temp directory does; row D2 (in _self_test_d) runs this function with a NOT RUN row and pins
    # the exit it returns.
    rc = _self_test_verdict(failures, _SELF_TEST_NOT_RUN)
    if rc != 0:
        return rc
    print("SELF-TEST PASS: T1 determinism, T2 byte layout, T3 root layout, T4 members, T5 identity, "
          "T6 dependency, T7 sources and names, T8 digest coupling, T9 no cycle, T10 single source, T11 lifecycle (and "
          "run_write's backstop: an OSError or a ValueError reaching it exit 2, fail-closed), "
          "T12 environment, T13 lists, T14 skill archive and alias, T15 skill placement (no skills/ in the hooks "
          "archive or, under --check, the hooks plugin root), S0 one skill archive name across gen_skill, this tool "
          "and RELEASING.md, N3 hosted version alignment, T16 the site/downloads names it writes, C3' the hosted "
          "catalogue's plugin set read from its release record (each of two armed releases its own set, a hosted "
          "catalogue rolled back to a retained release refused, a later armed release recording no plugin archive "
          "not skipped, and a malformed archive digest exit 2), B1 a three-plugin bridge layout, B2 the "
          "preflight on a development tree, B3 preflight leg (e) strays, B4 a malformed [bridge] table (or one naming "
          "the skill or enforcement plugin), B5 preflight legs (a) to (d), B6 a hooks manifest the preflight needs "
          "failing closed (missing, a symlink, a directory or a FIFO, a linked or file parent directory, a registry "
          "directory source or malformed sources, and a FIFO swapped in after the lstat), and its descriptor closed "
          "once when its fstat fails (the close failing too) or raises another exception, B7 an exact-version shim "
          "pin judged at the build version on a development tree, B8 that build version held to X.Y.Z and read "
          "fail-closed, B9 a symlinked hosted marketplace, a hard-linked or unreadable bridge NOTICE and a misspelled "
          "hooks manifest table or [plugin] name each failing closed, B10 a plugin source or plugin root that escapes "
          "the repository, a malformed or unreadable gensrc registry with the hooks manifest present, a malformed "
          "release version or skill archive digest, development-tree identity and pins with no [bridge] table, a "
          "bridge root file or hosted marketplace swapped after its lstat and a symlinked site/ each failing closed, "
          "B11 a symlinked site/, site/downloads, SHA256SUMS, changelog.toml or .claude-plugin refused under the "
          "default run and --check (and .claude-plugin under --out), a NUL byte in a plugin source exit 2 in all three "
          "modes, malformed registry entries, a non-object plugin.json under --out and a non-string ownership entry "
          "exit 2, and hosted entry versions and pins judged on a development tree, "
          "B12 a range in a repository marketplace entry refused in every mode, a non-string hosted entry name, an "
          "unhashable BINARY_ALLOW element and a NUL byte in --out failing closed, an --out path through a symlinked "
          "site/ or a dangling site/downloads refused, later plugins still read when the build version cannot be "
          "told, a symlinked SHA256SUMS or plugin.json exit 2 on a development tree, malformed block targets, a "
          "nameless or repeated hosted marketplace entry and a plugin archive key of another release refused, and a "
          "symlinked site/ on the first default run, "
          "B13 an --out path reaching the repository through an aliased root or a link to site/ confined to its "
          "handles, a trailing-@ dependency refused in every mode, a deeply nested BINARY_ALLOW failing closed, a "
          "non-UTF-8 --out name and bridge-root stray printed escaped on a strict UTF-8 stdout with the run's own "
          "exit (0 for --out, 1 for the stray under --check), an earlier retained archive and site/_redirects "
          "judged in every state, a "
          "malformed skill zip digest refused on development and retained releases, and NaN or a slash-mismatched "
          "registry target refused, "
          "B14 an --out parent linking to a symlinked site/ or site/downloads confined, an infinite number literal, "
          "a null dependency marketplace or version, a lone surrogate, another version's skill zip key, a 301 or "
          "missing alias block on a development tree and a raced --out directory each refused, and a later missing "
          "plugin.json named without a build version, "
          "B15 an explicit null dependencies value, a carriage return or NUL byte in site/_redirects and a release "
          "recorded twice in changelog.toml each refused, "
          "B16 a deleted or corrupted SHA256SUMS on a development tree and in the step 1 freeze, and a repeated "
          "dependency (in every mode, and on a bridge plugin under [plugin] name aiqt) each refused, "
          "D1 one changed byte in an earlier retained archive, D2 a self-test with a NOT RUN row failing (the "
          "verdict helper and the exit self_test_main returns), D3 this tool's own handle reads held to "
          "MAX_READ_BYTES (a file of exactly the bound returned whole), D4 a repeated alias rule an extra rule, D5 "
          "each archive under site/downloads read, and read once, under --check on a development tree after two "
          "cuts and on a release tree, "
          "D6 a reserved name prefix in the [plugin] name or a bridge plugin name, and a digit-leading bridge plugin "
          "name, refused as gen_hooks refuses them, D7 no archive admitted for a plugin added after the newest "
          "release recorded its archives, "
          "D8 the hosted marketplace still read beneath the site/ handle when site/ is swapped for a link after "
          "the open, D9 the skill's hand-set latest alias passing --check above the generated alias block and "
          "failing it after the block, "
          "D10 the two transient states where the site/downloads names gen_skill admits differ from run_write's "
          "each failing --check, "
          "D11 an archive at MAX_READ_BYTES written and read back by --check and a second run, one byte over it "
          "refused before any write by the default run and --check, an oversized write-set file refused, and an "
          "oversized hosted marketplace under --out refused before its directory is made, and an --out write "
          "failure removing the directory it made so the retry succeeds (also when the close of its parent's "
          "descriptor fails after the mkdir), or naming one it cannot remove, and naming one the cleanup removed "
          "before its parent's close failed as removed, "
          "M-R1 a stray passing --check on a development tree and refused by --out, "
          "FP-1 to FP-19 folder parity (a clean pass; a 100755 entry; a name or byte difference; a filter or "
          "working-tree-encoding attribute; a reserved name; a case collision; a missing eol; version needed 45, and "
          "10 no finding of its own; an archive absent from the index or corrupt, a failing git call, a gensrc registry "
          "absent from the index or unparseable there and an absent, unreadable or non-JSON --catalogue each failing "
          "closed; .gitattributes or an archive unmerged in the index, the gensrc registry staged as a symbolic link "
          "and .gitattributes not staged each failing closed), FP-78 VERSION staged at 100755 failing closed, FPW a working copy of "
          "VERSION, the gensrc registry, .gitattributes, a plugin file or an archive missing, changed, unreadable, "
          "a FIFO or a link, or a failing required filter in the working .gitattributes, changing no exit and no "
          "output of FP or --catalogue (each run under a bound of its own, unless a real-time timer is armed "
          "already), FPR no diff-files or hash-object "
          "call, FP-79 to FP-81 the catalogue "
          "refusing a plugin root, a folder above it or a folder inside it committed as a symbolic link, FP-82 the "
          "catalogue path printed escaped (of a FILE that is missing and of one that is not JSON), FPA an uncovered "
          "tracked plugin file, FPB the git states (a staged change judged and "
          "noted, no commit, no work tree, another top level, no git, and --check running both legs), FP-20 to "
          "FP-29 (a forbidden character, a trailing dot, a file that is also a folder, a repeated archive member, "
          "non-zero general purpose flags, a plugin folder the index does not hold, no .gitattributes in the index, "
          "an unstaged .gitattributes change not judged, and an info/attributes that is not empty, is a link or a "
          "folder, or cannot be examined), FP-30 an archive member at 0444, FP-31 to FP-40 the catalogue (a wrong url; "
          "a missing "
          "tag, a tag at an earlier commit, a staged change and a tag naming no commit each exit 2; an entry of "
          "another plugin and an absent hooks entry noted; an entry that is not an object or has no string name), "
          "FP-41 to FP-45 the index judged (a staged release commit passing, one wrong archive byte there, an "
          "unstaged plugin edit not judged, the index equal to HEAD, an archive of an unstaged edit not judged), "
          "FP-55 and "
          "FP-56 the archive read from the index (a wrong staged byte, a rebuilt archive left unstaged), FP-58 to "
          "FP-60 the tagged commit (equal passing, a difference exit 2, untagged noted), FP-61 a name that is not "
          "UTF-8 outside the plugin folders a finding, FP-62 stale stat data passing, FP-63 unset filter and "
          "working-tree-encoding passing, FP-64 an escaped member name, FP-46 to FP-49 "
          "ident in the root file, a nested file and a root macro, and -ident passing, FP-50 to FP-52 a symlink, a "
          "gitlink and an unmerged entry, FP-53 a git call past its bound, FP-54 a blob size that is not an "
          "integer, FPG git output that does not parse (top level, HEAD, entries, blobs and the blob size bound, "
          "check-attr), FPV a git that refuses check-attr --cached, and FPC the catalogue entry judged against the "
          "tag at HEAD (no plugins array, no aiqt entry, a repeated entry), FP-65 to FP-70 VERSION, the marketplace "
          "and gensrc read from the index (an unstaged edit of each changing nothing FP judges, one of VERSION or the "
          "marketplace nothing --catalogue judges, and one of VERSION leaving the parity finding printed under "
          "--check), FP-71 and FP-72 a rewritten 100755 file and newline name leaving the index judged, FP-73 and "
          "FP-74 an "
          "archive staged at 100755 or as a symbolic link, FP-75 and FP-76 a release tag naming a tree or a missing "
          "object, FP-77 a two-line git error printed on one line, FP-83 and FP-84 a symbolic link and a gitlink "
          "at a bare VERSION a finding (also through --check), FP-85 an entry added with intent only failing closed "
          "(two in two plugin folders both named), "
          "FP-86 a corrupt DEFLATE member failing closed, FP-87 a VERSION in the index that does not parse failing "
          "closed, FP-88 the portable-name rules (each refused character but the colon, and a name that is not ASCII, "
          "among them), FP-89 a catalogue entry of "
          "another name with this repository's url or the path of a plugin root a finding, FP-90 the catalogue "
          "refusing an entry added with intent only, at a path HEAD lacks and at an empty file HEAD holds, FP-91 a "
          "gitlink taken out of the index seen under a submodule's ignore = all, FP-92 an attribute line in another "
          "case unsetting nothing under core.ignoreCase, FP-93 and FP-94 an attribute line in another case asking "
          "eol=crlf a finding where core.ignoreCase is true and one asking eol=lf passing, FP-95 a .gitattributes in "
          "other letters where git reads one a finding and one in another folder passing, FP-96 a member name with a "
          "NUL judged whole, FP-97 a core.attributesFile of the repository config not read, FP-98 a pathspec with a star "
          "read literally, FP-99 the portable-name rules on every path of the index (a folder or a file in other "
          "letters beside a plugin folder, also in --catalogue, a dotless i, a case pair, a reserved name and a "
          "trailing dot outside the plugin folders, the console names CONIN$ and CONOUT$ bare, with an ending and as "
          "a folder, also in --catalogue, and names that look alike, COM0 and LPT0 passing), FP-100 a replace ref "
          "changing no byte FP reads, FP-101 two central records at one offset a repeated member with no warning "
          "printed, FP-102 an extra field in a member's central record a finding, FP-103 to FP-107 an archive zipfile "
          "reads as the folder and whose bytes are not the builder's a finding (data past a member's size with and "
          "without the local header changed, the DOS folder bit, an extra field in a local header, an archive "
          "comment), FP-108 to FP-111 corrupt LZMA or Zstandard data, a header offset too large for seek and a "
          "tracked path longer than a zip can name each failing closed, FP-112 and FP-113 a staged rename named by "
          "both its paths (at the tagged commit exit 2, at a development VERSION noted), FP-114 and FP-115 "
          "--no-renames passed in both git calls of each of those two comparisons, FP-116 to FP-118 --catalogue "
          "through the command line (a right file, a wrong one, and one that begins with a hyphen, is empty or is "
          "missing, none writing), FP-119 --check through the command line (a 100755 entry, and a wrong staged archive "
          "byte beside a right working copy), FP-120 a parity leg that cannot judge making --check exit 2, FP-121 the "
          "keys of a judged catalogue entry (a wrong version and an unknown key, each in the skill plugin's entry and in "
          "the hooks plugin's, a null version, a pluginRoot under metadata, every accepted key passing), "
          "FP-122 a git directory or a repository root whose name holds a byte that is not "
          "UTF-8, and a root whose name ends in a newline, FP-123 a release tag present as a loose ref that cannot be "
          "read, FP-124 the forms of a packed release tag, FP-125 the caller's GIT_DIR not reaching git, FP-126 the "
          "repository's graft file not opened, FP-127 a tag at another commit changing nothing, FP-128 a "
          ".gitattributes above a plugin root compared with HEAD, FP-129 ten paths named in a note and the rest "
          "counted, FP-130 the source kind and the hooks plugin's source of a catalogue entry, FP-131 an empty "
          "info/attributes accepted, FP-132 a .gitattributes above a plugin root staged as a symbolic link a finding, "
          "FP-133 a bare VERSION below PACKAGING_FIRST_VERSION judged as a development one (FP comparing no archive, "
          "--catalogue exit 2), FP-134 a --catalogue FILE that repeats a key exit 2, "
          "FP-9 eol unset, and the threshold constant all hold")
    return 0


def _self_test_verdict(failures, not_run):
    """The self-test's exit for its failures and its NOT RUN rows (not_run, the labels in _SELF_TEST_NOT_RUN, each
    naming its own row), printing each: 1 when either is non-empty, else 0. A NOT RUN row is never a pass (row D2)."""
    for label in not_run:
        print("NOT RUN: {}".format(label))
    if not failures and not not_run:
        return 0
    print("SELF-TEST FAIL:")
    for f in failures:
        print("  - " + f)
    for label in not_run:
        print("  - NOT RUN: {}; coverage that did not run FAILS the self-test".format(label))
    return 1


def _self_test_cases(tmp, expect, gen_skill):
    v = _FX_V
    a_rel, h_rel = archive_rel("aiqt", v), archive_rel("aiqt-hooks", v)

    # T1 determinism: different roots, mtimes and modes give identical bytes.
    r1 = _fx_tree(tmp / "t1a")
    r2 = _fx_tree(tmp / "t1b")
    for dirpath, _d, files in os.walk(r2 / "plugin"):
        for f in files:
            os.chmod(Path(dirpath) / f, 0o600)
            os.utime(Path(dirpath) / f, (2000000000, 2000000000))
    cov1, cov2 = gensrc_coverage(r1), gensrc_coverage(r2)
    expect("T1", build_archive(r1, "plugin/aiqt-hooks", cov1) == build_archive(r2, "plugin/aiqt-hooks", cov2),
           "two builds with different mtimes and modes must give identical bytes")
    # T1 umask (plan 3.1): trees created under umask 077 and 000 (so their files carry modes 0600 and 0666)
    # build to the same bytes as the default tree.
    for mask in (0o077, 0o000):
        old = os.umask(mask)
        try:
            ru = _fx_tree(tmp / "t1-umask-{:03o}".format(mask))
            blob = build_archive(ru, "plugin/aiqt-hooks", gensrc_coverage(ru))
        finally:
            os.umask(old)
        expect("T1", blob == build_archive(r1, "plugin/aiqt-hooks", cov1),
               "a tree written under umask {:03o} must build to identical bytes".format(mask))

    # T2 byte layout: equal to the gen_skill byte-level oracle.
    members = collect_members(r1, "plugin/aiqt-hooks", cov1)
    expect("T2", build_archive(r1, "plugin/aiqt-hooks", cov1) == gen_skill._contract_zip(members),
           "the archive must equal gen_skill._contract_zip(members)")

    # T3 root layout: no directory entries, the manifest at the top with no prefix directory.
    with zipfile.ZipFile(io.BytesIO(build_archive(r1, "plugin/aiqt", cov1))) as zf:
        names = zf.namelist()
    expect("T3", MANIFEST_MEMBER in names and not any(n.endswith("/") for n in names)
           and not any(n.startswith("aiqt/") or n.startswith("plugin/") for n in names),
           "the plugin root must be the zip top with no directory entries (got {})".format(names))

    # T4 members: each unsafe entry is exit 2, writes nothing, and is refused for its own reason (one row per
    # refusal kind, so a removed branch that another later step would still trip goes red here).
    def t4(label, mutate, reason):
        r = _fx_tree(tmp / ("t4-" + label))
        mutate(r)
        err = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(err):
            rc = run_write(r)
        expect("T4", rc == 2 and not (r / a_rel).exists() and not (r / h_rel).exists() and reason in err.getvalue(),
               "a {} member must be exit 2 writing nothing, refused as {!r} (got exit {}: {!r})".format(
                   label, reason, rc, err.getvalue()[-200:]))

    t4("stray", lambda r: (r / "plugin/aiqt/stray.txt").write_text("x"), "is covered by no .aiqt/gensrc.json")
    t4("symlink", lambda r: os.symlink("LICENSE", r / "plugin/aiqt/skills/aiqt/link.md"), "is a symlink")
    t4("dir-symlink", lambda r: os.symlink(".", r / "plugin/aiqt/skills/aiqt/loop"), "is a symlink")
    t4("hardlink", lambda r: os.link(r / "plugin/aiqt/LICENSE", r / "plugin/aiqt/skills/aiqt/hard.md"),
       "is a hard link")
    t4("fifo", lambda r: os.mkfifo(r / "plugin/aiqt/skills/aiqt/pipe.md"), "is not a regular file")
    t4("non-ascii", lambda r: (r / "plugin/aiqt/skills/aiqt/café.md").write_text("x"), "is not ASCII")
    t4("backslash", lambda r: (r / "plugin/aiqt/skills/aiqt/a\\b.md").write_text("x"),
       "holds a backslash or a colon")
    t4("colon", lambda r: (r / "plugin/aiqt/skills/aiqt/a:b.md").write_text("x"), "holds a backslash or a colon")
    # A `..`, `.` or empty component cannot be created on disk, so name_problem is asserted directly.
    for bad in ("skills/../x.md", "skills/./x.md", "skills//x.md", "/skills/x.md"):
        expect("T4", name_problem(bad) == "has an empty, `.` or `..` component",
               "member name {!r} must be refused as an empty, `.` or `..` component".format(bad))
    expect("T4", name_problem("skills/aiqt/SKILL.md") is None, "a plain member name must be accepted")

    # M-R1: --check on a development tree builds no archive, so it runs no member walk and passes a T4 stray
    # that --out, which walks every plugin root, refuses (exit 2).
    r = _fx_tree(tmp / "m-r1", tree_version="1.1.1-dev\n")
    (r / "plugin/aiqt/stray.txt").write_text("x\n", encoding="utf-8")
    rc, out, err = _captured(run_check, r)
    expect("M-R1", rc == 0, "--check on a development tree must pass a stray it does not walk (exit {}: {!r})".format(
        rc, (out + err)[-300:]))
    rc, out, err = _captured(run_out, r, tmp / "m-r1-out")
    expect("M-R1", rc == 2 and "a stray" in out + err,
           "--out on a development tree must refuse a stray (exit 2) naming 'a stray' (exit {}: {!r})".format(
               rc, (out + err)[-300:]))

    # T5 identity.
    r = _fx_tree(tmp / "t5-version", plugin_version="1.1.0")
    (r / ".claude-plugin/marketplace.json").write_text(_fx_marketplace(v))
    expect("T5", _quiet(run_write, r) == 2, "a plugin.json version other than the release must be exit 2")
    r = _fx_tree(tmp / "t5-name")
    (r / "plugin/aiqt/.claude-plugin/plugin.json").write_text(_fx_manifest("other", v))
    expect("T5", _quiet(run_write, r) == 2, "a plugin.json name other than the entry must be exit 2")
    expect("T5", identity_problems({"name": "aiqt"}, {"name": "aiqt"}, "plugin/aiqt", v) != [],
           "a plugin.json with no version must be a problem")

    # T6 dependency.
    for label, deps in (("foreign", ["aiqt@other"]), ("unknown", ["nope"]),
                        ("range", [{"name": "aiqt", "version": ">=1.0.0"}])):
        r = _fx_tree(tmp / ("t6-" + label), deps=deps)
        expect("T6", _quiet(run_write, r) == 2, "a {} dependency must be exit 2".format(label))
    # One call per form, since one list naming the sibling twice is a repeat (B16).
    for form in ("aiqt", {"name": "aiqt", "version": v}):
        expect("T6", dependency_problems({"dependencies": [form]}, "aiqt-hooks", "mk", ["aiqt", "aiqt-hooks"], v) == [],
               "a bare or exactly pinned dependency on the sibling plugin must pass ({!r})".format(form))

    # T15 skill placement: in a clean tree the hooks archive carries no skills/ member while the skill plugin's
    # carries skills/aiqt/SKILL.md; a hooks plugin that still carries skills/aiqt/SKILL.md (a gensrc tree target
    # covering it, as before the hooks plugin dropped its copy) is exit 2 writing nothing, refused naming the
    # member. Red when the fixture puts the skill back in the hooks plugin, or the gate is reverted out of
    # build_archives.
    r = _fx_tree(tmp / "t15-clean")
    cov = gensrc_coverage(r)
    with zipfile.ZipFile(io.BytesIO(build_archive(r, "plugin/aiqt-hooks", cov))) as zf:
        hooks_names = zf.namelist()
    with zipfile.ZipFile(io.BytesIO(build_archive(r, "plugin/aiqt", cov))) as zf:
        skill_names = zf.namelist()
    expect("T15", not any(n.split("/")[0] == "skills" for n in hooks_names) and "skills/aiqt/SKILL.md" in skill_names,
           "the hooks archive must carry no skills/ member and the skill archive skills/aiqt/SKILL.md (got {} and "
           "{})".format(hooks_names, skill_names))
    r = _fx_tree(tmp / "t15-hooks-skill")
    (r / "plugin/aiqt-hooks/skills/aiqt").mkdir(parents=True, exist_ok=True)
    (r / "plugin/aiqt-hooks/skills/aiqt/SKILL.md").write_text("# skill\n", encoding="utf-8")
    gensrc = json.loads((r / ".aiqt/gensrc.json").read_text(encoding="utf-8"))
    gensrc["generated"].append({"kind": "tree", "target": "plugin/aiqt-hooks/skills/"})
    (r / ".aiqt/gensrc.json").write_text(json.dumps(gensrc), encoding="utf-8")
    err = io.StringIO()
    with redirect_stdout(io.StringIO()), redirect_stderr(err):
        rc = run_write(r)
    expect("T15", rc == 2 and not (r / a_rel).exists() and not (r / h_rel).exists()
           and "plugin aiqt-hooks: the archive carries 1 under skills/ (skills/aiqt/SKILL.md)" in err.getvalue(),
           "a hooks plugin carrying skills/aiqt/SKILL.md must be exit 2 writing nothing, naming the member (got exit "
           "{}: {!r})".format(rc, err.getvalue()[-300:]))
    # T15 under --check: a development tree builds no archive, so the stray skills directory in the hooks plugin
    # that --out refuses is a --check finding by itself (exit 1, naming it); a clean development tree still
    # passes (T11). Red when skill_dir_problems is reverted out of run_check (the development tree then passes).
    r = _fx_tree(tmp / "t15-check-dev", tree_version="1.1.1-dev\n")
    (r / "plugin/aiqt-hooks/skills/aiqt").mkdir(parents=True, exist_ok=True)
    (r / "plugin/aiqt-hooks/skills/aiqt/SKILL.md").write_text("# skill\n", encoding="utf-8")
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(io.StringIO()):
        rc = run_check(r)
    expect("T15", rc == 1 and "T15 plugin aiqt-hooks: plugin/aiqt-hooks/skills exists" in out.getvalue(),
           "--check on a development tree with a stray plugin/aiqt-hooks/skills must be exit 1 naming it (got exit "
           "{}: {!r})".format(rc, out.getvalue()[-300:]))
    r = _fx_tree(tmp / "t15-check-file", tree_version="1.1.1-dev\n")
    (r / "plugin/aiqt-hooks/skills").write_text("x", encoding="utf-8")
    expect("T15", _quiet(run_check, r) == 1, "--check must fail on a file named skills in the hooks plugin root")

    # A released tree for T7..T13.
    rel = _released_tree(tmp / "rel")
    expect("T11", rel is not None, "the release state must write the archives and, once recorded, the catalog")
    if rel is None:
        return
    expect("T11", _quiet(run_check, rel) == 0, "a clean released tree must pass --check")
    catalog = parse_catalog((rel / "site/marketplace.json").read_bytes())
    good_src = catalog["plugins"][0]["source"]

    # T7 sources.
    for label, src in (("relative", "./plugin/aiqt"),
                       ("http", dict(good_src, url=good_src["url"].replace("https:", "http:"))),
                       ("wrong-version", dict(good_src, url=archive_url("aiqt", "1.1.2"))),
                       ("bad-sha", dict(good_src, sha256="Z" * 64))):
        bad = json.loads(json.dumps(catalog))
        bad["plugins"][0]["source"] = src
        expect("T7", any(f.startswith("T7") for f in catalog_source_problems(bad, v)),
               "a {} source must be a T7 problem".format(label))
    bad = json.loads(json.dumps(catalog))
    bad["plugins"][0]["source"] = dict(good_src, url=good_src["url"].replace("https:", "http:"))
    r = _released_tree(tmp / "t7-check")
    (r / "site/marketplace.json").write_text(json.dumps(bad, indent=2) + "\n")
    expect("T7", _quiet(run_check, r) == 1, "an http source in the hosted marketplace must fail --check")
    # T7 hosted names: a hosted plugin entry name that is a list, a mapping or a number is malformed input, refused
    # by parse_catalog (exit 2, the normal refusal line naming the type), never a traceback; in the release state
    # (T7, T8, T10, N3) and in the development state (T7 and T8 through catalog_version). Red when the refusal is
    # removed: the run then no longer gives this exit 2 refusal line (catalog_digest_problems reports a non-string
    # name as a T8 finding instead, and the B12 hosted-list-name row expects this refusal too).
    for state in ("release", "dev"):
        for shape, value in (("list", ["aiqt"]), ("mapping", {"n": 1}), ("number", 7)):
            r = _released_tree(tmp / "t7-name-{}-{}".format(state, shape))
            if r is None:
                expect("T7", False, "the {} {} hosted name fixture could not be built".format(state, shape))
                continue
            if state == "dev":
                (r / "VERSION").write_text("1.1.2-dev\n")
            hosted = json.loads((r / "site/marketplace.json").read_text(encoding="utf-8"))
            hosted["plugins"][0]["name"] = value
            (r / "site/marketplace.json").write_text(json.dumps(hosted, indent=2) + "\n", encoding="utf-8")
            err = io.StringIO()
            try:
                with redirect_stdout(io.StringIO()), redirect_stderr(err):
                    rc = run_check(r)
            except Exception as exc:  # an escaped error is the failure this row guards against
                rc = "raised {}".format(type(exc).__name__)
            want = ("error: the hosted marketplace has a plugin entry name that is not a string ({}); "
                    "fail-closed".format(type(value).__name__))
            expect("T7", rc == 2 and err.getvalue().strip() == want,
                   "a hosted plugin name that is a {} must be refused under --check in the {} state with exit 2 and "
                   "{!r} (got {}: {!r})".format(shape, state, want, rc, err.getvalue()[-200:]))

    # T8 digest coupling: one flipped archive byte.
    r = _released_tree(tmp / "t8")
    data = bytearray((r / a_rel).read_bytes())
    data[-30] ^= 0x01
    (r / a_rel).write_bytes(bytes(data))
    disk = {"aiqt": sha256_hex(bytes(data)), "aiqt-hooks": sha256_hex((r / h_rel).read_bytes())}
    expect("T8", any(f.startswith("T8") for f in catalog_digest_problems(catalog, disk, "the archive bytes")),
           "a flipped archive byte must be a T8 marketplace digest mismatch")
    (r / "VERSION").write_text("1.1.2-dev\n")
    expect("T8", _quiet(run_check, r) == 1, "a flipped archive byte must fail --check after the reopening")

    # C3' record-derived plugin set for the hosted catalogue legs: after the reopening the repository marketplace
    # drops aiqt-hooks while the hosted catalogue still names the 1.1.1 release of both plugins; that release's
    # own record decides its plugin set, so --check passes.
    r = _released_tree(tmp / "c3-dropped")
    (r / "VERSION").write_text("1.1.2-dev\n")
    one = json.loads(_fx_marketplace(v))
    one["plugins"] = one["plugins"][:1]
    (r / ".claude-plugin/marketplace.json").write_text(json.dumps(one, indent=2) + "\n")
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        rc = run_check(r)
    expect("C3'", rc == 0, "a -dev tree whose marketplace dropped a plugin the hosted 1.1.1 catalogue and record "
           "name must pass --check (got exit {}: {})".format(rc, " ".join(out.getvalue().split())[:300]))
    # A hosted catalogue whose release records no plugin archive is a T8 finding naming that.
    r = _released_tree(tmp / "c3-empty")
    (r / "VERSION").write_text("1.1.2-dev\n")
    (r / "changelog.toml").write_text(_fx_changelog([("1.0.5", None), (v, {skill_archive_name(v): "a" * 64})]),
                                      encoding="utf-8")
    out = io.StringIO()
    with redirect_stdout(out), redirect_stderr(out):
        rc = run_check(r)
    expect("C3'", rc == 1 and "T8 release {} records no plugin archive".format(v) in out.getvalue(),
           "a hosted catalogue whose release records no plugin archive must be the T8 finding 'records no plugin "
           "archive' (got exit {}: {})".format(rc, " ".join(out.getvalue().split())[:300]))
    # recorded_plugins reads parse_releases' (version, artifacts) pairs; check_artifact_checksums' dict entries
    # would unpack to their two key names and give an empty set, so they are refused (exit 2), never empty.
    pairs = load_releases(_released_tree(tmp / "c3-shape"))
    expect("C3'", recorded_plugins(pairs, v) == ("aiqt", "aiqt-hooks"),
           "recorded_plugins must read both plugins from the 1.1.1 record (got {})".format(recorded_plugins(pairs, v)))
    try:
        got = recorded_plugins([{"version": ver, "artifacts": arts} for ver, arts in pairs], v)
    except BuildError:
        got = "refused"
    expect("C3'", got == "refused", "recorded_plugins given dict entries must raise BuildError (got {!r})".format(got))
    # parse_archive is the one parse recorded_plugins uses; it must round-trip archive_name for every plugin
    # name and refuse every other download name.
    for p in ("aiqt", "aiqt-hooks", "aiqt-enforcement"):
        expect("C3'", parse_archive(archive_name(p, v)) == (p, v),
               "parse_archive must round-trip archive_name({!r}, {!r})".format(p, v))
    for name in (skill_archive_name(v), SKILL_LATEST_NAME, latest_name("aiqt"), "aiqt-instructions.md",
                 "SHA256SUMS", "aiqt-skill-1.0.6.zip"):
        expect("C3'", parse_archive(name) is None, "parse_archive must refuse {!r}".format(name))
    # A published release is judged against its own record, never another's: two armed releases whose plugin sets
    # differ (1.1.1 records aiqt-old, 1.1.2 drops it) each give back exactly their own set.
    two = [("1.0.5", None)] + [
        (rv, {"site/downloads/" + archive_name(p, rv): "sha256:" + "a" * 64 for p in ps})
        for rv, ps in (("1.1.1", ("aiqt", "aiqt-hooks", "aiqt-old")), ("1.1.2", ("aiqt", "aiqt-hooks")))]
    for rv, want in (("1.1.1", ("aiqt", "aiqt-hooks", "aiqt-old")), ("1.1.2", ("aiqt", "aiqt-hooks"))):
        expect("C3'", recorded_plugins(two, rv) == want,
               "recorded_plugins must read release {}'s own set {} from two armed releases (got {})".format(
                   rv, want, recorded_plugins(two, rv)))
    expect("C3'", newest_recorded_release(recorded_archives(two)) == "1.1.2",
           "newest_recorded_release must be 1.1.2 (got {!r})".format(newest_recorded_release(recorded_archives(two))))

    # C3' rollback: with two armed releases on disk (1.1.1, then 1.1.2) the development tree's hosted marketplace
    # must name 1.1.2; left at or rolled back to the retained 1.1.1 it is a T7 finding (exit 1), not judged against
    # 1.1.1's own record and passed.
    r = _released_tree(tmp / "c3-rollback")
    hosted_old = (r / "site/marketplace.json").read_bytes() if r is not None else b""
    v2 = "1.1.2"
    names_all = [archive_name(p, rv) for rv in (v, v2) for p in ("aiqt", "aiqt-hooks")]
    rolled = None
    if r is not None:
        old_digests = {n: sha256_hex((r / "site/downloads" / n).read_bytes()) for n in names_all[:2]}
        own2, allow2 = _fx_lists(names_all)
        (r / ".aiqt/core/ownership.toml").write_text(own2, encoding="utf-8")
        (r / "tools/check_portability.py").write_text(allow2, encoding="utf-8")
        (r / "VERSION").write_text(v2 + "\n", encoding="utf-8")
        (r / ".claude-plugin/marketplace.json").write_text(_fx_marketplace(v2), encoding="utf-8")
        (r / "plugin/aiqt/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt", v2), encoding="utf-8")
        (r / "plugin/aiqt-hooks/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt-hooks", v2, ["aiqt"]),
                                                                        encoding="utf-8")
        if _quiet(run_write, r) == 0:
            new_digests = {n: sha256_hex((r / "site/downloads" / n).read_bytes()) for n in names_all[2:]}
            (r / "changelog.toml").write_text(_fx_changelog([("1.0.5", None), (v, old_digests), (v2, new_digests)]),
                                              encoding="utf-8")
            if _quiet(run_write, r) == 0:
                (r / "VERSION").write_text("1.1.3-dev\n", encoding="utf-8")
                rolled = r
    expect("C3'", rolled is not None and _quiet(run_check, rolled) == 0,
           "a development tree after two packaging releases, its hosted marketplace at the newest, must pass --check")
    if rolled is not None:
        (rolled / "site/marketplace.json").write_bytes(hosted_old)
        rc, out, err = _captured(run_check, rolled)
        want = "T7 the hosted marketplace names release {}, not {}".format(v, v2)
        expect("C3'", rc == 1 and want in out,
               "a hosted marketplace rolled back to the retained release {} must be the finding {!r} (exit {}: "
               "{!r})".format(v, want, rc, (out + err)[-300:]))
        # A later packaging release whose [release.artifacts] table records no plugin archive is not skipped
        # (a packaging release always records them), so a hosted marketplace still at the earlier release is T7; and
        # a plugin archive of its own release recorded with a value that is not sha256 and 64 hex is exit 2.
        (rolled / "changelog.toml").write_text(
            _fx_changelog([("1.0.5", None), (v, old_digests), (v2, {})]), encoding="utf-8")
        rc, out, err = _captured(run_check, rolled)
        expect("C3'", rc == 1 and want in out,
               "a later armed release recording no plugin archive must leave the hosted marketplace at {} the finding "
               "{!r} (exit {}: {!r})".format(v, want, rc, (out + err)[-300:]))
        bad = {archive_name(p, v2): "not-hex" for p in ("aiqt", "aiqt-hooks")}
        (rolled / "changelog.toml").write_text(
            _fx_changelog([("1.0.5", None), (v, old_digests), (v2, bad)]), encoding="utf-8")
        rc, out, err = _captured(run_check, rolled)
        want_bad = "release {} records site/downloads/{} as 'sha256:not-hex', not sha256 and 64 lowercase hex".format(
            v2, archive_name("aiqt-hooks", v2))
        expect("C3'", rc == 2 and want_bad in err,
               "a malformed plugin archive digest must be exit 2 naming {!r} (exit {}: {!r})".format(
                   want_bad, rc, (out + err)[-300:]))
        # Red without the partial-record finding (the state then fails only through T7 against VERSION's own
        # incomplete record): in the release state of 1.1.2, a table recording 1.1.2's aiqt archive but not its
        # aiqt-hooks archive is named as the incomplete record (exit 1).
        (rolled / "VERSION").write_text(v2 + "\n", encoding="utf-8")
        part = {n: d for n, d in new_digests.items() if n == archive_name("aiqt", v2)}
        (rolled / "changelog.toml").write_text(
            _fx_changelog([("1.0.5", None), (v, old_digests), (v2, part)]), encoding="utf-8")
        rc, out, err = _captured(run_check, rolled)
        want_part = ("release {} records a plugin archive but not one for every plugin of the repository marketplace "
                     "(missing: aiqt-hooks)".format(v2))
        expect("C3'", rc == 1 and want_part in out,
               "a partial plugin archive record of VERSION must be the finding {!r} (exit {}: {!r})".format(
                   want_part, rc, (out + err)[-300:]))

    # T9 no cycle: rebuilding after writing the catalog gives identical bytes; a marketplace.json member
    # is refused.
    expect("T9", build_archive(rel, "plugin/aiqt", gensrc_coverage(rel)) == (rel / a_rel).read_bytes(),
           "rebuilding after the catalog is written must give identical bytes")
    r = _fx_tree(tmp / "t9-member")
    (r / "plugin/aiqt/skills/aiqt/marketplace.json").write_text("{}")
    expect("T9", _quiet(run_write, r) == 2, "a marketplace.json member must be exit 2")

    # T10 single source.
    mp = load_repo_marketplace(rel)
    shifted = json.loads(json.dumps(catalog))
    shifted["plugins"][0]["description"] = "changed"
    expect("T10", catalog_shape_problems(shifted, mp) != [], "a hosted copy differing outside source is drift")
    r = _released_tree(tmp / "t10-check")
    (r / ".claude-plugin/marketplace.json").write_text(_fx_marketplace(v, description="changed"))
    expect("T10", any(f.startswith("T10") for f in
                      catalog_shape_problems(parse_catalog((r / "site/marketplace.json").read_bytes()),
                                             load_repo_marketplace(r))),
           "a repository marketplace that moved must differ from the hosted copy")

    # N3 hosted version alignment (packaging change 6), at VERSION 1.1.1 with the release recorded. T7, T10 and
    # the render drift also fail these trees, so each row asserts the N3 finding itself, not the exit alone.
    def n3_check(r):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            rc = run_check(r)
        return rc, [line.strip() for line in out.getvalue().split("\n") if line.strip().startswith("N3 ")]

    def n3_mutate(r, mutate):
        hosted = parse_catalog((r / "site/marketplace.json").read_bytes())
        mutate(hosted["plugins"][0])
        (r / "site/marketplace.json").write_text(json.dumps(hosted, indent=2) + "\n")

    for label, mutate, reason in (
            ("entry", lambda e: e.__setitem__("version", "1.1.0"), "entry version '1.1.0' is not VERSION 1.1.1"),
            ("url-segment", lambda e: e["source"].__setitem__(
                "url", SITE_ORIGIN + "/downloads/plugins/1.1.0/" + archive_name("aiqt", v)),
             "names version 1.1.0 in its path, not VERSION 1.1.1"),
            ("archive-name", lambda e: e["source"].__setitem__("url", archive_url("aiqt", "1.1.0")),
             "archive name {!r} is not {}".format(archive_name("aiqt", "1.1.0"), archive_name("aiqt", v)))):
        r = _released_tree(tmp / ("n3-" + label))
        n3_mutate(r, mutate)
        rc, lines = n3_check(r)
        expect("N3", rc == 1 and any(reason in line for line in lines),
               "a hosted {} at 1.1.0 under VERSION 1.1.1 must fail --check with an N3 finding {!r} (got exit {}: "
               "{})".format(label, reason, rc, lines))
    rc, lines = n3_check(rel)
    expect("N3", rc == 0 and lines == [], "a clean released tree must give no N3 finding (got {})".format(lines))
    # The dev skip: the same stale entry under VERSION 1.1.2-dev gives no N3 finding. The entry version
    # 1.1.0 disagrees with the release 1.1.1 the hosted URLs name, so N4 (hosted_entry_problems) names it instead
    # (exit 1).
    r = _released_tree(tmp / "n3-dev")
    n3_mutate(r, lambda e: e.__setitem__("version", "1.1.0"))
    (r / "VERSION").write_text("1.1.2-dev\n")
    rc, out, _err = _captured(run_check, r)
    lines = [line.strip() for line in out.split("\n") if line.strip().startswith("N3 ")]
    want = "N4 hosted plugin 'aiqt': entry version '1.1.0' is not release 1.1.1"
    expect("N3", rc == 1 and lines == [] and want in out, "N3 must skip on an X.Y.Z-dev VERSION while N4 names the "
           "stale entry {!r} (got exit {}: {})".format(want, rc, out[-300:]))
    # Before the record (the step 1 freeze of 1.1.2): the archives are written, the hosted file still names
    # 1.1.1, and N3 does not refuse that state.
    names2 = [archive_name(p, ver) for ver in (v, "1.1.2") for p in ("aiqt", "aiqt-hooks")]
    r = _released_tree(tmp / "n3-freeze")
    (r / "VERSION").write_text("1.1.2\n")
    (r / ".claude-plugin/marketplace.json").write_text(_fx_marketplace("1.1.2"))
    (r / "plugin/aiqt/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt", "1.1.2"))
    (r / "plugin/aiqt-hooks/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt-hooks", "1.1.2", ["aiqt"]))
    own, allow = _fx_lists(names2)
    (r / ".aiqt/core/ownership.toml").write_text(own)
    (r / "tools/check_portability.py").write_text(allow)
    wrote = _quiet(run_write, r)
    rc, lines = n3_check(r)
    expect("N3", wrote == 0 and rc == 0 and lines == [],
           "a 1.1.2 freeze before its record, with the hosted file at 1.1.1, must pass --check with no N3 finding "
           "(got write exit {}, check exit {}: {})".format(wrote, rc, lines))

    # T11 lifecycle.
    r = _fx_tree(tmp / "t11-dev", tree_version="1.1.1-dev\n")
    expect("T11", _quiet(run_write, r) == 0 and not (r / "site/downloads").exists(),
           "the development state must write nothing")
    expect("T11", _quiet(run_check, r) == 0, "a development tree with no release must pass --check")
    r = _released_tree(tmp / "t11-overwrite")
    (r / "plugin/aiqt/skills/aiqt/SKILL.md").write_text("# changed after the cut\n")
    expect("T11", _quiet(run_write, r) == 2, "overwriting a recorded release with other bytes must be exit 2")
    r = _released_tree(tmp / "t11-orphan")
    (r / "VERSION").write_text("1.1.2-dev\n")
    (r / "site/downloads" / archive_name("aiqt", "1.0.9")).write_bytes(b"x")
    expect("T11", any(f.startswith("T11") for f in
                      lifecycle_problems(archives_on_disk(r), recorded_archives(load_releases(r)), None,
                                         ["aiqt", "aiqt-hooks"])),
           "an orphan archive must be a T11 finding")
    expect("T11", _quiet(run_check, r) == 1, "an orphan archive must fail --check")
    r = _released_tree(tmp / "t11-missing")
    (r / "VERSION").write_text("1.1.2-dev\n")
    (r / h_rel).unlink()
    expect("T11", any(f.startswith("T11") for f in
                      lifecycle_problems(archives_on_disk(r), recorded_archives(load_releases(r)), None,
                                         ["aiqt", "aiqt-hooks"])),
           "a missing retained archive must be a T11 finding")
    expect("T11", _quiet(run_check, r) == 1, "a missing retained archive must fail --check")

    # T11 write set: a stale temporary beside the second archive is exit 2 (never a traceback), the first
    # archive is not left written, and the stale temporary is left alone.
    names = [archive_name("aiqt", v), archive_name("aiqt-hooks", v)]
    r = _fx_tree(tmp / "t11-stale-tmp", listed=names)
    stale = r / (h_rel + TMP_SUFFIX)
    stale.parent.mkdir(parents=True, exist_ok=True)
    stale.write_bytes(b"stale")
    try:
        rc = _quiet(run_write, r)
    except Exception as exc:  # an escaped error is the failure this row guards against
        rc = "raised {}".format(type(exc).__name__)
    expect("T11", rc == 2 and not (r / a_rel).exists() and not (r / h_rel).exists()
           and not (r / (a_rel + TMP_SUFFIX)).exists() and stale.read_bytes() == b"stale",
           "a stale temporary must be exit 2 leaving no archive and no temporary of this run (got {})".format(rc))
    # A rename failure in phase 2 removes the new file already renamed (it did not exist before).
    global _REPLACE
    calls = []

    def failing_replace(src, dst, dir_fd):
        calls.append(dst)
        if len(calls) == 2:
            raise OSError("injected rename failure")
        _replace_beneath(src, dst, dir_fd)

    r = _fx_tree(tmp / "t11-rename", listed=names)
    saved_replace = _REPLACE
    _REPLACE = failing_replace
    try:
        try:
            rc = _quiet(run_write, r)
        except Exception as exc:
            rc = "raised {}".format(type(exc).__name__)
    finally:
        _REPLACE = saved_replace
    leftovers = [p for p in (r / "site/downloads").iterdir()] if (r / "site/downloads").is_dir() else []
    expect("T11", rc == 2 and len(calls) == 2 and leftovers == [],
           "a failed second rename must be exit 2 with the first archive rolled back and no temporary left "
           "(got {}, left {})".format(rc, sorted(p.name for p in leftovers)))

    # A rename failure after an existing file was renamed over: the earlier file gets its earlier bytes back
    # through the restore write, the new file is removed, and the message says rolled back.
    def ws_case(label, restore):
        global _REPLACE, _RESTORE
        d = tmp / ("t11-ws-" + label)
        d.mkdir()
        old, new = d / "old.txt", d / "new.txt"
        old.write_bytes(b"earlier")
        calls.clear()
        saved = (_REPLACE, _RESTORE)
        _REPLACE, _RESTORE = failing_replace, restore
        try:
            try:
                write_set(d, {old.name: b"this run", new.name: b"n"})
                err = None
            except WriteSetError as exc:
                err = exc
            except Exception as exc:
                err = "raised {}".format(type(exc).__name__)
        finally:
            _REPLACE, _RESTORE = saved
        return d, old, new, err

    d, old, new, err = ws_case("restored", _RESTORE)
    expect("T11", isinstance(err, WriteSetError) and old.read_bytes() == b"earlier" and not new.exists()
           and sorted(p.name for p in d.iterdir()) == ["old.txt"] and "rolled back" in str(err)
           and "nothing written" not in failure_text(err),
           "a failed rename after an existing file must restore its earlier bytes, remove the new file and "
           "every temporary, and say rolled back (got {!r})".format(err))

    def failing_restore(name, data, dir_fd):
        raise OSError("injected restore failure")

    d, old, new, err = ws_case("restore-fails", failing_restore)
    expect("T11", isinstance(err, WriteSetError) and old.read_bytes() == b"this run" and not new.exists()
           and "rollback incomplete" in str(err) and "{} could not be restored".format(old) in str(err)
           and "nothing written" not in failure_text(err),
           "a failed restore write must be named as an incomplete rollback, never as nothing written "
           "(got {!r})".format(err))

    # The write set's close-out of its directory descriptors: with two directories (a/ and b/), the first
    # directory's close fails the way close(2) documents (the number released, then EIO). Every directory
    # descriptor must still be closed exactly once, and the first error kept: the WriteSetError of a failed rename
    # (its rollback message intact), or, when every rename succeeded, a WriteSetError that says the files were
    # renamed into place. Red when write_set closes them in a loop of raw closes (the first failing close aborts it).
    def ws_close_case(label, replace):
        global _REPLACE
        d = tmp / ("t11-close-" + label)
        (d / "a").mkdir(parents=True)
        (d / "b").mkdir()
        opened, closes = [], []
        real_open_dir, real_close = globals()["_open_dir"], os.close

        def open_dir_spy(*args, **kwargs):
            fd = real_open_dir(*args, **kwargs)
            opened.append(fd)
            return fd

        def close_spy(fd):
            if fd in opened:
                closes.append(fd)
                real_close(fd)
                if fd == opened[0]:
                    raise OSError(errno.EIO, "self-test injected close failure")
                return
            real_close(fd)
        saved = _REPLACE
        globals()["_open_dir"], os.close, _REPLACE = open_dir_spy, close_spy, replace
        try:
            try:
                write_set(d, {"a/x.txt": b"x", "b/y.txt": b"y"})
                got = None
            except Exception as exc:  # noqa: BLE001  every outcome is judged below
                got = exc
        finally:
            globals()["_open_dir"], os.close, _REPLACE = real_open_dir, real_close, saved
        return d, opened, closes, got

    def ws_fail_second(src, dst, dir_fd):
        if dst == "y.txt":
            raise OSError("injected rename failure")
        _replace_beneath(src, dst, dir_fd)

    d, opened, closes, got = ws_close_case("in-flight", ws_fail_second)
    expect("T11", len(opened) == 2 and sorted(closes) == sorted(opened) and type(got) is WriteSetError
           and "rolled back" in str(got) and not (d / "a" / "x.txt").exists(),
           "a failing directory close while a WriteSetError is in flight must close every directory descriptor "
           "once and keep the WriteSetError (opened {}, closed {}, got {!r})".format(opened, closes, got))
    d, opened, closes, got = ws_close_case("normal", _replace_beneath)
    expect("T11", len(opened) == 2 and sorted(closes) == sorted(opened) and type(got) is WriteSetError
           and "renamed into place" in str(got) and (d / "a" / "x.txt").read_bytes() == b"x"
           and (d / "b" / "y.txt").read_bytes() == b"y",
           "a failing directory close after every rename must close every directory descriptor once and say the "
           "files were renamed into place (opened {}, closed {}, got {!r})".format(opened, closes, got))

    # The derived run of a release (the second run): the archives and site/_redirects already exist. A
    # failure at the last rename leaves the archives and site/_redirects with their earlier bytes, removes the
    # new marketplace and SHA256SUMS, leaves no temporary, and reports a rollback, not nothing written.
    r = _fx_tree(tmp / "t11-derived", listed=names)
    first = _quiet(run_write, r)
    digests = {n: sha256_hex((r / "site/downloads" / n).read_bytes()) for n in names} if first == 0 else {}
    (r / "changelog.toml").write_text(_fx_changelog([("1.0.5", None), (v, digests)]), encoding="utf-8")
    kept = ("site/_redirects", a_rel, h_rel)
    earlier = {rel_: (r / rel_).read_bytes() for rel_ in kept if (r / rel_).is_file()}
    calls.clear()

    def failing_last_replace(src, dst, dir_fd):
        calls.append(dst)
        if dst == "_redirects":
            raise OSError("injected rename failure")
        _replace_beneath(src, dst, dir_fd)

    err = io.StringIO()
    saved_replace = _REPLACE
    _REPLACE = failing_last_replace
    try:
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(err):
                rc = run_write(r)
        except Exception as exc:
            rc = "raised {}".format(type(exc).__name__)
    finally:
        _REPLACE = saved_replace
    temps = [p.name for p in (r / "site").rglob("*" + TMP_SUFFIX)]
    expect("T11", first == 0 and rc == 2 and len(calls) == 5 and len(earlier) == 3
           and all((r / rel_).read_bytes() == data for rel_, data in earlier.items())
           and not (r / "site/marketplace.json").exists() and not (r / "site/downloads/SHA256SUMS").exists()
           and temps == [] and "rolled back" in err.getvalue() and "nothing written" not in err.getvalue(),
           "a failed rename in the derived run must leave the earlier files as they were and report a rollback "
           "(got {}, {} renames, temporaries {}: {!r})".format(rc, len(calls), temps, err.getvalue()[-200:]))

    # T14 skill archive and alias: SHA256SUMS lists aiqt-skill-<V>.zip (never the bare aiqt-<V>.zip, never the
    # alias), and the skill latest line set by hand outside the generated block is kept. A recorded bare
    # aiqt-<V>.zip is never listed: recorded_archives (the shared model) refuses it, so sums_entries raises
    # BuildError (exit 2) naming the earlier spelling.
    plug = {"aiqt": "a" * 64, "aiqt-hooks": "b" * 64}
    for spelling, listed_ok in ((skill_archive_name(v), True), ("aiqt-{}.zip".format(v), False)):
        arts = {"site/downloads/" + spelling: "sha256:" + "c" * 64}
        arts.update({"site/downloads/" + archive_name(p, v): "sha256:" + hx for p, hx in plug.items()})
        try:
            got, refused = dict(sums_entries([(v, arts)], v, ["aiqt", "aiqt-hooks"], plug)), ""
        except BuildError as exc:
            got, refused = {}, str(exc)
        expect("T14", (got.get(spelling) == "c" * 64) == listed_ok and SKILL_LATEST_NAME not in got
               and (listed_ok or "earlier spelling" in refused),
               "SHA256SUMS must {}list a recorded {} (got {}, refusal {!r})".format(
                   "" if listed_ok else "not ", spelling, got, refused))
    skill_line = "/downloads/{} /downloads/{} 302".format(SKILL_LATEST_NAME, skill_archive_name(v))
    r = _fx_tree(tmp / "t14-alias", listed=names)
    (r / "site/_redirects").write_text("/rule1 /rules/#rule1 301\n" + skill_line + "\n", encoding="utf-8")
    r = _released_tree_from(r, names)
    expect("T14", r is not None and skill_line in (r / "site/_redirects").read_text(encoding="utf-8").split("\n")
           and _quiet(run_check, r) == 0,
           "the skill latest 302 line must survive the alias block render and pass --check")

    # S0 skill archive name: gen_skill.versioned_zip_basename, skill_archive_name and RELEASING.md step 2 give one
    # name. Each break below is one finding and fails --check (exit 1); an absent RELEASING.md is exit 2.
    r = _fx_tree(tmp / "s0", tree_version="1.1.1-dev\n")
    got = skill_name_problems(r, [PACKAGING_FIRST_VERSION, "1.2.0"])
    expect("S0", got == [] and _quiet(run_check, r) == 0,
           "the producers and RELEASING.md must agree on aiqt-skill-<V>.zip (got {})".format(got))
    # (The fixture's step 3 marker follows the command, so the row above also covers the search ending at
    # _DOC_STEP2_END and still finding it.)
    # changed (each red with the search running on to the end of the text when _DOC_STEP2_END is not found): step 2
    # with no command of its own, and the whole command after it, past a step 3 marker that is absent, reworded or
    # indented, passed S0. Now each is one finding naming the missing step 3 marker.
    s0_command = ("`sha256sum site/downloads/aiqt-skill-N.zip site/downloads/aiqt-instructions.md "
                  "site/downloads/aiqt-plugin-N.zip site/downloads/aiqt-hooks-plugin-N.zip`\n")
    s0_head = _FX_RELEASING.partition("2. Compute.")[0] + "2. Compute. Compute the digests.\n"
    for label, doc in (("the step 3 marker absent", s0_head + "Then record them. " + s0_command),
                       ("the step 3 marker reworded", s0_head + "3. Write down. " + s0_command),
                       ("the step 3 marker indented", s0_head + "   3. Record. " + s0_command)):
        (r / "RELEASING.md").write_text(doc, encoding="utf-8")
        got = skill_name_problems(r, [PACKAGING_FIRST_VERSION])
        expect("S0", len(got) == 1 and "no step 3 marker" in got[0] and _quiet(run_check, r) == 1,
               "{} after a step 2 with no command must be one S0 finding naming the missing step 3 marker and "
               "fail --check (got {})".format(label, got))
    # changed (red with the search running on to the end of the text when _DOC_STEP2_END is not found, the marker
    # finding kept): after a reworded step 3 marker, a command naming a skill archive other than the producers'
    # (the bare aiqt-N.zip) was read as step 2's and added a second finding, "the skill archive name disagrees". Now
    # the unbounded step 2 is never searched, so the marker finding is the only one.
    (r / "RELEASING.md").write_text(s0_head + "3. Write down. " + s0_command.replace("aiqt-skill-N.zip", "aiqt-N.zip"),
                                    encoding="utf-8")
    got = skill_name_problems(r, [PACKAGING_FIRST_VERSION])
    expect("S0", len(got) == 1 and "no step 3 marker" in got[0] and _quiet(run_check, r) == 1,
           "a mismatched skill archive name after a reworded step 3 marker must be the one S0 finding naming the "
           "missing step 3 marker, never searched (got {})".format(got))
    # Clean checklists: aiqt-skill-<V>.zip, aiqt-skill-N.zip and aiqt-skill-latest.zip are no bare skill zip name
    # (each a finding under the pre-1.1.1 prefix rule), and by shape neither are the plugin archives and aliases.
    for label, doc in (("aiqt-skill-<V>.zip in the checklist", _FX_RELEASING.replace(
                           "stage `aiqt-skill-<new>.zip`", "stage `aiqt-skill-<V>.zip`")),
                       ("aiqt-skill-N.zip, aiqt-skill-1.1.1.zip and aiqt-skill-latest.zip in the checklist",
                        _FX_RELEASING.replace("stage `aiqt-skill-<new>.zip`", "stage `aiqt-skill-N.zip`\n"
                                              "   (`aiqt-skill-1.1.1.zip`) beside `aiqt-skill-latest.zip`")),
                       ("plugin archives and aliases in the checklist", _FX_RELEASING.replace(
                           "stage `aiqt-skill-<new>.zip`", "stage `aiqt-skill-<new>.zip`, `aiqt-plugin-N.zip`,\n"
                           "   `aiqt-hooks-plugin-N.zip`, `aiqt-skill.zip` and `aiqt-latest.zip`")),
                       # A longer name holding a bare one, and a digit-led tail that is no version, are no bare
                       # skill zip name (each a finding without the left boundary or the version shape).
                       ("other-aiqt-1.1.1.zip in the checklist", _FX_RELEASING.replace(
                           "stage `aiqt-skill-<new>.zip`", "stage `aiqt-skill-<new>.zip` beside `other-aiqt-1.1.1.zip`")),
                       ("other-aiqt-<old>.zip outside the checklist",
                        _FX_RELEASING + "keep site/downloads/other-aiqt-<old>.zip\n"),
                       ("aiqt-2026-notes.zip in the checklist", _FX_RELEASING.replace(
                           "stage `aiqt-skill-<new>.zip`", "stage `aiqt-skill-<new>.zip` beside `aiqt-2026-notes.zip`"))):
        (r / "RELEASING.md").write_text(doc, encoding="utf-8")
        got = skill_name_problems(r, [PACKAGING_FIRST_VERSION])
        expect("S0", got == [] and _quiet(run_check, r) == 0,
               "{} must be no S0 finding and pass --check (got {})".format(label, got))
    # Each break is one finding that names its cause.
    for label, doc, named in (
            ("the bare name in step 2", _FX_RELEASING.replace("aiqt-skill-N.zip", "aiqt-N.zip"),
             "RELEASING.md step 2 gives aiqt-1.1.1.zip"),
            ("no step 2 command", _FX_RELEASING.partition("2. Compute.")[0] + "2. Compute.\n3. Record.\n",
             "no four-file sha256sum command"),
            # changed (red with the command matched up to aiqt-plugin-N.zip anywhere in the document):
            # step 2's command without the hooks plugin archive, and the whole command only outside
            # step 2, each passed S0.
            ("the hooks plugin archive dropped from step 2", _FX_RELEASING.replace(
                "\n   site/downloads/aiqt-hooks-plugin-N.zip`", "`"), "no four-file sha256sum command"),
            ("the four-file command only outside step 2",
             "`sha256sum site/downloads/aiqt-skill-N.zip site/downloads/aiqt-instructions.md "
             "site/downloads/aiqt-plugin-N.zip site/downloads/aiqt-hooks-plugin-N.zip`\n"
             + _FX_RELEASING.partition("2. Compute.")[0] + "2. Compute.\n3. Record.\n",
             "no four-file sha256sum command"),
            # changed (red with the search running to the end of the text, not to _DOC_STEP2_END): the
            # whole command only in step 3, after step 2's end, passed S0.
            ("the four-file command only after step 2's end",
             _FX_RELEASING.partition("2. Compute.")[0] + "2. Compute.\n3. Record. "
             "`sha256sum site/downloads/aiqt-skill-N.zip site/downloads/aiqt-instructions.md "
             "site/downloads/aiqt-plugin-N.zip site/downloads/aiqt-hooks-plugin-N.zip`\n",
             "no four-file sha256sum command"),
            # changed (red without the lookahead after the hooks plugin archive): a command whose last
            # name only starts with aiqt-hooks-plugin-N.zip (its .sig) passed S0.
            ("the hooks plugin archive name followed by more", _FX_RELEASING.replace(
                "aiqt-hooks-plugin-N.zip`", "aiqt-hooks-plugin-N.zip.sig`"), "no four-file sha256sum command"),
            ("a bare placeholder outside the checklist",
             _FX_RELEASING + "git add site/downloads/aiqt-<skill version>.zip\n", "aiqt-<skill version>.zip"),
            ("a bare <old> placeholder in the checklist", _FX_RELEASING.replace(
                "stage `aiqt-skill-<new>.zip`", "stage `aiqt-<old>.zip`"), "aiqt-<old>.zip"),
            ("a bare <V> placeholder in the checklist", _FX_RELEASING.replace(
                "stage `aiqt-skill-<new>.zip`", "stage `aiqt-<V>.zip`"), "aiqt-<V>.zip"),
            ("a bare N placeholder in the checklist", _FX_RELEASING.replace(
                "stage `aiqt-skill-<new>.zip`", "stage `aiqt-N.zip`"), "aiqt-N.zip"),
            ("a bare release version in the checklist", _FX_RELEASING.replace(
                "stage `aiqt-skill-<new>.zip`", "stage `aiqt-1.1.1.zip`"), "aiqt-1.1.1.zip"),
            ("a bare dev version in the checklist", _FX_RELEASING.replace(
                "stage `aiqt-skill-<new>.zip`", "stage `aiqt-1.1.1-dev.zip`"), "aiqt-1.1.1-dev.zip"),
            ("a bare path after a slash in the checklist", _FX_RELEASING.replace(
                "site/downloads/aiqt-skill-1.0.6.zip", "site/downloads/aiqt-1.0.6.zip"), "aiqt-1.0.6.zip"),
            ("no checklist section", _FX_RELEASING.replace("Version bump checklist.", "Bump."),
             "no checklist section")):
        (r / "RELEASING.md").write_text(doc, encoding="utf-8")
        got = skill_name_problems(r, [PACKAGING_FIRST_VERSION])
        expect("S0", len(got) == 1 and named in got[0] and _quiet(run_check, r) == 1,
               "{} must be one S0 finding naming {} and fail --check (got {})".format(label, named, got))
    (r / "RELEASING.md").write_text(_FX_RELEASING, encoding="utf-8")
    saved_basename = gen_skill.versioned_zip_basename
    try:
        gen_skill.versioned_zip_basename = "aiqt-{}.zip".format
        got = skill_name_problems(r, [PACKAGING_FIRST_VERSION])
        rc = _quiet(run_check, r)
    finally:
        gen_skill.versioned_zip_basename = saved_basename
    expect("S0", len(got) == 1 and "gen_skill.versioned_zip_basename gives aiqt-1.1.1.zip" in got[0] and rc == 1,
           "a producer writing the bare name must be one S0 finding and fail --check (got {}, {})".format(got, rc))
    (r / "RELEASING.md").unlink()
    expect("S0", _quiet(run_check, r) == 2, "an absent RELEASING.md must fail closed (exit 2)")

    # T16 the site/downloads names this tool writes: release_downloads (the set tools/gen_skill.py admits beside
    # its own outputs) equals what run_write leaves in site/downloads at each point of the cut: none in the
    # development state, the two archives after the freeze run, SHA256SUMS too after the derived run, and the
    # next cut's archives beside the earlier release's. A rule that drops SHA256SUMS, the retained archives or
    # the current release's archives makes a row red.
    def downloads_listed(tree):
        d = tree / "site/downloads"
        return set(os.listdir(d)) if d.is_dir() else set()

    def downloads_admitted(tree):
        return release_downloads(load_releases(tree), load_repo_marketplace(tree))

    r = _fx_tree(tmp / "t16-dev", tree_version="1.1.1-dev\n")
    expect("T16", _quiet(run_write, r) == 0 and downloads_listed(r) == downloads_admitted(r) == set(),
           "the development state before the first cut must write and admit nothing (admits {})".format(
               sorted(downloads_admitted(r))))
    r = _fx_tree(tmp / "t16-cut", listed=names, records=[("1.0.5", None), (v, None)])
    wrote = _quiet(run_write, r)
    expect("T16", wrote == 0 and downloads_listed(r) == downloads_admitted(r) == set(names),
           "the freeze run must write exactly the admitted names (wrote {}, admits {})".format(
               sorted(downloads_listed(r)), sorted(downloads_admitted(r))))
    r = _released_tree_from(r, names)
    expect("T16", r is not None and downloads_listed(r) == downloads_admitted(r) == set(names) | {SUMS_PARTS[-1]},
           "the derived run must write exactly the admitted names, SHA256SUMS included (wrote {}, admits {})".format(
               sorted(downloads_listed(r)) if r else None, sorted(downloads_admitted(r)) if r else None))
    if r is not None:
        later = "1.1.2"
        later_names = [archive_name(p, later) for p in ("aiqt", "aiqt-hooks")]
        digests = {n: sha256_hex((r / "site/downloads" / n).read_bytes()) for n in names}
        (r / "VERSION").write_text(later + "\n")
        (r / "changelog.toml").write_text(_fx_changelog([("1.0.5", None), (v, digests), (later, None)]),
                                          encoding="utf-8")
        (r / ".claude-plugin/marketplace.json").write_text(_fx_marketplace(later))
        (r / "plugin/aiqt/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt", later))
        (r / "plugin/aiqt-hooks/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt-hooks", later, ["aiqt"]))
        own, allow = _fx_lists(names + later_names)
        (r / ".aiqt/core/ownership.toml").write_text(own)
        (r / "tools/check_portability.py").write_text(allow)
        wrote = _quiet(run_write, r)
        want = set(names) | set(later_names) | {SUMS_PARTS[-1]}
        expect("T16", wrote == 0 and downloads_listed(r) == downloads_admitted(r) == want,
               "the next cut's freeze run must keep the earlier archives and add its own, all admitted (wrote {}, "
               "admits {})".format(sorted(downloads_listed(r)), sorted(downloads_admitted(r))))

    # T12 environment.
    saved = os.environ.get("AIQT_SITE_HOST")
    try:
        before = render_catalog(mp, v, {"aiqt": "0" * 64, "aiqt-hooks": "1" * 64})
        os.environ["AIQT_SITE_HOST"] = "elsewhere.example"
        after = render_catalog(mp, v, {"aiqt": "0" * 64, "aiqt-hooks": "1" * 64})
    finally:
        if saved is None:
            os.environ.pop("AIQT_SITE_HOST", None)
        else:
            os.environ["AIQT_SITE_HOST"] = saved
    expect("T12", before == after and b"https://aiqt.ai/downloads/" in after,
           "AIQT_SITE_HOST must leave the hosted marketplace bytes unchanged")

    # T13 lists.
    for label, which in (("ownership", 0), ("BINARY_ALLOW", 1)):
        r = _released_tree(tmp / ("t13-" + label))
        own, allow = _fx_lists([archive_name("aiqt", v)])
        full_own, full_allow = _fx_lists([archive_name("aiqt", v), archive_name("aiqt-hooks", v)])
        (r / ".aiqt/core/ownership.toml").write_text(own if which == 0 else full_own)
        (r / "tools/check_portability.py").write_text(allow if which == 1 else full_allow)
        expect("T13", _quiet(run_check, r) == 1, "an archive missing from {} must fail --check".format(label))

    # B1 three-plugin bridge layout (packaging PR 2, Q17 A): the [bridge] table declares aiqt-hooks, and every
    # marketplace plugin is archived, the bridge plugin included; the default run, --check and --out all pass.
    b_names = [archive_name(p, v) for p in _FX_BRIDGE_PLUGINS]
    r = _fx_bridge_tree(tmp / "b1-release", listed=b_names)
    declared = bridge_plugins(r)
    expect("B1", declared == ("aiqt-hooks",), "the [bridge] table must declare ('aiqt-hooks',) (got {!r})".format(
        declared))
    r = _released_tree_from(r, b_names)
    expect("B1", r is not None and _quiet(run_check, r) == 0,
           "a three-plugin bridge layout must write all three archives and the derived files, and --check must pass")
    if r is not None:
        hosted = json.loads((r / "site/marketplace.json").read_text(encoding="utf-8"))
        expect("B1", [e["name"] for e in hosted["plugins"]] == list(_FX_BRIDGE_PLUGINS),
               "the hosted marketplace must list all three plugins, the bridge plugin included (got {})".format(
                   [e["name"] for e in hosted["plugins"]]))
        out_dir = tmp / "b1-out"
        rc = _quiet(run_out, r, out_dir)
        got = sorted(os.listdir(out_dir)) if out_dir.is_dir() else []
        expect("B1", rc == 0 and got == sorted(b_names + ["SHA256SUMS", "marketplace.json"]),
               "--out on the bridge layout must build all three archives (exit {}, wrote {})".format(rc, got))

    # B2 the preflight on a development tree: --check builds no archive there, so the preflight is what judges the
    # bridge root. Clean passes; a stray covered by the registry is a leg (e) finding (exit 1); with no [bridge]
    # table declared the same root is not judged, and a table naming a plugin the marketplace lacks is a finding.
    r = _fx_bridge_tree(tmp / "b2-dev", tree_version="1.1.1-dev\n")
    rc, out, err = _captured(run_check, r)
    expect("B2", rc == 0, "a clean three-plugin development tree must pass --check (exit {}: {!r})".format(
        rc, (out + err)[-300:]))
    (r / "plugin/aiqt-hooks/README.md").write_text("x\n", encoding="utf-8")
    rc, out, _err = _captured(run_check, r)
    expect("B2", rc == 1 and "preflight (e) bridge plugin aiqt-hooks: plugin/aiqt-hooks/README.md is a stray" in out,
           "a stray in the bridge root of a development tree must be a --check leg (e) finding (exit {}: {!r})".format(
               rc, out[-300:]))
    r = _fx_bridge_tree(tmp / "b2-undeclared", tree_version="1.1.1-dev\n", bridge="")
    (r / "plugin/aiqt-hooks/README.md").write_text("x\n", encoding="utf-8")
    expect("B2", bridge_plugins(r) == () and _quiet(run_check, r) == 0,
           "with no [bridge] table no root is judged by leg (e) and --check passes")
    r = _fx_bridge_tree(tmp / "b2-unlisted", tree_version="1.1.1-dev\n", bridge='[bridge]\nplugins = ["aiqt-shim"]\n')
    rc, out, _err = _captured(run_check, r)
    expect("B2", rc == 1 and "bridge plugin aiqt-shim is declared" in out and "lists no such plugin" in out,
           "a declared bridge plugin the marketplace does not list must be a finding (exit {}: {!r})".format(
               rc, out[-300:]))

    # B3 leg (e) strays: each is refused by the default run and by --out (exit 2, nothing written) and is a --check
    # finding on a development tree, naming the leg and the entry. The registry covers each stray, so without the
    # preflight the archives would be built.
    def b3_stray_file(t):
        (t / "plugin/aiqt-hooks/README.md").write_text("x\n", encoding="utf-8")

    def b3_stray_dir(t):
        (t / "plugin/aiqt-hooks/hooks").mkdir()
        (t / "plugin/aiqt-hooks/hooks/hooks.json").write_text("{}\n", encoding="utf-8")

    def b3_manifest_dir(t):
        (t / "plugin/aiqt-hooks/.claude-plugin/extra.json").write_text("{}\n", encoding="utf-8")

    def b3_missing(t):
        os.unlink(t / "plugin/aiqt-hooks/NOTICE")

    def b3_symlink(t):
        os.unlink(t / "plugin/aiqt-hooks/NOTICE")
        os.symlink("LICENSE", t / "plugin/aiqt-hooks/NOTICE")

    def b3_notice_dir(t):
        os.unlink(t / "plugin/aiqt-hooks/NOTICE")
        (t / "plugin/aiqt-hooks/NOTICE").mkdir()

    for label, mutate, reason in (
            ("stray-file", b3_stray_file, "plugin/aiqt-hooks/README.md is a stray"),
            ("stray-dir", b3_stray_dir, "plugin/aiqt-hooks/hooks/hooks.json is a stray"),
            ("stray-in-manifest-dir", b3_manifest_dir, "plugin/aiqt-hooks/.claude-plugin/extra.json is a stray"),
            ("missing-notice", b3_missing, "plugin/aiqt-hooks/NOTICE is missing"),
            ("symlink-notice", b3_symlink, "plugin/aiqt-hooks/NOTICE is not a regular file"),
            ("notice-dir", b3_notice_dir, "plugin/aiqt-hooks/NOTICE is not a regular file")):
        want = "preflight (e) bridge plugin aiqt-hooks: " + reason
        r = _fx_bridge_tree(tmp / ("b3-write-" + label), listed=b_names)
        mutate(r)
        rc, _out, err = _captured(run_write, r)
        written = [n for n in b_names if (r / "site/downloads" / n).exists()]
        expect("B3", rc == 2 and want in err and not written,
               "{}: the default run must refuse with {!r}, writing nothing (exit {}, wrote {}: {!r})".format(
                   label, want, rc, written, err[-300:]))
        out_dir = tmp / ("b3-out-" + label)
        rc, _out, err = _captured(run_out, r, out_dir)
        expect("B3", rc == 2 and want in err and not out_dir.exists(),
               "{}: --out must refuse with {!r}, creating nothing (exit {}: {!r})".format(label, want, rc, err[-300:]))
        r = _fx_bridge_tree(tmp / ("b3-dev-" + label), tree_version="1.1.1-dev\n")
        mutate(r)
        rc, out, _err = _captured(run_check, r)
        expect("B3", rc == 1 and want in out,
               "{}: --check on a development tree must report {!r} (exit {}: {!r})".format(label, want, rc, out[-300:]))

    # B4 a malformed [bridge] table (or hooks manifest) is exit 2 under --check and the default run, naming why. So
    # is a table naming the skill plugin or the enforcement plugin (the [plugin] name) as a bridge (a bridge plugin
    # depends on both, preflight leg (c)), and a declared table with no [plugin] name to take the enforcement
    # plugin from.
    for label, text, plugin_table, reason in (
            ("not-a-table", 'bridge = "aiqt-hooks"\n', _FX_HOOKS_PLUGIN, "[bridge] is not a table"),
            ("no-plugins", "[bridge]\n", _FX_HOOKS_PLUGIN, "[bridge] plugins must be a non-empty array"),
            ("empty-plugins", "[bridge]\nplugins = []\n", _FX_HOOKS_PLUGIN, "[bridge] plugins must be a non-empty array"),
            ("not-a-name", '[bridge]\nplugins = ["Aiqt_Hooks"]\n', _FX_HOOKS_PLUGIN, "is not a bridge plugin name"),
            ("repeated", '[bridge]\nplugins = ["aiqt-hooks", "aiqt-hooks"]\n', _FX_HOOKS_PLUGIN, "more than once"),
            ("unknown-key", '[bridge]\nplugins = ["aiqt-hooks"]\nfilter = true\n', _FX_HOOKS_PLUGIN,
             "[bridge] has unknown key(s): filter"),
            ("not-toml", "[bridge\n", _FX_HOOKS_PLUGIN, "is not valid TOML"),
            ("names-skill-plugin", '[bridge]\nplugins = ["aiqt"]\n', _FX_HOOKS_PLUGIN,
             "[bridge] plugins entry 'aiqt' is the skill plugin"),
            ("names-enforcement-plugin", '[bridge]\nplugins = ["aiqt-hooks", "aiqt-enforcement"]\n', _FX_HOOKS_PLUGIN,
             "[bridge] plugins entry 'aiqt-enforcement' is the enforcement plugin ([plugin] name)"),
            ("no-plugin-name", _FX_BRIDGE, "", "a [bridge] table needs a [plugin] name")):
        r = _fx_bridge_tree(tmp / ("b4-" + label), listed=b_names, bridge=text, plugin_table=plugin_table)
        for name, fn in (("--check", run_check), ("the default run", run_write)):
            rc, _out, err = _captured(fn, r)
            expect("B4", rc == 2 and reason in err,
                   "{}: {} must be exit 2 naming {!r} (exit {}: {!r})".format(label, name, reason, rc, err[-300:]))
        expect("B4", not any((r / "site/downloads" / n).exists() for n in b_names),
               "{}: a malformed [bridge] table must write nothing".format(label))
    try:
        parse_bridge({"plugins": ["aiqt-hooks"]}, {"aiqt": ROLE_SKILL, "aiqt-enforcement": ROLE_ENFORCEMENT})
        reserved_ok = True
    except BuildError:
        reserved_ok = False
    expect("B4", reserved_ok, "parse_bridge must accept a bridge plugin that is neither reserved plugin")

    # B5 preflight legs (a) to (d) (packaging PR 2), read from the bridge plugin's working-tree plugin.json. Each
    # fault is refused by the default run and by --out (exit 2, nothing written) and, where it does not depend on a
    # release version, is a --check finding on a development tree (exit 1), naming the leg. Without the preflight the
    # development-tree --check passes, and the default run either builds or refuses for another reason.
    shim_json = "plugin/aiqt-hooks/.claude-plugin/plugin.json"

    def b5_shim(**fields):
        def mutate(t):
            obj = json.loads((t / shim_json).read_text(encoding="utf-8"))
            obj.update(fields)
            (t / shim_json).write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
        return mutate

    def b5_directory(t):
        os.rename(t / "plugin/aiqt-hooks", t / "plugin/aiqt-shim")
        mp_path = t / ".claude-plugin/marketplace.json"
        mp_obj = json.loads(mp_path.read_text(encoding="utf-8"))
        for e in mp_obj["plugins"]:
            if e["name"] == "aiqt-hooks":
                e["source"] = "./plugin/aiqt-shim"
        mp_path.write_text(json.dumps(mp_obj, indent=2) + "\n", encoding="utf-8")

    def b5_enforcement_unlisted(t):
        manifest = t / ".aiqt/core/hooks/manifest.toml"
        manifest.write_text(_FX_BRIDGE + '\n[plugin]\nname = "aiqt-guard"\n', encoding="utf-8")

    def b5_enforcement_version(t):
        b5_shim(version="1.1.0")(t)
        path = t / "plugin/aiqt-enforcement/.claude-plugin/plugin.json"
        obj = json.loads(path.read_text(encoding="utf-8"))
        obj["version"] = "1.1.0"
        path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")

    pre = "preflight ({}) bridge plugin aiqt-hooks: "
    for label, mutate, want, on_dev in (
            ("a-name", b5_shim(name="aiqt-shim"), pre.format("a") + "plugin.json name 'aiqt-shim'", True),
            ("a-directory", b5_directory, pre.format("a") + "plugin.json name 'aiqt-hooks' and directory 'aiqt-shim'",
             True),
            ("b-foreign-marketplace", b5_shim(dependencies=["aiqt-enforcement@other", "aiqt"]),
             pre.format("b") + "dependency 'aiqt-enforcement@other' names marketplace 'other'", True),
            ("b-pinned-version", b5_shim(dependencies=["aiqt-enforcement", {"name": "aiqt", "version": "9.9.9"}]),
             pre.format("b") + "dependency {'name': 'aiqt', 'version': '9.9.9'} carries version '9.9.9'", True),
            ("c-missing-skill", b5_shim(dependencies=["aiqt-enforcement"]),
             pre.format("c") + "dependencies name ['aiqt-enforcement']", True),
            ("c-repeated", b5_shim(dependencies=["aiqt-enforcement", "aiqt", "aiqt-enforcement"]),
             pre.format("c") + "dependencies name ['aiqt', 'aiqt-enforcement', 'aiqt-enforcement']", True),
            ("c-none", b5_shim(dependencies=None), pre.format("c") + "dependencies name []", True),
            ("d-enforcement-version", b5_shim(version="1.1.0"),
             pre.format("d") + "plugin.json version '1.1.0' is not the enforcement plugin aiqt-enforcement version "
             "'1.1.1'", True),
            ("d-no-version", b5_shim(version=None), pre.format("d") + "plugin.json version None is not a string", True),
            ("d-enforcement-unlisted", b5_enforcement_unlisted,
             pre.format("d") + "the repository marketplace lists no enforcement plugin aiqt-guard", True),
            ("d-release-version", b5_enforcement_version,
             pre.format("d") + "plugin.json version '1.1.0' is not the release version 1.1.1", False)):
        r = _fx_bridge_tree(tmp / ("b5-write-" + label), listed=b_names)
        mutate(r)
        rc, _out, err = _captured(run_write, r)
        written = [n for n in b_names if (r / "site/downloads" / n).exists()]
        expect("B5", rc == 2 and want in err and not written,
               "{}: the default run must refuse with {!r}, writing nothing (exit {}, wrote {}: {!r})".format(
                   label, want, rc, written, err[-300:]))
        out_dir = tmp / ("b5-out-" + label)
        rc, _out, err = _captured(run_out, r, out_dir)
        expect("B5", rc == 2 and want in err and not out_dir.exists(),
               "{}: --out must refuse with {!r}, creating nothing (exit {}: {!r})".format(label, want, rc, err[-300:]))
        if on_dev:
            r = _fx_bridge_tree(tmp / ("b5-dev-" + label), tree_version="1.1.1-dev\n")
            mutate(r)
            rc, out, _err = _captured(run_check, r)
            expect("B5", rc == 1 and want in out,
                   "{}: --check on a development tree must report {!r} (exit {}: {!r})".format(
                       label, want, rc, out[-300:]))
    # A development tree whose bridge and enforcement plugins agree at 1.1.0 while the first marketplace plugin (aiqt,
    # whose plugin.json version --out builds every plugin at) is at 1.1.1: --out refuses it, so --check judges leg (d)
    # against that build version and reports it.
    r = _fx_bridge_tree(tmp / "b5-dev-own-version", tree_version="1.1.1-dev\n")
    b5_enforcement_version(r)
    rc, out, err = _captured(run_check, r)
    want = pre.format("d") + "plugin.json version '1.1.0' is not the build version (plugin aiqt's plugin.json version"
    expect("B5", rc == 1 and want in out, "a development tree whose bridge plugin is not at the build version must be "
           "the leg (d) finding {!r} under --check (exit {}: {!r})".format(want, rc, (out + err)[-300:]))
    rc = _quiet(run_out, r, tmp / "b5-out-own-version")
    expect("B5", rc == 2, "--out on that tree must refuse it, which is why --check reports it (exit {})".format(rc))

    # B8 the development build version: --check on a development tree judges legs (b) and (d) at the version
    # --out builds at (the first marketplace plugin's plugin.json version, held to X.Y.Z), never at the shim's own
    # unchecked version, so a range or a non-X.Y.Z version pinned against itself is a finding, and a missing first
    # plugin.json is a finding while an unreadable or malformed one is exit 2.
    def b8_all_at(ver):
        def mutate(t):
            (t / "plugin/aiqt/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt", ver), encoding="utf-8")
            (t / "plugin/aiqt-enforcement/.claude-plugin/plugin.json").write_text(
                _fx_manifest("aiqt-enforcement", ver, ["aiqt"]), encoding="utf-8")
            (t / shim_json).write_text(_fx_manifest("aiqt-hooks", ver, [
                {"name": "aiqt-enforcement", "version": ver}, {"name": "aiqt", "version": ver}]), encoding="utf-8")
        return mutate

    def b8_first_missing(t):
        os.unlink(t / "plugin/aiqt/.claude-plugin/plugin.json")

    def b8_first_not_json(t):
        (t / "plugin/aiqt/.claude-plugin/plugin.json").write_text("{\n", encoding="utf-8")

    told = "preflight (b) the development build version cannot be told: "
    for label, mutate, want_rc, want in (
            ("latest", b8_all_at("latest"), 1, told + "plugin aiqt plugin.json version 'latest' is not X.Y.Z"),
            ("range", b8_all_at(">=1.0.0"), 1, told + "plugin aiqt plugin.json version '>=1.0.0' is not X.Y.Z"),
            ("first-missing", b8_first_missing, 1,
             told + "plugin/aiqt/.claude-plugin/plugin.json is missing or not a regular file"),
            ("first-not-json", b8_first_not_json, 2, "plugin/aiqt/.claude-plugin/plugin.json is not UTF-8 JSON")):
        r = _fx_bridge_tree(tmp / ("b8-dev-" + label), tree_version="1.1.1-dev\n")
        mutate(r)
        rc, out, err = _captured(run_check, r)
        expect("B8", rc == want_rc and want in (out + err),
               "{}: --check on a development tree must be exit {} naming {!r} (exit {}: {!r})".format(
                   label, want_rc, want, rc, (out + err)[-300:]))
    # A bridge plugin.json that is not JSON is fail-closed (exit 2) under --check on a development tree.
    r = _fx_bridge_tree(tmp / "b5-dev-not-json", tree_version="1.1.1-dev\n")
    (r / shim_json).write_text("{\n", encoding="utf-8")
    rc, _out, err = _captured(run_check, r)
    expect("B5", rc == 2 and "plugin/aiqt-hooks/.claude-plugin/plugin.json is not UTF-8 JSON" in err,
           "a bridge plugin.json that is not JSON must be exit 2 under --check (exit {}: {!r})".format(rc, err[-300:]))

    # B6 the hooks manifest the preflight needs fails closed, never read as "no [bridge] table": a dangling symlink, a
    # live symlink and a directory in its place, and a missing manifest the gensrc registry names as a source, are
    # each exit 2 under --check on a development tree, the default run and --out (nothing written). A tree whose
    # registry names no hooks manifest (a fixture or adopter tree) still declares no bridge when it has none.
    hooks_rel = ".aiqt/core/hooks/manifest.toml"

    def b6_dangling(t):
        os.unlink(t / hooks_rel)
        os.symlink("absent.toml", t / hooks_rel)

    def b6_live_link(t):
        os.rename(t / hooks_rel, t / ".aiqt/core/hooks/real.toml")
        os.symlink("real.toml", t / hooks_rel)

    def b6_directory(t):
        os.unlink(t / hooks_rel)
        (t / hooks_rel).mkdir()

    def b6_missing_named(t):
        os.unlink(t / hooks_rel)
        gensrc_path = t / ".aiqt/gensrc.json"
        reg = json.loads(gensrc_path.read_text(encoding="utf-8"))
        reg["generated"][0]["sources"] = [hooks_rel]
        gensrc_path.write_text(json.dumps(reg), encoding="utf-8")

    def b6_fifo(t):
        os.unlink(t / hooks_rel)
        os.mkfifo(t / hooks_rel)

    def b6_linked_parent(t):
        os.rename(t / ".aiqt/core/hooks", t / ".aiqt/core/real-hooks")
        os.symlink("real-hooks", t / ".aiqt/core/hooks")

    def b6_file_parent(t):
        os.unlink(t / hooks_rel)
        os.rmdir(t / ".aiqt/core/hooks")
        (t / ".aiqt/core/hooks").write_text("not a directory\n", encoding="utf-8")

    def b6_directory_source(t):
        os.unlink(t / hooks_rel)
        gensrc_path = t / ".aiqt/gensrc.json"
        reg = json.loads(gensrc_path.read_text(encoding="utf-8"))
        reg["generated"][0]["sources"] = [".aiqt/core/hooks/"]
        gensrc_path.write_text(json.dumps(reg), encoding="utf-8")

    def b6_sources_not_array(t):
        os.unlink(t / hooks_rel)
        gensrc_path = t / ".aiqt/gensrc.json"
        reg = json.loads(gensrc_path.read_text(encoding="utf-8"))
        reg["generated"][0]["sources"] = hooks_rel
        gensrc_path.write_text(json.dumps(reg), encoding="utf-8")

    not_regular = hooks_rel + " is not a regular file"
    parent_not_dir = ".aiqt/core/hooks is not a directory (a symlink or a file)"
    for label, mutate, reason in (
            ("dangling-symlink", b6_dangling, not_regular),
            ("live-symlink", b6_live_link, not_regular),
            ("directory", b6_directory, not_regular),
            ("fifo", b6_fifo, not_regular),
            ("linked-parent", b6_linked_parent, parent_not_dir),
            ("file-parent", b6_file_parent, parent_not_dir),
            ("directory-source", b6_directory_source, hooks_rel + " is missing, but .aiqt/gensrc.json names it"),
            ("sources-not-array", b6_sources_not_array, "the gensrc registry is malformed: the sources of target"),
            ("missing-but-named", b6_missing_named, hooks_rel + " is missing, but .aiqt/gensrc.json names it")):
        r = _fx_bridge_tree(tmp / ("b6-dev-" + label), tree_version="1.1.1-dev\n")
        mutate(r)
        rc, _out, err = _captured(run_check, r)
        expect("B6", rc == 2 and reason in err,
               "{}: --check on a development tree must be exit 2 naming {!r} (exit {}: {!r})".format(
                   label, reason, rc, err[-300:]))
        r = _fx_bridge_tree(tmp / ("b6-write-" + label), listed=b_names)
        mutate(r)
        rc, _out, err = _captured(run_write, r)
        written = [n for n in b_names if (r / "site/downloads" / n).exists()]
        expect("B6", rc == 2 and reason in err and not written,
               "{}: the default run must be exit 2 naming {!r}, writing nothing (exit {}, wrote {}: {!r})".format(
                   label, reason, rc, written, err[-300:]))
        out_dir = tmp / ("b6-out-" + label)
        rc, _out, err = _captured(run_out, r, out_dir)
        expect("B6", rc == 2 and reason in err and not out_dir.exists(),
               "{}: --out must be exit 2 naming {!r}, creating nothing (exit {}: {!r})".format(
                   label, reason, rc, err[-300:]))
    # The post-open branch: lstat reports a regular file (os.lstat patched for that one path, the swap a race would
    # make) while a FIFO is what opens, so only the O_NONBLOCK open and fstat refuse it; without them the empty read
    # would parse as a manifest with no [bridge] table and --check would pass.
    r = _fx_bridge_tree(tmp / "b6-dev-swapped", tree_version="1.1.1-dev\n")
    b6_fifo(r)
    real_lstat, swapped, regular_st = os.lstat, str(r / hooks_rel), os.lstat(r / "VERSION")

    def swapped_lstat(p, *args, **kwargs):
        return regular_st if str(p) == swapped else real_lstat(p, *args, **kwargs)

    os.lstat = swapped_lstat
    try:
        rc, _out, err = _captured(run_check, r)
    finally:
        os.lstat = real_lstat
    want = hooks_rel + " changed type after its lstat"
    expect("B6", rc == 2 and want in err, "a hooks manifest swapped for a FIFO after its lstat must be exit 2 naming "
           "{!r} (exit {}: {!r})".format(want, rc, err[-300:]))
    r = _fx_tree(tmp / "b6-no-hooks")
    expect("B6", bridge_declaration(r) == ((), None) and not hooks_manifest_required(r),
           "a tree with no hooks manifest whose registry names none must declare no bridge")
    # With no hooks manifest and no readable registry, whether the preflight needs the manifest cannot be told:
    # exit 2 under --check, never "no bridge declared".
    r = _fx_tree(tmp / "b6-no-registry", tree_version="1.1.1-dev\n")
    os.unlink(r / ".aiqt/gensrc.json")
    rc, _out, err = _captured(run_check, r)
    expect("B6", rc == 2 and "cannot read the gensrc registry (.aiqt/gensrc.json)" in err,
           "no hooks manifest and no gensrc registry must be exit 2 under --check (exit {}: {!r})".format(
               rc, err[-300:]))

    # B7 an honest bridge shim pinning its dependencies with exact-version objects at its own version passes --check
    # on a development tree (leg (b) judges the pin against the build version there, plugin 0's plugin.json version,
    # never the shim's own; a build version that cannot be told is itself a preflight (b) finding), and
    # the default run and --out at the release; a pin at another version is still a leg (b) finding.
    pinned = b5_shim(dependencies=[{"name": "aiqt-enforcement", "version": v}, {"name": "aiqt", "version": v}])
    r = _fx_bridge_tree(tmp / "b7-dev", tree_version="1.1.1-dev\n")
    pinned(r)
    rc, out, err = _captured(run_check, r)
    expect("B7", rc == 0, "a development tree whose bridge shim pins exact-version dependency objects at its own "
           "version must pass --check (exit {}: {!r})".format(rc, (out + err)[-300:]))
    r = _fx_bridge_tree(tmp / "b7-write", listed=b_names)
    pinned(r)
    rc = _quiet(run_write, r)
    expect("B7", rc == 0 and all((r / "site/downloads" / n).is_file() for n in b_names),
           "the default run must build a bridge shim pinning exact-version dependency objects (exit {})".format(rc))
    rc = _quiet(run_out, r, tmp / "b7-out")
    expect("B7", rc == 0, "--out must build a bridge shim pinning exact-version dependency objects (exit {})".format(rc))
    r = _fx_bridge_tree(tmp / "b7-dev-other", tree_version="1.1.1-dev\n")
    b5_shim(dependencies=[{"name": "aiqt-enforcement", "version": "1.1.0"}, "aiqt"])(r)
    rc, out, _err = _captured(run_check, r)
    expect("B7", rc == 1 and pre.format("b") + "dependency {'name': 'aiqt-enforcement', 'version': '1.1.0'} carries "
           "version '1.1.0'; only absent or exactly 1.1.1" in out,
           "a development-tree pin at another version than the bridge plugin's own must be a leg (b) finding (exit "
           "{}: {!r})".format(rc, out[-300:]))

    # B9: every unreadable input fails closed. Non-root only where a mode bit is what makes a file unreadable
    # (root reads through mode 000), so those two rows run when the fixture really is unreadable.
    r = _fx_tree(tmp / "b9-baseline", tree_version="1.1.1-dev\n")
    rc, out, err = _captured(run_check, r)
    expect("B9", rc == 0, "the development fixture tree must pass --check (exit {}: {!r})".format(rc, (out + err)[-300:]))
    # The hosted marketplace: a dangling symlink or a symlink loop at site/marketplace.json is exit 2, never absent.
    for label, target in (("dangling", "absent.json"), ("loop", "marketplace.json")):
        r = _fx_tree(tmp / ("b9-catalog-" + label), tree_version="1.1.1-dev\n")
        os.symlink(target, r / "site/marketplace.json")
        rc, _out, err = _captured(run_check, r)
        want = "site/marketplace.json is not a regular file"
        expect("B9", rc == 2 and want in err, "{}: a symlink at site/marketplace.json must be exit 2 naming {!r} (exit "
               "{}: {!r})".format(label, want, rc, err[-300:]))
    # No hosted marketplace while a packaging release has a [release.artifacts] table (recording no plugin archive):
    # a finding, as it is once a release records plugin archives.
    r = _fx_tree(tmp / "b9-catalog-missing-armed", tree_version="1.1.2-dev\n", records=[("1.0.5", None), (v, {})])
    rc, out, err = _captured(run_check, r)
    want = "site/marketplace.json is missing while a release records plugin archives"
    expect("B9", rc == 1 and want in out, "a missing hosted marketplace after an armed packaging release must be the "
           "finding {!r} (exit {}: {!r})".format(want, rc, (out + err)[-300:]))
    # A bridge root holding a subdirectory that cannot be listed is exit 2 (it was a finding), never walked past.
    r = _fx_bridge_tree(tmp / "b9-root-unwalkable", tree_version="1.1.1-dev\n")
    (r / "plugin/aiqt-hooks/extra").mkdir()
    os.chmod(r / "plugin/aiqt-hooks/extra", 0)
    try:
        if _fx_unreadable(r / "plugin/aiqt-hooks/extra", "b9-root-unwalkable"):
            rc, _out, err = _captured(run_check, r)
            want = "preflight (e) bridge plugin aiqt-hooks: plugin root plugin/aiqt-hooks cannot be walked"
            expect("B9", rc == 2 and want in err, "an unlistable bridge root subdirectory must be exit 2 naming {!r} "
                   "(exit {}: {!r})".format(want, rc, err[-300:]))
    finally:
        os.chmod(r / "plugin/aiqt-hooks/extra", 0o700)
    # Bridge root files (leg (e)): a hard-linked NOTICE is a finding, an unreadable one is exit 2.
    r = _fx_bridge_tree(tmp / "b9-notice-link", tree_version="1.1.1-dev\n")
    os.link(r / "plugin/aiqt-hooks/NOTICE", r / "notice-link")
    rc, out, _err = _captured(run_check, r)
    want = "preflight (e) bridge plugin aiqt-hooks: plugin/aiqt-hooks/NOTICE is a hard link (st_nlink 2)"
    expect("B9", rc == 1 and want in out, "a hard-linked bridge NOTICE must be the finding {!r} (exit {}: {!r})".format(
        want, rc, out[-300:]))
    r = _fx_bridge_tree(tmp / "b9-notice-unreadable", tree_version="1.1.1-dev\n")
    os.chmod(r / "plugin/aiqt-hooks/NOTICE", 0)
    try:
        if _fx_unreadable(r / "plugin/aiqt-hooks/NOTICE", "b9-notice-unreadable"):
            rc, _out, err = _captured(run_check, r)
            want = "cannot read {}".format(r / "plugin/aiqt-hooks/NOTICE")
            expect("B9", rc == 2 and want in err, "an unreadable bridge NOTICE must be exit 2 naming {!r} (exit {}: "
                   "{!r})".format(want, rc, err[-300:]))
    finally:
        os.chmod(r / "plugin/aiqt-hooks/NOTICE", 0o644)
    # The hooks manifest's fields (the item left last round): a misspelled table and a [plugin] name gen_hooks refuses.
    for label, kwargs, want in (
            ("misspelled-table", {"bridge": '[bridges]\nplugins = ["aiqt-hooks"]\n'},
             hooks_rel + ": unknown top-level key(s): bridges"),
            ("digit-plugin-name", {"plugin_table": '\n[plugin]\nname = "9enf"\n'},
             hooks_rel + ": a [bridge] table needs a [plugin] name of the form [a-z][a-z0-9-]*")):
        r = _fx_bridge_tree(tmp / ("b9-" + label), tree_version="1.1.1-dev\n", **kwargs)
        rc, _out, err = _captured(run_check, r)
        expect("B9", rc == 2 and want in err, "{}: --check must be exit 2 naming {!r} (exit {}: {!r})".format(
            label, want, rc, err[-300:]))
    # HOOKS_MANIFEST_KEYS is gen_hooks load_manifest's own top-level key set (read statically, never imported here).
    gen_keys = None
    gh_src = (Path(__file__).resolve().parent / "gen_hooks.py").read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(gh_src)):
        if isinstance(node, ast.FunctionDef) and node.name == "load_manifest":
            for sub in ast.walk(node):
                if isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.Sub) and isinstance(sub.right, ast.Set):
                    gen_keys = ast.literal_eval(sub.right)
                    break
            break
    expect("B9", gen_keys == set(HOOKS_MANIFEST_KEYS), "HOOKS_MANIFEST_KEYS {} must equal gen_hooks load_manifest's "
           "top-level keys {}".format(sorted(HOOKS_MANIFEST_KEYS), gen_keys))
    # The skip helper: a readable "unreadable" fixture is named NOT RUN, never passed silently.
    probe = tmp / "b9-skip-probe"
    probe.write_text("readable\n", encoding="utf-8")
    before = len(_SELF_TEST_NOT_RUN)
    expect("B9", _fx_unreadable(probe, "b9-skip-probe") is False and len(_SELF_TEST_NOT_RUN) == before + 1,
           "a fixture this user can read must not run its row and must be recorded NOT RUN")
    del _SELF_TEST_NOT_RUN[before:]

    _self_test_b10(tmp, expect)


def _self_test_b10(tmp, expect):
    """B10: every path read from a manifest stays inside the repository, and every unreadable or malformed
    input fails closed. Each row for a changed outcome fails at b5cca16, where it passed or
    crashed; the post-lstat swap rows cover branches that existed there with no test, so they are
    coverage, not a changed outcome."""
    v = _FX_V
    names = [archive_name("aiqt", v), archive_name("aiqt-hooks", v)]
    # Plugin sources: an absolute path behind ./, the root itself, a doubled slash and a `.` component are refused;
    # a trailing slash is still accepted.
    for src, ok in ((".//tmp/ext/aiqt", False), ("./.", False), ("./", False), ("./plugin//aiqt", False),
                    ("./plugin/./aiqt", False), ("./plugin/aiqt/", True)):
        raw = json.dumps({"name": "mk", "plugins": [{"name": "aiqt", "source": src}]}).encode("utf-8")
        try:
            got = plugin_roots(parse_repo_marketplace(raw))
        except BuildError as exc:
            got = str(exc)
        expect("B10", (got == [("aiqt", "plugin/aiqt")]) if ok else
               (isinstance(got, str) and "is not a relative ./ path inside the repository" in got),
               "plugin source {!r} must be {} (got {!r})".format(src, "accepted" if ok else "refused", got))
    # A development tree whose hooks plugin source escapes the root (.//<absolute path>) is exit 2 under --check, so
    # no host path outside the repository is examined; and --out creates nothing.
    outside = tmp / "b10-outside" / "aiqt-hooks"
    (outside / ".claude-plugin").mkdir(parents=True)
    (outside / ".claude-plugin/plugin.json").write_text(_fx_manifest("aiqt-hooks", v, ["aiqt"]), encoding="utf-8")
    r = _fx_tree(tmp / "b10-escape", tree_version="1.1.1-dev\n")
    mp_obj = json.loads((r / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    mp_obj["plugins"][1]["source"] = "./" + str(outside)
    (r / ".claude-plugin/marketplace.json").write_text(json.dumps(mp_obj), encoding="utf-8")
    rc, _out, err = _captured(run_check, r)
    want = "plugin aiqt-hooks source {!r} is not a relative ./ path inside the repository".format("./" + str(outside))
    expect("B10", rc == 2 and want in err, "an escaping plugin source must be exit 2 under --check naming {!r} (exit "
           "{}: {!r})".format(want, rc, err[-300:]))
    rc, _out, err = _captured(run_out, r, tmp / "b10-escape-out")
    expect("B10", rc == 2 and want in err and not (tmp / "b10-escape-out").exists(),
           "--out must refuse an escaping plugin source naming {!r} (exit {}: {!r})".format(want, rc, err[-300:]))
    # A plugin root reached through a symlink (its parent plugin/, or the root itself) is exit 2 under --check on a
    # development tree, where no archive walk would refuse it.
    def b10_linked_parent(t):
        os.rename(t / "plugin", t / "real-plugin")
        os.symlink("real-plugin", t / "plugin")

    def b10_linked_root(t):
        os.rename(t / "plugin/aiqt-hooks", t / "real-hooks")
        os.symlink("../real-hooks", t / "plugin/aiqt-hooks")

    for label, mutate, want in (
            ("linked-parent", b10_linked_parent, "plugin aiqt root plugin/aiqt: plugin is a symlink"),
            ("linked-root", b10_linked_root, "plugin aiqt-hooks root plugin/aiqt-hooks: plugin/aiqt-hooks is a symlink")):
        r = _fx_tree(tmp / ("b10-" + label), tree_version="1.1.1-dev\n")
        mutate(r)
        rc, _out, err = _captured(run_check, r)
        expect("B10", rc == 2 and want in err, "{}: --check must be exit 2 naming {!r} (exit {}: {!r})".format(
            label, want, rc, err[-300:]))
    # The gensrc registry is judged on every run, the hooks manifest present: malformed sources, an unreadable or
    # non-JSON registry, and a source naming a path outside the repository are each exit 2 under --check on a
    # development tree (they passed while the manifest existed).
    def b10_sources(value):
        def mutate(t):
            path = t / ".aiqt/gensrc.json"
            reg = json.loads(path.read_text(encoding="utf-8"))
            reg["generated"][0]["sources"] = value
            path.write_text(json.dumps(reg), encoding="utf-8")
        return mutate

    malformed = "the gensrc registry is malformed: "
    for label, mutate, want in (
            ("sources-int", b10_sources(5), malformed + "the sources of target"),
            ("sources-int-item", b10_sources([5]), malformed + "the sources of target"),
            ("sources-string", b10_sources(".aiqt/core/hooks/manifest.toml"), malformed + "the sources of target"),
            ("sources-absolute", b10_sources(["/etc/passwd"]), malformed + "source '/etc/passwd' of target"),
            ("sources-dotdot", b10_sources(["../outside.toml"]), malformed + "source '../outside.toml' of target"),
            ("sources-empty", b10_sources([""]), malformed + "source '' of target"),
            ("registry-missing", lambda t: os.unlink(t / ".aiqt/gensrc.json"),
             "cannot read the gensrc registry (.aiqt/gensrc.json)"),
            ("registry-not-json", lambda t: (t / ".aiqt/gensrc.json").write_text("{", encoding="utf-8"),
             malformed)):
        r = _fx_bridge_tree(tmp / ("b10-dev-" + label), tree_version="1.1.1-dev\n")
        mutate(r)
        rc, _out, err = _captured(run_check, r)
        expect("B10", rc == 2 and want in err, "{}: --check on a development tree with the hooks manifest present "
               "must be exit 2 naming {!r} (exit {}: {!r})".format(label, want, rc, err[-300:]))
    r = _fx_bridge_tree(tmp / "b10-write-sources", listed=names + [archive_name("aiqt-enforcement", v)])
    b10_sources(5)(r)
    rc, _out, err = _captured(run_write, r)
    expect("B10", rc == 2 and malformed in err and not (r / "site/downloads").exists(),
           "malformed sources must be exit 2 under the default run, writing nothing (exit {}: {!r})".format(
               rc, err[-300:]))
    # The release record: a [[release]] version that is missing or not X.Y.Z is exit 2, never skipped.
    for label, rel in (("missing", {"title": "r"}), ("short", {"version": "1.1"}), ("int", {"version": 3})):
        try:
            parse_releases({"release": [rel]})
            got = None
        except BuildError as exc:
            got = str(exc)
        expect("B10", got is not None and "not X.Y.Z" in got,
               "a [[release]] version {} must be refused (got {!r})".format(label, got))
    # The skill archive digest SHA256SUMS lists: a value other than sha256 and 64 lowercase hex is exit 2 (it was
    # written into SHA256SUMS, dropped, or crashed render_sums with UnicodeEncodeError).
    plug = {"aiqt": "a" * 64, "aiqt-hooks": "b" * 64}
    skill = "site/downloads/" + skill_archive_name(v)
    for label, value in (("not-hex", "sha256:not-hex"), ("non-ascii", "sha256:ÿ"), ("md5", "md5:" + "c" * 32),
                         ("not-string", 5)):
        arts = {skill: value}
        arts.update({"site/downloads/" + archive_name(p, v): "sha256:" + hx for p, hx in plug.items()})
        try:
            sums_entries([(v, arts)], v, list(plug), plug)
            got = None
        except BuildError as exc:
            got = str(exc)
        expect("B10", got is not None and "not sha256 and 64 lowercase hex" in got,
               "a skill archive digest {} must be refused (got {!r})".format(label, got))
    for label, value in (("not-hex", "sha256:not-hex"), ("non-ascii", "sha256:ÿ")):
        r = _released_tree(tmp / ("b10-skill-" + label))
        if r is None:
            expect("B10", False, "the released fixture for the skill digest row {} could not be built".format(label))
            continue
        digests = {n: sha256_hex((r / "site/downloads" / n).read_bytes()) for n in names}
        text = _fx_changelog([("1.0.5", None), (v, digests)]) + '"{}" = "{}"\n'.format(skill, value)
        (r / "changelog.toml").write_text(text, encoding="utf-8")
        sums_before = (r / "site/downloads/SHA256SUMS").read_bytes()
        for mode, fn in (("--check", run_check), ("the default run", run_write)):
            try:
                rc, _out, err = _captured(fn, r)
            except Exception as exc:
                rc, err = "raised {}".format(type(exc).__name__), ""
            expect("B10", rc == 2 and "not sha256 and 64 lowercase hex" in err,
                   "{}: {} on a recorded skill digest that is not sha256 hex must be exit 2 (exit {}: {!r})".format(
                       label, mode, rc, err[-300:]))
        expect("B10", (r / "site/downloads/SHA256SUMS").read_bytes() == sums_before,
               "{}: SHA256SUMS must not be rewritten from a malformed skill digest".format(label))
    # A development tree with no [bridge] table: --check applies the identity and dependency gates --out applies, at
    # the build version, to every plugin's working-tree plugin.json (they passed until --out).
    r = _fx_tree(tmp / "b10-dev-latest", tree_version="1.1.1-dev\n", plugin_version="latest")
    rc, out, err = _captured(run_check, r)
    want = "T5 the development build version cannot be told: plugin aiqt plugin.json version 'latest' is not X.Y.Z"
    expect("B10", rc == 1 and want in out, "a non-X.Y.Z build version must be the --check finding {!r} (exit {}: "
           "{!r})".format(want, rc, (out + err)[-300:]))
    r = _fx_tree(tmp / "b10-dev-range", tree_version="1.1.1-dev\n", deps=[{"name": "aiqt", "version": ">=1.0.0"}])
    rc, out, err = _captured(run_check, r)
    want = "T6 (at the build version 1.1.1) plugin aiqt-hooks: dependency {'name': 'aiqt', 'version': '>=1.0.0'}"
    expect("B10", rc == 1 and want in out, "a range pin must be the --check finding {!r} (exit {}: {!r})".format(
        want, rc, (out + err)[-300:]))
    r = _fx_tree(tmp / "b10-dev-hooks-version", tree_version="1.1.1-dev\n")
    (r / "plugin/aiqt-hooks/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt-hooks", "1.1.0", ["aiqt"]),
                                                                     encoding="utf-8")
    rc, out, err = _captured(run_check, r)
    want = "T5 plugin aiqt-hooks: working-tree plugin.json version '1.1.0' is not the build version 1.1.1"
    expect("B10", rc == 1 and want in out, "a plugin at another version than the build version must be the --check "
           "finding {!r} (exit {}: {!r})".format(want, rc, (out + err)[-300:]))
    r = _fx_bridge_tree(tmp / "b10-dev-enforcement-range", tree_version="1.1.1-dev\n")
    (r / "plugin/aiqt-enforcement/.claude-plugin/plugin.json").write_text(
        _fx_manifest("aiqt-enforcement", v, [{"name": "aiqt", "version": ">=1.0.0"}]), encoding="utf-8")
    rc, out, err = _captured(run_check, r)
    want = "T6 (at the build version 1.1.1) plugin aiqt-enforcement: dependency"
    expect("B10", rc == 1 and want in out, "an enforcement plugin range pin beside a [bridge] table must be the "
           "--check finding {!r} (exit {}: {!r})".format(want, rc, (out + err)[-300:]))
    # Post-lstat swaps (os.lstat patched for one path, and os.stat for its name beneath its own directory's handle, to
    # report a regular file, the swap a race would make): a bridge NOTICE that opens as a directory is the leg (e)
    # finding (fstat), and one that is a symlink is exit 2 (O_NOFOLLOW); a hosted marketplace that opens as a FIFO
    # (O_NONBLOCK, then fstat), or is a symlink, is exit 2.
    real_lstat, real_stat = os.lstat, os.stat

    def swapped_run(r, rel, fn):
        target, regular_st = str(r / rel), real_lstat(r / "VERSION")
        name, parent_st = os.path.basename(target), real_stat(os.path.dirname(target))

        def fake(p, *args, **kwargs):
            return regular_st if str(p) == target else real_lstat(p, *args, **kwargs)

        def fake_stat(p, *args, **kwargs):
            dfd = kwargs.get("dir_fd")
            if dfd is not None and p == name and os.path.samestat(os.fstat(dfd), parent_st):
                return regular_st
            return real_stat(p, *args, **kwargs)

        # The stand-in joins the platform sets _confinement_available reads, as os.stat is in them, for this run only.
        os.lstat, os.stat = fake, fake_stat
        os.supports_dir_fd.add(fake_stat)
        os.supports_follow_symlinks.add(fake_stat)
        try:
            return _captured(fn, r)
        finally:
            os.lstat, os.stat = real_lstat, real_stat
            os.supports_dir_fd.discard(fake_stat)
            os.supports_follow_symlinks.discard(fake_stat)

    notice = "plugin/aiqt-hooks/NOTICE"
    for label, kind, tree, rel, want_rc, want in (
            ("notice-dir", "dir", "bridge", notice, 1, notice + " changed type after its lstat"),
            ("notice-link", "link", "bridge", notice, 2, "cannot read "),
            ("catalog-fifo", "fifo", "plain", "site/marketplace.json", 2,
             "site/marketplace.json changed type after its fstatat"),
            ("catalog-link", "link", "plain", "site/marketplace.json", 2, "cannot read site/marketplace.json")):
        base = tmp / ("b10-swap-" + label)
        r = (_fx_bridge_tree if tree == "bridge" else _fx_tree)(base, tree_version="1.1.1-dev\n")
        if (r / rel).exists():
            os.unlink(r / rel)
        if kind == "dir":
            (r / rel).mkdir()
        elif kind == "fifo":
            os.mkfifo(r / rel)
        else:
            (r / "linked-target").write_text("notice\n", encoding="utf-8")
            os.symlink(str(r / "linked-target"), r / rel)
        rc, out, err = swapped_run(r, rel, run_check)
        expect("B10", rc == want_rc and want in (out + err), "{}: a file swapped after its lstat must be exit {} "
               "naming {!r} (exit {}: {!r})".format(label, want_rc, want, rc, (out + err)[-300:]))
    # A symlinked site/ is exit 2 under --check: the hosted marketplace is never read through a link.
    r = _fx_tree(tmp / "b10-site-link", tree_version="1.1.1-dev\n")
    os.rename(r / "site", tmp / "b10-real-site")
    os.symlink(str(tmp / "b10-real-site"), r / "site")
    rc, _out, err = _captured(run_check, r)
    want = "site is not a directory (a symlink or a file)"
    expect("B10", rc == 2 and want in err, "a symlinked site/ must be exit 2 under --check naming {!r} (exit {}: "
           "{!r})".format(want, rc, err[-300:]))
    _self_test_b11(tmp, expect)
    _self_test_b12(tmp, expect)


def _run_mode(fn, *args):
    """(exit, stdout + stderr) of fn(*args); an exception that escapes is reported as its type, never as an exit."""
    try:
        rc, out, err = _captured(fn, *args)
    except Exception as exc:
        return "raised {}: {}".format(type(exc).__name__, exc), ""
    return rc, out + err


def _self_test_b11(tmp, expect):
    """B11: every read and write path, in every run mode, refuses a symlinked or escaping component (each is
    opened beneath a directory handle with O_NOFOLLOW), and a NUL byte in a manifest path is exit 2. Each row named
    "changed" below failed at 7bf8564: it passed, wrote outside the fixture or raised. The rows
    named "coverage" held there too and pin the outcome per run mode."""
    v = _FX_V
    names = [archive_name("aiqt", v), archive_name("aiqt-hooks", v)]
    linked = "is not a directory (a symlink or a file)"

    def outside_copy(r, rel, label):
        """Move r/rel to an outside directory and leave a symlink to it at r/rel; the outside path."""
        target = tmp / ("b11-outside-" + label)
        os.rename(r / rel, target)
        os.symlink(str(target), r / rel)
        return target

    # changed, default run: a symlinked site/. It wrote SHA256SUMS outside, exit 0.
    r = _released_tree(tmp / "b11-write-site-link")
    if r is None:
        expect("B11", False, "the released fixture for the site/ link rows could not be built")
        return
    out_site = outside_copy(r, "site", "write-site")
    os.unlink(out_site / "downloads/SHA256SUMS")
    rc, text = _run_mode(run_write, r)
    expect("B11", rc == 2 and "site " + linked in text and not (out_site / "downloads/SHA256SUMS").exists(),
           "default run, symlinked site/: must be exit 2 naming {!r} and write nothing outside (exit {}: {!r})".format(
               "site " + linked, rc, text[-300:]))
    # changed, default run and --check: a symlinked site/downloads. Both were exit 0.
    for mode, fn in (("default run", run_write), ("--check", run_check)):
        r = _released_tree(tmp / ("b11-downloads-link-" + mode.strip("-").replace(" ", "-")))
        out_dl = outside_copy(r, "site/downloads", "downloads-" + mode.strip("-").replace(" ", "-"))
        os.unlink(out_dl / "SHA256SUMS")
        rc, text = _run_mode(fn, r)
        expect("B11", rc == 2 and "site/downloads " + linked in text and not (out_dl / "SHA256SUMS").exists(),
               "{}, symlinked site/downloads: must be exit 2 naming {!r}, writing nothing outside (exit {}: "
               "{!r})".format(mode, "site/downloads " + linked, rc, text[-300:]))
    # changed, default run and --check: a release file that is itself a symlink (site/downloads/SHA256SUMS to an
    # outside copy). The default run read its earlier bytes through the link and --check compared them (exit 0).
    for mode, fn in (("default run", run_write), ("--check", run_check)):
        r = _released_tree(tmp / ("b11-sums-link-" + mode.strip("-").replace(" ", "-")))
        outside = tmp / ("b11-outside-sums-" + mode.strip("-").replace(" ", "-"))
        outside.write_bytes((r / "site/downloads/SHA256SUMS").read_bytes())
        os.unlink(r / "site/downloads/SHA256SUMS")
        os.symlink(str(outside), r / "site/downloads/SHA256SUMS")
        before = outside.read_bytes()
        rc, text = _run_mode(fn, r)
        expect("B11", rc == 2 and "SHA256SUMS" in text and outside.read_bytes() == before
               and os.path.islink(r / "site/downloads/SHA256SUMS"),
               "{}, symlinked SHA256SUMS: must be exit 2 naming it, never reading or writing through it (exit {}: "
               "{!r})".format(mode, rc, text[-300:]))
    # changed, --check and default run: a symlinked changelog.toml (to an honest outside copy) was read through.
    r = _fx_tree(tmp / "b11-check-changelog-link", tree_version="1.1.1-dev\n")
    outside_copy(r, "changelog.toml", "check-changelog")
    rc, text = _run_mode(run_check, r)
    expect("B11", rc == 2 and "cannot read changelog.toml" in text,
           "--check, symlinked changelog.toml: must be exit 2 (exit {}: {!r})".format(rc, text[-300:]))
    r = _released_tree(tmp / "b11-write-changelog-link")
    outside_copy(r, "changelog.toml", "write-changelog")
    rc, text = _run_mode(run_write, r)
    expect("B11", rc == 2 and "cannot read changelog.toml" in text,
           "default run, symlinked changelog.toml: must be exit 2 (exit {}: {!r})".format(rc, text[-300:]))
    # changed, --check on a development tree: a static symlink at the plugin root's .claude-plugin
    # was read through (exit 0 with an honest outside plugin.json). Coverage: the default run and --out
    # refused it before (the member walk), and still do.
    claude_link = "plugin/aiqt-hooks/.claude-plugin " + linked
    r = _fx_tree(tmp / "b11-check-claude-link", tree_version="1.1.1-dev\n")
    outside_copy(r, "plugin/aiqt-hooks/.claude-plugin", "check-claude")
    rc, text = _run_mode(run_check, r)
    expect("B11", rc == 2 and claude_link in text, "--check, symlinked .claude-plugin: must be exit 2 naming {!r} "
           "(exit {}: {!r})".format(claude_link, rc, text[-300:]))
    r = _fx_tree(tmp / "b11-write-claude-link", listed=names)
    outside_copy(r, "plugin/aiqt-hooks/.claude-plugin", "write-claude")
    rc, text = _run_mode(run_write, r)
    expect("B11", rc == 2 and not (r / "site/downloads" / names[0]).exists(),
           "default run, symlinked .claude-plugin (coverage): must be exit 2 writing nothing (exit {}: {!r})".format(
               rc, text[-300:]))
    rc, text = _run_mode(run_out, r, tmp / "b11-out-claude-link")
    expect("B11", rc == 2 and not (tmp / "b11-out-claude-link").exists(),
           "--out, symlinked .claude-plugin (coverage): must be exit 2 creating nothing (exit {}: {!r})".format(
               rc, text[-300:]))
    # changed, every mode: a NUL byte in a plugin source raised ValueError under --check and the default
    # run, and --out gave exit 2 for another reason; each is now exit 2 naming the NUL.
    nul = "holds a NUL byte or another control character"
    for mode, tree_version in (("--check", "1.1.1-dev\n"), ("default run", "1.1.1\n"), ("--out", "1.1.1\n")):
        label = mode.strip("-").replace(" ", "-")
        r = _fx_tree(tmp / ("b11-nul-" + label), tree_version=tree_version, listed=names)
        mp_obj = json.loads((r / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        mp_obj["plugins"][1]["source"] = "./plugin/aiqt-ho\u0000oks"
        (r / ".claude-plugin/marketplace.json").write_text(json.dumps(mp_obj), encoding="utf-8")
        args = (r, tmp / ("b11-nul-out-" + label)) if mode == "--out" else (r,)
        rc, text = _run_mode({"--check": run_check, "default run": run_write, "--out": run_out}[mode], *args)
        expect("B11", rc == 2 and nul in text, "{}, a NUL byte in a plugin source: must be exit 2 naming {!r} (exit "
               "{}: {!r})".format(mode, nul, rc, text[-300:]))
    # changed, --check: registry entries. A NUL in a source, a kind outside GENSRC_KINDS
    # and a file target outside the repository passed; a deeply nested registry raised RecursionError. Coverage: a
    # missing kind and a file entry with no target (branches that no earlier row pinned).
    def registry(mutate):
        def apply(t):
            path = t / ".aiqt/gensrc.json"
            reg = json.loads(path.read_text(encoding="utf-8"))
            mutate(reg["generated"])
            path.write_text(json.dumps(reg), encoding="utf-8")
        return apply

    malformed = "the gensrc registry is malformed: "
    for label, mutate, want in (
            ("nul-source", registry(lambda g: g[0].__setitem__("sources", ["a\u0000b"])), malformed + "source 'a\\x00b'"),
            ("unknown-kind", registry(lambda g: g.append({"kind": "weird", "target": "x"})),
             malformed + "an entry has kind 'weird', not one of block, file, tree"),
            ("target-escape", registry(lambda g: g.append({"kind": "file", "target": "../x"})),
             malformed + "target '../x' has an empty"),
            ("nested", lambda t: (t / ".aiqt/gensrc.json").write_text('{"generated": ' + "[" * 200000,
                                                                     encoding="utf-8"), malformed),
            ("no-kind", registry(lambda g: g.append({"target": "x"})), malformed + "an entry has no string kind"),
            ("no-target", registry(lambda g: g.append({"kind": "file"})),
             malformed + "a file entry has no non-empty string target")):
        r = _fx_tree(tmp / ("b11-registry-" + label), tree_version="1.1.1-dev\n")
        mutate(r)
        rc, text = _run_mode(run_check, r)
        expect("B11", rc == 2 and want in text, "--check, registry {}: must be exit 2 naming {!r} (exit {}: "
               "{!r})".format(label, want, rc, text[-300:]))
    # GENSRC_KINDS is tools/gen_gensrc.py's KINDS (read statically, never imported here).
    gen_kinds = None
    src = (Path(__file__).resolve().parent / "gen_gensrc.py").read_text(encoding="utf-8")
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "KINDS" for t in node.targets):
            gen_kinds = ast.literal_eval(node.value)
    expect("B11", gen_kinds == set(GENSRC_KINDS), "GENSRC_KINDS {} must equal gen_gensrc KINDS {}".format(
        sorted(GENSRC_KINDS), gen_kinds))
    # changed, --out: a plugin.json that is JSON but not an object raised AttributeError.
    r = _fx_tree(tmp / "b11-out-not-object", tree_version="1.1.1-dev\n")
    (r / "plugin/aiqt/.claude-plugin/plugin.json").write_text("[1]\n", encoding="utf-8")
    rc, text = _run_mode(run_out, r, tmp / "b11-out-not-object-dir")
    want = "plugin aiqt: .claude-plugin/plugin.json is not an object"
    expect("B11", rc == 2 and want in text, "--out, a non-object plugin.json: must be exit 2 naming {!r} (exit {}: "
           "{!r})".format(want, rc, text[-300:]))
    # changed, --check: an ownership [checkout] binary entry that is not a string raised TypeError.
    r = _fx_tree(tmp / "b11-check-ownership", tree_version="1.1.1-dev\n")
    (r / ".aiqt/core/ownership.toml").write_text("[checkout]\nbinary = [{a = 1}]\n", encoding="utf-8")
    rc, text = _run_mode(run_check, r)
    want = "the ownership binary list or BINARY_ALLOW holds an entry that is not a string"
    expect("B11", rc == 2 and want in text, "--check, a non-string ownership entry: must be exit 2 naming {!r} (exit "
           "{}: {!r})".format(want, rc, text[-300:]))
    # changed, --check on a development tree: a hosted entry version that is not X.Y.Z, or a range pin in a hosted
    # entry, passed; N4 names each (exit 1). The unmutated development tree passes.
    for label, index, mutate, want in (
            ("clean", None, None, None),
            ("version", 0, lambda e: e.__setitem__("version", "latest"),
             "N4 hosted plugin 'aiqt': entry version 'latest' is not release 1.1.1"),
            ("range", 1, lambda e: e.__setitem__("dependencies", [{"name": "aiqt", "version": ">=1.0.0"}]),
             "N4 hosted plugin aiqt-hooks: dependency {'name': 'aiqt', 'version': '>=1.0.0'} carries version")):
        r = _released_tree(tmp / ("b11-hosted-" + label))
        (r / "VERSION").write_text("1.1.2-dev\n", encoding="utf-8")
        if mutate is not None:
            hosted = json.loads((r / "site/marketplace.json").read_text(encoding="utf-8"))
            mutate(hosted["plugins"][index])
            (r / "site/marketplace.json").write_text(json.dumps(hosted, indent=2) + "\n", encoding="utf-8")
        rc, text = _run_mode(run_check, r)
        expect("B11", (rc == 0) if want is None else (rc == 1 and want in text),
               "--check on a development tree, hosted {}: must be {} (exit {}: {!r})".format(
                   label, "exit 0" if want is None else "exit 1 naming {!r}".format(want), rc, text[-300:]))


def _self_test_b12(tmp, expect):
    """B12. Each row named "changed" failed at 2360dce: it passed, followed a link out of
    the repository or raised. The row named "coverage" held there too and pins the write side of confinement."""
    v = _FX_V
    names = [archive_name("aiqt", v), archive_name("aiqt-hooks", v)]

    def edit_json(path, fn):
        obj = json.loads(path.read_text(encoding="utf-8"))
        fn(obj)
        path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")

    def dev_released(label):
        r = _released_tree(tmp / ("b12-" + label))
        if r is not None:
            (r / "VERSION").write_text("1.1.2-dev\n", encoding="utf-8")
        return r

    def check(label, rc, text, want_rc, want):
        expect("B12", rc == want_rc and want in text, "{}: must be exit {} naming {!r} (exit {}: {!r})".format(
            label, want_rc, want, rc, text[-300:]))

    def with_argv(argv, fn, *args):
        saved = sys.argv
        sys.argv = argv
        try:
            return _run_mode(fn, *args)
        finally:
            sys.argv = saved

    def range_entry(obj):
        obj["plugins"][1]["dependencies"] = [{"name": "aiqt", "version": ">=1.0.0"}]

    # changed: a range pin in a repository marketplace entry reached the hosted marketplace
    # (default run exit 0, release --check exit 0, --out exit 0, development --check exit 0).
    want = "marketplace entry plugin aiqt-hooks: dependency {'name': 'aiqt', 'version': '>=1.0.0'} carries version"
    r = _fx_tree(tmp / "b12-entry-range", listed=names)
    edit_json(r / ".claude-plugin/marketplace.json", range_entry)
    for label, fn, args in (("default run", run_write, (r,)), ("--check, release state", run_check, (r,)),
                            ("--out", run_out, (r, tmp / "b12-entry-range-out"))):
        rc, text = _run_mode(fn, *args)
        check(label + ", a range in a repository marketplace entry", rc, text, 2, want)
    expect("B12", not (r / "site/marketplace.json").exists() and not (tmp / "b12-entry-range-out").exists(),
           "a range in a repository marketplace entry: nothing may be written")
    r = _fx_tree(tmp / "b12-entry-range-dev", tree_version="1.1.2-dev\n")
    edit_json(r / ".claude-plugin/marketplace.json", range_entry)
    rc, text = _run_mode(run_check, r)
    check("--check on a development tree, a range in a repository marketplace entry", rc, text, 1,
          "T6 (at the build version 1.1.1) " + want)

    # changed: a list as a hosted entry name raised TypeError; parse_catalog refuses it as malformed input (exit 2).
    r = dev_released("hosted-list-name")
    edit_json(r / "site/marketplace.json", lambda o: o["plugins"][1].__setitem__("name", ["aiqt-hooks"]))
    rc, text = _run_mode(run_check, r)
    check("--check on a development tree, a list as a hosted entry name", rc, text, 2,
          "the hosted marketplace has a plugin entry name that is not a string (list)")

    # changed: an unhashable BINARY_ALLOW element raised TypeError.
    r = _fx_tree(tmp / "b12-allow-unhashable", tree_version="1.1.2-dev\n")
    (r / "tools/check_portability.py").write_text("BINARY_ALLOW = {[1]}\n", encoding="utf-8")
    rc, text = _run_mode(run_check, r)
    check("--check, an unhashable BINARY_ALLOW element", rc, text, 2, "cannot read BINARY_ALLOW")

    # changed: a NUL byte in the --out argument raised ValueError in main (Path.resolve).
    r = _fx_tree(tmp / "b12-out-nul", tree_version="1.1.2-dev\n")
    rc, text = with_argv(["build_plugin_release.py", "--out", str(tmp / "b12-out\0nul")], main, r)
    check("--out with a NUL byte", rc, text, 2, "fail-closed")

    # changed: an --out path inside the repository through a symlinked site/ wrote outside it, and
    # main resolved a dangling site/downloads link and created its outside target.
    r = _fx_tree(tmp / "b12-out-site-link", tree_version="1.1.2-dev\n")
    outside = tmp / "b12-out-site-outside"
    os.rename(r / "site", outside)
    os.symlink(str(outside), r / "site")
    rc, text = _run_mode(run_out, r, r / "site" / "newdir")
    check("--out inside the repository through a symlinked site/", rc, text, 2,
          "site is not a directory (a symlink or a file)")
    expect("B12", not (outside / "newdir").exists(), "--out through a symlinked site/ must write nothing outside")
    r = _fx_tree(tmp / "b12-out-dangling", tree_version="1.1.2-dev\n")
    dangling = tmp / "b12-out-dangling-target"
    os.symlink(str(dangling), r / "site/downloads")
    rc, text = with_argv(["build_plugin_release.py", "--out", str(r / "site/downloads")], main, r)
    check("--out at a dangling site/downloads link", rc, text, 2, "site/downloads is not a directory")
    expect("B12", not os.path.lexists(dangling), "--out at a dangling link must not create its target")

    # changed: when plugin 0's build version cannot be told, a later plugin's symlinked
    # .claude-plugin or non-object plugin.json was exit 1 behind the single T5 finding.
    r = _fx_tree(tmp / "b12-early-link", tree_version="1.1.2-dev\n")
    (r / "plugin/aiqt/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt", "1.1.1-dev"), encoding="utf-8")
    os.rename(r / "plugin/aiqt-hooks/.claude-plugin", tmp / "b12-early-link-outside")
    os.symlink(str(tmp / "b12-early-link-outside"), r / "plugin/aiqt-hooks/.claude-plugin")
    rc, text = _run_mode(run_check, r)
    check("--check, no build version and a symlinked later .claude-plugin", rc, text, 2,
          "plugin/aiqt-hooks/.claude-plugin is not a directory")
    r = _fx_tree(tmp / "b12-early-object", tree_version="1.1.2-dev\n")
    (r / "plugin/aiqt/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt", "1.1.1-dev"), encoding="utf-8")
    (r / "plugin/aiqt-hooks/.claude-plugin/plugin.json").write_text("[1]\n", encoding="utf-8")
    rc, text = _run_mode(run_check, r)
    check("--check, no build version and a non-object later plugin.json", rc, text, 2,
          "plugin/aiqt-hooks/.claude-plugin/plugin.json is not an object")

    # changed: a symlinked retained SHA256SUMS passed on a development tree (exit 0), and a
    # symlinked plugin.json was exit 1 under --check while --out refuses it (exit 2).
    r = dev_released("sums-link")
    sums_outside = tmp / "b12-sums-outside"
    sums_outside.write_bytes((r / "site/downloads/SHA256SUMS").read_bytes())
    os.unlink(r / "site/downloads/SHA256SUMS")
    os.symlink(str(sums_outside), r / "site/downloads/SHA256SUMS")
    rc, text = _run_mode(run_check, r)
    check("--check on a development tree, a symlinked SHA256SUMS", rc, text, 2, "site/downloads/SHA256SUMS")
    r = _fx_tree(tmp / "b12-manifest-link", tree_version="1.1.2-dev\n")
    os.rename(r / "plugin/aiqt-hooks/.claude-plugin/plugin.json", tmp / "b12-manifest-link-outside")
    os.symlink(str(tmp / "b12-manifest-link-outside"), r / "plugin/aiqt-hooks/.claude-plugin/plugin.json")
    rc, text = _run_mode(run_check, r)
    check("--check on a development tree, a symlinked plugin.json", rc, text, 2,
          "plugin/aiqt-hooks/.claude-plugin/plugin.json is a symlink")

    # changed: a block registry target that escapes, holds a NUL or is missing; a hosted marketplace
    # with no name or a repeated entry on a development tree; a plugin archive key of another release (all exit 0).
    for label, target in (("escaping", "../outside/x"), ("NUL", "a\0b"), ("missing", None)):
        r = _fx_tree(tmp / ("b12-block-" + label.lower()), tree_version="1.1.2-dev\n")
        entry = {"kind": "block", "sources": ["tools/check_portability.py"]}
        if target is not None:
            entry["target"] = target
        edit_json(r / ".aiqt/gensrc.json", lambda o, e=entry: o["generated"].append(e))
        rc, text = _run_mode(run_check, r)
        check("--check, a block registry entry with a {} target".format(label), rc, text, 2,
              "the gensrc registry is malformed")
    r = dev_released("hosted-no-name")
    edit_json(r / "site/marketplace.json", lambda o: o.pop("name"))
    rc, text = _run_mode(run_check, r)
    check("--check on a development tree, a hosted marketplace with no name", rc, text, 1,
          "N4 the hosted marketplace name None is missing")
    r = dev_released("hosted-repeat")
    edit_json(r / "site/marketplace.json", lambda o: o["plugins"].append(dict(o["plugins"][1])))
    rc, text = _run_mode(run_check, r)
    check("--check on a development tree, a repeated hosted entry", rc, text, 1,
          "N4 hosted plugin 'aiqt-hooks' is listed more than once")
    r = dev_released("cross-version")
    text = (r / "changelog.toml").read_text(encoding="utf-8").replace(
        "[release.artifacts]\n", '[release.artifacts]\n"site/downloads/aiqt-plugin-1.0.9.zip" = "nothex"\n')
    (r / "changelog.toml").write_text(text, encoding="utf-8")
    rc, text = _run_mode(run_check, r)
    check("--check on a development tree, a plugin archive key of another release", rc, text, 2,
          "a plugin archive of release 1.0.9")

    # coverage: the first default run (no record yet), which writes the archives only, with a symlinked
    # site/: write_set is the only gate on that path, so this row pins the write side of confinement.
    r = _fx_tree(tmp / "b12-first-site-link", listed=names)
    first_outside = tmp / "b12-first-site-outside"
    os.rename(r / "site", first_outside)
    os.symlink(str(first_outside), r / "site")
    rc, text = _run_mode(run_write, r)
    check("default run before the record, a symlinked site/", rc, text, 2, "site is not a directory")
    expect("B12", not (first_outside / "downloads").exists(),
           "default run before the record, a symlinked site/: nothing may be written outside")
    _self_test_b13(tmp, expect)
    _self_test_b14(tmp, expect)
    _self_test_b15(tmp, expect)
    _self_test_b16(tmp, expect)


def _captured_strict(fn, *args):
    """(exit, stdout + stderr) of fn(*args) with stdout a strict UTF-8 stream, as a C.UTF-8 or UTF-8 locale gives;
    an exception that escapes (UnicodeEncodeError on a surrogateescape character) is reported as its type."""
    buf, err = io.BytesIO(), io.StringIO()
    out = io.TextIOWrapper(buf, encoding="utf-8", errors="strict")
    try:
        with redirect_stdout(out), redirect_stderr(err):
            rc = fn(*args)
            out.flush()
    except Exception as exc:
        return "raised {}: {}".format(type(exc).__name__, exc), ""
    return rc, buf.getvalue().decode("utf-8") + err.getvalue()


def _two_release_tree(base):
    """A development tree (VERSION 1.1.3-dev) after two packaging cuts, 1.1.1 and 1.1.2: both releases' archives are
    on disk and recorded, the hosted marketplace names 1.1.2, and the 1.1.1 archives are earlier retained ones. None
    when a step of the two cuts fails."""
    v1, v2 = _FX_V, "1.1.2"
    first = [archive_name(p, v1) for p in ("aiqt", "aiqt-hooks")]
    second = [archive_name(p, v2) for p in ("aiqt", "aiqt-hooks")]
    r = _released_tree(base)
    if r is None:
        return None
    own, allow = _fx_lists(first + second)
    files = {".aiqt/core/ownership.toml": own, "tools/check_portability.py": allow, "VERSION": v2 + "\n",
             ".claude-plugin/marketplace.json": _fx_marketplace(v2),
             "plugin/aiqt/.claude-plugin/plugin.json": _fx_manifest("aiqt", v2),
             "plugin/aiqt-hooks/.claude-plugin/plugin.json": _fx_manifest("aiqt-hooks", v2, ["aiqt"])}
    for rel, text in files.items():
        (r / rel).write_text(text, encoding="utf-8")
    d1 = {n: sha256_hex((r / "site/downloads" / n).read_bytes()) for n in first}
    (r / "changelog.toml").write_text(_fx_changelog([("1.0.5", None), (v1, d1), (v2, None)]), encoding="utf-8")
    if _quiet(run_write, r) != 0 or not all((r / "site/downloads" / n).is_file() for n in second):
        return None
    d2 = {n: sha256_hex((r / "site/downloads" / n).read_bytes()) for n in second}
    (r / "changelog.toml").write_text(_fx_changelog([("1.0.5", None), (v1, d1), (v2, d2)]), encoding="utf-8")
    if _quiet(run_write, r) != 0:
        return None
    (r / "VERSION").write_text("1.1.3-dev\n", encoding="utf-8")
    return r


def _self_test_b13(tmp, expect):
    """B13. Each row named "changed" failed at a9faea7: it passed (exit 0), wrote through a
    link or raised. The row named "coverage" held there too."""
    v = _FX_V
    names = [archive_name("aiqt", v), archive_name("aiqt-hooks", v)]

    def check(label, rc, text, want_rc, want):
        expect("B13", rc == want_rc and want in text, "{}: must be exit {} naming {!r} (exit {}: {!r})".format(
            label, want_rc, want, rc, text[-300:]))

    def dev_released(label):
        r = _released_tree(tmp / ("b13-" + label))
        if r is not None:
            (r / "VERSION").write_text("1.1.2-dev\n", encoding="utf-8")
        return r

    def replace_in(path, old, new):
        text = path.read_text(encoding="utf-8")
        expect("B13", old in text, "fixture text {!r} missing from {}".format(old, path))
        path.write_text(text.replace(old, new), encoding="utf-8")

    # changed: an --out path through an alias of the root followed a symlinked site/ out of the
    # repository (exit 0, written outside).
    r = _fx_tree(tmp / "b13-alias", tree_version="1.1.2-dev\n")
    outside = tmp / "b13-alias-site-outside"
    os.rename(r / "site", outside)
    os.symlink(str(outside), r / "site")
    os.symlink(str(r), tmp / "b13-alias-link")
    rc, text = _run_mode(run_out, r, tmp / "b13-alias-link" / "site" / "newdir")
    check("--out through an alias of the root and a symlinked site/", rc, text, 2, "site is not a directory")
    expect("B13", not (outside / "newdir").exists(), "--out through an alias of the root must write nothing outside")
    # changed: an --out path whose parent is a link to site/ followed a symlinked site/downloads.
    r = _fx_tree(tmp / "b13-parent-link", tree_version="1.1.2-dev\n")
    dl_outside = tmp / "b13-parent-link-downloads"
    dl_outside.mkdir()
    os.symlink(str(dl_outside), r / "site/downloads")
    os.symlink(str(r / "site"), tmp / "b13-parent-link-site")
    rc, text = _run_mode(run_out, r, tmp / "b13-parent-link-site" / "downloads" / "new")
    check("--out whose parent links to site/, over a symlinked site/downloads", rc, text, 2,
          "site/downloads is not a directory")
    expect("B13", not (dl_outside / "new").exists(), "--out through a parent link must write nothing outside")
    # coverage: an --out path through an alias of the root with a real site/ is written beneath the root's handle.
    r = _fx_tree(tmp / "b13-alias-real", tree_version="1.1.2-dev\n")
    os.symlink(str(r), tmp / "b13-alias-real-link")
    rc, text = _run_mode(run_out, r, tmp / "b13-alias-real-link" / "site" / "newdir")
    expect("B13", rc == 0 and (r / "site/newdir/SHA256SUMS").is_file(),
           "--out through an alias of the root with a real site/ must build there (exit {}: {!r})".format(
               rc, text[-300:]))

    # changed: a dependency with a trailing @ (an empty marketplace) passed in every mode.
    want = "dependency 'aiqt@' names an empty marketplace after @"
    r = _fx_tree(tmp / "b13-at", tree_version="1.1.2-dev\n", deps=("aiqt@",))
    rc, text = _run_mode(run_out, r, tmp / "b13-at-out")
    check("--out, a trailing @ dependency", rc, text, 2, want)
    expect("B13", not (tmp / "b13-at-out").exists(), "--out, a trailing @ dependency: nothing may be written")
    rc, text = _run_mode(run_check, r)
    check("--check on a development tree, a trailing @ dependency", rc, text, 1, want)
    r = _fx_tree(tmp / "b13-at-release", listed=names, deps=("aiqt@",))
    rc, text = _run_mode(run_write, r)
    check("default run, a trailing @ dependency", rc, text, 2, want)

    # changed: a deeply nested BINARY_ALLOW raised MemoryError (a traceback, not exit 2).
    r = _fx_tree(tmp / "b13-allow-deep", tree_version="1.1.2-dev\n")
    (r / "tools/check_portability.py").write_text("BINARY_ALLOW = " + "-" * 100000 + "1\n", encoding="utf-8")
    rc, text = _run_mode(run_check, r)
    check("--check, a deeply nested BINARY_ALLOW", rc, text, 2, "cannot read BINARY_ALLOW")

    # changed: a non-UTF-8 --out name or bridge-root stray raised UnicodeEncodeError on a strict
    # UTF-8 stdout.
    r = _fx_tree(tmp / "b13-out-name", tree_version="1.1.2-dev\n")
    rc, text = _captured_strict(run_out, r, Path(str(tmp / "b13-out-name-out") + "-\udcff"))
    check("--out with a non-UTF-8 name, strict UTF-8 stdout", rc, text, 0, "built version 1.1.1 into")
    r = _fx_bridge_tree(tmp / "b13-stray-name", tree_version="1.1.1-dev\n")
    (r / "plugin/aiqt-hooks/x\udcff").write_text("x\n", encoding="utf-8")
    rc, text = _captured_strict(run_check, r)
    check("--check, a non-UTF-8 bridge-root stray, strict UTF-8 stdout", rc, text, 1,
          "plugin/aiqt-hooks/x\\udcff is a stray")

    # changed: an earlier retained archive replaced by a dangling symlink, and a symlinked,
    # malformed-block or non-UTF-8 site/_redirects on a development tree, passed --check (exit 0).
    r = _two_release_tree(tmp / "b13-retained")
    if r is None:
        expect("B13", False, "the two-release fixture could not be built")
    else:
        rc, text = _run_mode(run_check, r)
        check("--check, the clean two-release development tree", rc, text, 0, "PASS")
        os.unlink(r / "site/downloads" / names[0])
        os.symlink(str(tmp / "b13-retained-missing.zip"), r / "site/downloads" / names[0])
        rc, text = _run_mode(run_check, r)
        check("--check, an earlier retained archive replaced by a dangling symlink", rc, text, 2,
              "site/downloads/" + names[0])
    for label, setup, want in (
            ("symlink", "link", "site/_redirects"),
            ("block", (REDIRECT_BEGIN + "\n" + REDIRECT_BEGIN + "\n").encode("utf-8"),
             "malformed generated alias block"),
            ("utf8", b"\xff\xfe\n", "cannot read site/_redirects")):
        r = dev_released("redirects-" + label)
        if r is None:
            expect("B13", False, "the released fixture for _redirects {} could not be built".format(label))
            continue
        if setup == "link":
            (tmp / "b13-redirects-outside").write_bytes((r / "site/_redirects").read_bytes())
            os.unlink(r / "site/_redirects")
            os.symlink(str(tmp / "b13-redirects-outside"), r / "site/_redirects")
        else:
            (r / "site/_redirects").write_bytes(setup)
        rc, text = _run_mode(run_check, r)
        check("--check on a development tree, site/_redirects " + label, rc, text, 2, want)

    # changed: a malformed recorded skill zip digest passed --check on a development
    # tree and for an earlier retained release (exit 0).
    skill_value = '"site/downloads/{}" = "nothex"\n'.format(skill_archive_name(v))
    r = dev_released("skill-digest")
    if r is not None:
        replace_in(r / "changelog.toml", "[release.artifacts]\n", "[release.artifacts]\n" + skill_value)
        rc, text = _run_mode(run_check, r)
        check("--check on a development tree, a malformed skill zip digest", rc, text, 2, skill_archive_name(v))
    r = _two_release_tree(tmp / "b13-retained-skill")
    if r is not None:
        text = (r / "changelog.toml").read_text(encoding="utf-8")
        at = text.index('version = "{}"'.format(v))
        at = text.index("[release.artifacts]\n", at) + len("[release.artifacts]\n")
        (r / "changelog.toml").write_text(text[:at] + skill_value + text[at:], encoding="utf-8")
        rc, text = _run_mode(run_check, r)
        check("--check, a malformed skill zip digest of an earlier retained release", rc, text, 2,
              skill_archive_name(v))

    # changed: NaN or Infinity in a JSON input, and a slash-mismatched registry target, passed.
    r = _fx_tree(tmp / "b13-nan-mp", tree_version="1.1.2-dev\n")
    replace_in(r / ".claude-plugin/marketplace.json", '"description": "skill"', '"description": NaN')
    rc, text = _run_mode(run_check, r)
    check("--check, NaN in the repository marketplace", rc, text, 2, "non-standard JSON constant NaN")
    r = _fx_tree(tmp / "b13-inf-manifest", tree_version="1.1.2-dev\n")
    replace_in(r / "plugin/aiqt-hooks/.claude-plugin/plugin.json", '"description": "d"', '"description": Infinity')
    rc, text = _run_mode(run_out, r, tmp / "b13-inf-manifest-out")
    check("--out, Infinity in a plugin.json", rc, text, 2, "non-standard JSON constant Infinity")
    for label, old, new in (("a file target ending with /", '"plugin/aiqt/LICENSE"', '"plugin/aiqt/LICENSE/"'),
                            ("a tree target without /", '"plugin/aiqt/skills/"', '"plugin/aiqt/skills"')):
        r = _fx_tree(tmp / ("b13-gensrc-" + label.replace(" ", "-").replace("/", "s")), tree_version="1.1.2-dev\n")
        replace_in(r / ".aiqt/gensrc.json", old, new)
        rc, text = _run_mode(run_check, r)
        check("--check, " + label, rc, text, 2, "a tree target ends with / and a file or block target does not")


def _self_test_b14(tmp, expect):
    """B14. Each row named "changed" failed at dd0ed55: it passed (exit 0), wrote outside
    the repository or into an existing directory. The row named "coverage" held there too."""
    v = _FX_V
    dev = "1.1.2-dev\n"

    def check(label, rc, text, want_rc, want):
        expect("B14", rc == want_rc and want in text, "{}: must be exit {} naming {!r} (exit {}: {!r})".format(
            label, want_rc, want, rc, text[-300:]))

    def replace_in(path, old, new):
        text = path.read_text(encoding="utf-8")
        expect("B14", old in text, "fixture text {!r} missing from {}".format(old, path))
        path.write_text(text.replace(old, new), encoding="utf-8")

    # changed: an --out parent linking to the repository's symlinked site/ itself, or to its
    # symlinked site/downloads, was judged outside the repository (os.path.realpath followed the inner link) and
    # written outside (exit 0).
    r = _fx_tree(tmp / "b14-site-link", tree_version=dev)
    outside = tmp / "b14-site-outside"
    os.rename(r / "site", outside)
    os.symlink(str(outside), r / "site")
    os.symlink(str(r / "site"), tmp / "b14-site-link-to-site")
    rc, text = _run_mode(run_out, r, tmp / "b14-site-link-to-site" / "newdir")
    check("--out whose parent links to a symlinked site/", rc, text, 2, "site is not a directory")
    expect("B14", not (outside / "newdir").exists(), "--out through a link to a symlinked site/ wrote outside")
    r = _fx_tree(tmp / "b14-dl-link", tree_version=dev)
    dl_outside = tmp / "b14-dl-outside"
    dl_outside.mkdir()
    os.symlink(str(dl_outside), r / "site/downloads")
    os.symlink(str(r / "site/downloads"), tmp / "b14-dl-link-to-dl")
    rc, text = _run_mode(run_out, r, tmp / "b14-dl-link-to-dl" / "new")
    check("--out whose parent links to a symlinked site/downloads", rc, text, 2, "site/downloads is not a directory")
    expect("B14", not (dl_outside / "new").exists(), "--out through a link to a symlinked site/downloads wrote outside")
    # coverage: a link to a real site/ is written beneath the root's handle, and a plain outside path as given.
    r = _fx_tree(tmp / "b14-real-site", tree_version=dev)
    os.symlink(str(r / "site"), tmp / "b14-real-site-link")
    rc, text = _run_mode(run_out, r, tmp / "b14-real-site-link" / "new")
    expect("B14", rc == 0 and (r / "site/new/SHA256SUMS").is_file(),
           "--out through a link to a real site/ must build there (exit {}: {!r})".format(rc, text[-300:]))
    rc, text = _run_mode(run_out, r, tmp / "b14-plain-out")
    expect("B14", rc == 0 and (tmp / "b14-plain-out/SHA256SUMS").is_file(),
           "--out to a plain outside path must build there (exit {}: {!r})".format(rc, text[-300:]))

    # changed: a number literal overflowing to infinity (1e999) passed and was written into the
    # hosted marketplace as Infinity.
    want = "outside the finite double range"
    r = _fx_tree(tmp / "b14-inf-number", tree_version=dev)
    replace_in(r / ".claude-plugin/marketplace.json", '"description": "skill"', '"description": 1e999')
    rc, text = _run_mode(run_out, r, tmp / "b14-inf-number-out")
    check("--out, 1e999 in the repository marketplace", rc, text, 2, want)
    expect("B14", not (tmp / "b14-inf-number-out").exists(), "--out, 1e999: nothing may be written")
    rc, text = _run_mode(run_check, r)
    check("--check on a development tree, 1e999 in the repository marketplace", rc, text, 2, want)
    r = _fx_tree(tmp / "b14-inf-release", listed=[archive_name("aiqt", v), archive_name("aiqt-hooks", v)])
    replace_in(r / "plugin/aiqt-hooks/.claude-plugin/plugin.json", '"description": "d"', '"description": -1e999')
    rc, text = _run_mode(run_write, r)
    check("default run, -1e999 in a plugin.json", rc, text, 2, want)
    try:
        render_catalog({"name": "mk", "x": float("inf"), "plugins": []}, v, {})
        expect("B14", False, "render_catalog must refuse a non-finite float (allow_nan=False)")
    except ValueError:
        pass

    # changed: an object dependency with an explicit null marketplace or version passed.
    for label, dep, want in (("version", {"name": "aiqt", "version": None}, "carries version None"),
                             ("marketplace", {"name": "aiqt", "marketplace": None}, "names marketplace None")):
        r = _fx_tree(tmp / ("b14-null-" + label), tree_version=dev, deps=(dep,))
        rc, text = _run_mode(run_out, r, tmp / ("b14-null-" + label + "-out"))
        check("--out, a null dependency " + label, rc, text, 2, want)
        rc, text = _run_mode(run_check, r)
        check("--check on a development tree, a null dependency " + label, rc, text, 1, want)

    # changed: a lone UTF-16 surrogate passed --check on a development tree (exit 0) while --out
    # refused it.
    r = _fx_tree(tmp / "b14-surrogate", tree_version=dev)
    replace_in(r / ".claude-plugin/marketplace.json", '"description": "skill"', '"description": "\\ud800"')
    rc, text = _run_mode(run_check, r)
    check("--check on a development tree, a lone surrogate", rc, text, 2, "lone UTF-16 surrogate")

    # changed: an armed release recording another version's skill zip passed (exit 0).
    r = _released_tree(tmp / "b14-skill-key")
    if r is None:
        expect("B14", False, "the released fixture for the skill key row could not be built")
    else:
        (r / "VERSION").write_text(dev, encoding="utf-8")
        replace_in(r / "changelog.toml", "[release.artifacts]\n",
                   '[release.artifacts]\n"site/downloads/{}" = "nothex"\n'.format(skill_archive_name("1.0.9")))
        rc, text = _run_mode(run_check, r)
        check("--check on a development tree, another version's skill zip key", rc, text, 2,
              "the skill zip of release 1.0.9")

    # changed: a 301, or a deleted generated alias block, in site/_redirects passed --check on a
    # development tree (exit 0). coverage: the clean released tree on a development VERSION passes.
    for label, old, new in (("clean", None, None), ("a 301", " 302\n", " 301\n"),
                            ("a deleted block", "", "")):
        r = _released_tree(tmp / ("b14-redirects-" + label.replace(" ", "-")))
        if r is None:
            expect("B14", False, "the released fixture for _redirects {} could not be built".format(label))
            continue
        (r / "VERSION").write_text(dev, encoding="utf-8")
        if label == "a deleted block":
            text = (r / "site/_redirects").read_text(encoding="utf-8")
            (r / "site/_redirects").write_text(text[:text.index(REDIRECT_BEGIN)], encoding="utf-8")
        elif old:
            replace_in(r / "site/_redirects", old, new)
        rc, text = _run_mode(run_check, r)
        if old is None:
            check("--check on a clean released development tree", rc, text, 0, "PASS")
        else:
            check("--check on a development tree, site/_redirects with " + label, rc, text, 1,
                  "site/_redirects")

    # changed: an --out directory inside the repository made by another process after the existence
    # check was written into (exit 0). The race is simulated by a seam on load_repo_marketplace, which run_out calls
    # after that check.
    r = _fx_tree(tmp / "b14-race", tree_version=dev)
    real_load = globals()["load_repo_marketplace"]

    def racing_load(root):
        (r / "site" / "raced").mkdir()
        return real_load(root)

    globals()["load_repo_marketplace"] = racing_load
    try:
        rc, text = _run_mode(run_out, r, r / "site" / "raced")
    finally:
        globals()["load_repo_marketplace"] = real_load
    check("--out inside the repository, directory made after the check", rc, text, 2, "already exists")
    expect("B14", not (r / "site/raced/SHA256SUMS").exists(), "--out wrote into a directory made after its check")

    # coverage: when the build version cannot be told, a later plugin's missing plugin.json is still
    # named (dev_build_problems, the index > 0 branch).
    r = _fx_tree(tmp / "b14-later-missing", tree_version=dev)
    replace_in(r / "plugin/aiqt/.claude-plugin/plugin.json", '"version": "{}"'.format(v), '"version": "x"')
    os.unlink(r / "plugin/aiqt-hooks/.claude-plugin/plugin.json")
    rc, text = _run_mode(run_check, r)
    check("--check on a development tree, no build version and a later plugin.json missing", rc, text, 1,
          "T5 plugin aiqt-hooks: plugin/aiqt-hooks/.claude-plugin/plugin.json is missing")


def _self_test_b15(tmp, expect):
    """B15. Each row named "changed" failed at 7bc2c31: it passed (exit 0), or wrote a
    second alias block, or was judged a finding (exit 1) instead of refused. The rows named "coverage" held there."""
    v = _FX_V
    dev = "1.1.2-dev\n"

    def check(label, rc, text, want_rc, want):
        expect("B15", rc == want_rc and want in text, "{}: must be exit {} naming {!r} (exit {}: {!r})".format(
            label, want_rc, want, rc, text[-300:]))

    def replace_in(path, old, new):
        text = path.read_text(encoding="utf-8")
        expect("B15", old in text, "fixture text {!r} missing from {}".format(old, path))
        path.write_text(text.replace(old, new), encoding="utf-8")

    # changed: an explicit "dependencies": null in a plugin.json, or in a repository marketplace
    # entry, was read as an absent key and passed (exit 0).
    want = "dependencies is not an array"
    r = _fx_tree(tmp / "b15-deps-null", tree_version=dev, deps=None)
    replace_in(r / "plugin/aiqt-hooks/.claude-plugin/plugin.json", '"license": "Apache-2.0"',
               '"license": "Apache-2.0",\n  "dependencies": null')
    rc, text = _run_mode(run_out, r, tmp / "b15-deps-null-out")
    check("--out, a null dependencies value in a plugin.json", rc, text, 2, want)
    expect("B15", not (tmp / "b15-deps-null-out").exists(), "--out, a null dependencies value: nothing may be written")
    rc, text = _run_mode(run_check, r)
    check("--check on a development tree, a null dependencies value in a plugin.json", rc, text, 1, want)
    r = _fx_tree(tmp / "b15-entry-deps-null", tree_version=dev)
    replace_in(r / ".claude-plugin/marketplace.json", '"description": "hooks"',
               '"description": "hooks", "dependencies": null')
    rc, text = _run_mode(run_out, r, tmp / "b15-entry-deps-null-out")
    check("--out, a null dependencies value in a repository marketplace entry", rc, text, 2, want)

    # changed: a CRLF site/_redirects got a second generated block from the default run (exit 0),
    # and was a finding (exit 1) under --check on a development tree; a NUL byte passed --check (exit 0).
    r = _released_tree(tmp / "b15-crlf-write")
    if r is None:
        expect("B15", False, "the released fixture for the CRLF default-run row could not be built")
    else:
        crlf = (r / "site/_redirects").read_bytes().replace(b"\n", b"\r\n")
        (r / "site/_redirects").write_bytes(crlf)
        rc, text = _run_mode(run_write, r)
        check("default run, a CRLF site/_redirects", rc, text, 2, "holds the control character")
        expect("B15", (r / "site/_redirects").read_bytes() == crlf,
               "default run, a CRLF site/_redirects: the file must be left as it was")
    # changed: a missing site/_redirects was read as empty text by the default run of a released
    # tree, which wrote a new one holding only the generated block (exit 0), dropping every other rule.
    r = _released_tree(tmp / "b15-redirects-missing-write")
    if r is None:
        expect("B15", False, "the released fixture for the missing _redirects default-run row could not be built")
    else:
        os.unlink(r / "site/_redirects")
        rc, text = _run_mode(run_write, r)
        check("default run, a missing site/_redirects", rc, text, 2, "site/_redirects is missing")
        expect("B15", not os.path.lexists(r / "site/_redirects"),
               "default run, a missing site/_redirects: no new file may be written")
    for label, old, new, want_rc, want in (
            ("a CRLF", b"\n", b"\r\n", 2, "holds the control character '\\r'"),
            ("a NUL byte", b"#rule1 301\n", b"#rule1 301\x00\n", 2, "holds the control character '\\x00'"),
            ("a tab (coverage)", b"/rule1 /rules/#rule1", b"/rule1\t/rules/#rule1", 0, "PASS")):
        r = _released_tree(tmp / ("b15-redirects-" + label.split()[1]))
        if r is None:
            expect("B15", False, "the released fixture for _redirects with {} could not be built".format(label))
            continue
        (r / "VERSION").write_text(dev, encoding="utf-8")
        raw = (r / "site/_redirects").read_bytes()
        expect("B15", old in raw, "fixture bytes {!r} missing from site/_redirects".format(old))
        (r / "site/_redirects").write_bytes(raw.replace(old, new))
        rc, text = _run_mode(run_check, r)
        check("--check on a development tree, site/_redirects with " + label, rc, text, want_rc, want)

    # changed: a second [[release]] of one version silently replaced the first one's recorded
    # digests (exit 0).
    r = _released_tree(tmp / "b15-twice")
    if r is None:
        expect("B15", False, "the released fixture for the release-recorded-twice row could not be built")
    else:
        names = [archive_name("aiqt", v), archive_name("aiqt-hooks", v)]
        digests = {n: sha256_hex((r / "site/downloads" / n).read_bytes()) for n in names}
        (r / "VERSION").write_text(dev, encoding="utf-8")
        (r / "changelog.toml").write_text(_fx_changelog([("1.0.5", None), (v, {n: "0" * 64 for n in names}),
                                                         (v, digests)]), encoding="utf-8")
        rc, text = _run_mode(run_check, r)
        check("--check on a development tree, a release recorded twice", rc, text, 2,
              "records release {} more than once".format(v))


def _self_test_b16(tmp, expect):
    """B16. Each row named "changed" failed at 5d3eb7f: it passed (exit 0). The rows named
    "coverage" held there."""
    v = _FX_V
    dev = "1.1.2-dev\n"
    sums = "/".join(SUMS_PARTS)

    def check(label, rc, text, want_rc, want):
        expect("B16", rc == want_rc and want in text, "{}: must be exit {} naming {!r} (exit {}: {!r})".format(
            label, want_rc, want, rc, text[-300:]))

    def to_freeze(r):
        """The step 1 freeze of 1.1.2 over a released 1.1.1 tree: its archives written, no record for it yet."""
        (r / "VERSION").write_text("1.1.2\n", encoding="utf-8")
        (r / ".claude-plugin/marketplace.json").write_text(_fx_marketplace("1.1.2"), encoding="utf-8")
        (r / "plugin/aiqt/.claude-plugin/plugin.json").write_text(_fx_manifest("aiqt", "1.1.2"), encoding="utf-8")
        (r / "plugin/aiqt-hooks/.claude-plugin/plugin.json").write_text(
            _fx_manifest("aiqt-hooks", "1.1.2", ["aiqt"]), encoding="utf-8")
        own, allow = _fx_lists([archive_name(p, ver) for ver in (v, "1.1.2") for p in ("aiqt", "aiqt-hooks")])
        (r / ".aiqt/core/ownership.toml").write_text(own, encoding="utf-8")
        (r / "tools/check_portability.py").write_text(allow, encoding="utf-8")
        return _quiet(run_write, r) == 0

    def wrong_digest(path):
        raw = path.read_bytes()
        path.write_bytes(("0" if raw[:1] != b"0" else "1").encode("ascii") * 64 + raw[64:])

    # changed: a deleted site/downloads/SHA256SUMS, or one holding NUL bytes, non-UTF-8 bytes or a
    # wrong digest, passed --check on a development tree and in the step 1 freeze (exit 0): its bytes were read but
    # compared only once VERSION's own record carried its plugin archives. coverage: the intact file passes.
    for state in ("development", "freeze"):
        for i, (label, mutate, want_rc, want) in enumerate((
                ("intact (coverage)", None, 0, "PASS"),
                ("deleted", lambda p: os.unlink(p), 1, sums + " is missing from"),
                ("NUL bytes", lambda p: p.write_bytes(b"\x00" * 80), 1, sums + " is out of date with"),
                ("non-UTF-8 bytes", lambda p: p.write_bytes(b"\xff\xfe\x80\n"), 1, sums + " is out of date with"),
                ("a wrong digest", wrong_digest, 1, sums + " is out of date with"))):
            r = _released_tree(tmp / "b16-sums-{}-{}".format(state, i))
            if r is None:
                expect("B16", False, "the released fixture for SHA256SUMS {} could not be built".format(label))
                continue
            if state == "development":
                (r / "VERSION").write_text(dev, encoding="utf-8")
            elif not to_freeze(r):
                expect("B16", False, "the freeze fixture for SHA256SUMS {} could not be built".format(label))
                continue
            if mutate is not None:
                mutate(r / sums)
            rc, text = _run_mode(run_check, r)
            check("--check in the {} state, SHA256SUMS {}".format(state, label), rc, text, want_rc, want)

    # changed: a plugin.json listing one plugin twice as a dependency passed every mode (exit 0):
    # the default run and --out wrote it into the archives, and --check on a development tree accepted it.
    want = "more than once"
    for i, deps in enumerate((["aiqt", "aiqt"], ["aiqt", {"name": "aiqt", "version": v}], ["aiqt@mk", "aiqt"])):
        r = _fx_tree(tmp / "b16-dup-write-{}".format(i), deps=deps)
        rc, text = _run_mode(run_write, r)
        check("default run, dependencies {!r}".format(deps), rc, text, 2, want)
        expect("B16", not (r / "site/downloads").exists(),
               "default run, dependencies {!r}: nothing may be written".format(deps))
        r = _fx_tree(tmp / "b16-dup-dev-{}".format(i), tree_version=dev, deps=deps)
        rc, text = _run_mode(run_out, r, tmp / "b16-dup-out-{}".format(i))
        check("--out, dependencies {!r}".format(deps), rc, text, 2, want)
        expect("B16", not (tmp / "b16-dup-out-{}".format(i)).exists(),
               "--out, dependencies {!r}: nothing may be written".format(deps))
        rc, text = _run_mode(run_check, r)
        check("--check on a development tree, dependencies {!r}".format(deps), rc, text, 1, want)
    # coverage: one dependency on each of two other plugins is no repeat.
    expect("B16", dependency_problems({"dependencies": ["aiqt-enforcement", "aiqt"]}, "aiqt-hooks", "mk",
                                      list(_FX_BRIDGE_PLUGINS), v) == [],
           "a dependency on each of two other plugins must pass")

    # changed: with the hooks manifest's [plugin] name the skill plugin aiqt, a bridge plugin
    # depending on aiqt twice met preflight leg (c) (exactly the enforcement plugin and the skill plugin), so the
    # bridge passed --check with no separate enforcement plugin (exit 0), and the default run wrote it.
    for state, tree_version, fn, want_rc in (("development", dev, run_check, 1), ("release", "1.1.1\n", run_write, 2)):
        r = _fx_bridge_tree(tmp / "b16-bridge-aiqt-{}".format(state), tree_version=tree_version,
                            plugin_table='\n[plugin]\nname = "aiqt"\n')
        (r / "plugin/aiqt-hooks/.claude-plugin/plugin.json").write_text(
            _fx_manifest("aiqt-hooks", v, ["aiqt", "aiqt"]), encoding="utf-8")
        rc, text = _run_mode(fn, r)
        check("{}, a bridge plugin depending on aiqt twice under [plugin] name aiqt".format(
            "--check on a development tree" if fn is run_check else "default run"), rc, text, want_rc, want)
    _self_test_d(tmp, expect)
    _self_test_fp(tmp, expect)


# A fixed identity and date for the FP fixture commits, passed only to the fixture's own git calls.
_FP_FX_ENV = {"GIT_AUTHOR_NAME": "aiqt self-test", "GIT_AUTHOR_EMAIL": "aiqt-self-test",
              "GIT_COMMITTER_NAME": "aiqt self-test", "GIT_COMMITTER_EMAIL": "aiqt-self-test",
              "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}


def _fp_fx_git(base, *args, stdin=b""):
    """A fixture git call under the scrubbed environment (_fp_git_env) plus the fixed identity; base only."""
    env = _fp_git_env()
    env.update(_FP_FX_ENV)
    return _fp_git(base, list(args), stdin=stdin, env=env)


def _fp_fx_commit(base):
    _fp_fx_git(base, "add", "-A")
    _fp_fx_git(base, "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "-m", "fixture")


def _fp_fx_archives(base, version=_FX_V):
    """Write each plugin's archive of the working tree (deterministic_zip) under site/downloads."""
    coverage = gensrc_coverage(base)
    (base / "site/downloads").mkdir(parents=True, exist_ok=True)
    for name in ("aiqt", "aiqt-hooks"):
        (base / archive_rel(name, version)).write_bytes(
            deterministic_zip(collect_members(base, "plugin/" + name, coverage)))


def _fp_fx(base, tree_version="1.1.1\n", attributes="* text eol=lf\n", archives=True, extra=None):
    """A real git repository: the self-test tree (_fx_tree), a .gitattributes, any extra {path: text}, one commit
    under the fixed identity, then (archives) each plugin archive built from it, committed in a second commit, so
    the index holds them as a release commit does and equals HEAD."""
    _fx_tree(base, tree_version=tree_version)
    (base / ".gitattributes").write_text(attributes, encoding="utf-8")
    for rel, text in (extra or {}).items():
        (base / rel).parent.mkdir(parents=True, exist_ok=True)
        (base / rel).write_text(text, encoding="utf-8")
    _fp_fx_git(base, "init", "-q", "--template=", "-b", "main")
    _fp_fx_commit(base)
    if archives:
        _fp_fx_archives(base)
        _fp_fx_commit(base)
    return base


def _fp_fx_stage(base, rel):
    """Stage the one fixture path rel (git add)."""
    _fp_fx_git(base, "add", "--", rel)


def _fp_rezip(path, edit, stage=True):
    """Rewrite the archive at path with edit(name, info, data) -> (info, data) or None (drop); extra members come from
    edit(None, None, None) as [(name, data)]. With stage the rewritten archive is staged (FP reads the archive from
    the git index); path is <fixture>/site/downloads/<archive>."""
    with zipfile.ZipFile(io.BytesIO(path.read_bytes())) as zf:
        items = [(i, zf.read(i)) for i in zf.infolist()]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for info, data in items:
            got = edit(info.filename, info, data)
            if got is not None:
                zf.writestr(got[0], got[1])
        for name, data in edit(None, None, None) or ():
            info = zipfile.ZipInfo(name, date_time=ZIP_EPOCH)
            info.create_system = 3
            info.external_attr = 0o644 << 16
            zf.writestr(info, data)
    path.write_bytes(buf.getvalue())
    if stage:
        _fp_fx_stage(path.parents[2], "site/downloads/" + path.name)


def _self_test_fp(tmp, expect):
    """FP-1 to FP-134 (folder parity and --catalogue; no row is FP-57), FPA (a tracked file no registry target covers),
    FPB (the git states), FPC (--catalogue), FPG and FPV (git output through the FP_GIT seam), FPR (the git calls made)
    and FPW (the working copies changing nothing): each row() call asserts an exit and a text of the output; for a
    finding, a note or an error that text is its own check's, except where a comment says so. FP-114, FP-115 and FPR
    judge the arguments of git calls and no output, and FP-116 to FP-120 run main."""
    a_arc = archive_rel("aiqt", _FX_V)

    def row(tag, fn, args, want_rc, want_text):
        rc, text = _run_mode(fn, *args)
        wants = want_text if isinstance(want_text, tuple) else (want_text,)
        expect(tag, rc == want_rc and any(w in text for w in wants),
               "must be exit {} naming {!r} (exit {}: {!r})".format(want_rc, want_text, rc, text[-400:]))

    def fx(label, **kw):
        return _fp_fx(tmp / ("fp-" + label), **kw)

    def attributes_after(label, text):
        """A committed fixture whose .gitattributes is then changed and committed alone, so no file is re-read
        through the new attribute."""
        base = fx(label)
        (base / ".gitattributes").write_text(text, encoding="utf-8")
        _fp_fx_git(base, "add", "--", ".gitattributes")
        _fp_fx_git(base, "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "-m", "attributes")
        return base

    def staged_attributes(label, rel, text, stage=True, **kw):
        """A committed fixture whose attributes file rel is then written and (stage) staged, never committed."""
        base = fx(label, **kw)
        (base / rel).write_text(text, encoding="utf-8")
        if stage:
            _fp_fx_git(base, "add", "--", rel)
        return base

    def tag(base):
        _fp_fx_git(base, "-c", "tag.gpgsign=false", "tag", "-a", "-m", "release", "v" + _FX_V)

    try:
        _fp_fx_git(tmp, "--version")
    except BuildError as exc:
        expect("FP", False, "NOT RUN: no git for the folder parity fixtures ({}); coverage that did not run FAILS "
               "the self-test".format(exc))
        return

    r = fx("1")
    row("FP-1", folder_parity_check, (r,), 0, "each archive equals its folder in the index")
    r = fx("1-dev", tree_version="1.1.1-dev\n", archives=False)
    row("FP-1", folder_parity_check, (r,), 0, "development state: folders in the index only")

    r = fx("2")
    _fp_fx_git(r, "update-index", "--chmod=+x", "plugin/aiqt/LICENSE")
    _fp_fx_git(r, "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "-m", "x")
    row("FP-2", folder_parity_check, (r,), 1, "plugin/aiqt/LICENSE is tracked at mode 100755, not 100644")

    r = fx("3")
    _fp_rezip(r / a_arc, lambda n, i, d: (i, d) if n is not None else [("skills/aiqt/extra.md", b"x\n")])
    row("FP-3", folder_parity_check, (r,), 1, "member skills/aiqt/extra.md is not in the plugin folder in the git index")

    r = fx("3-tree")
    _fp_rezip(r / a_arc, lambda n, i, d: (None if n == "LICENSE" else (i, d)) if n is not None else [])
    row("FP-3", folder_parity_check, (r,), 1, "has no member LICENSE that the plugin folder in the git index holds")

    def member_mode(mode):
        def edit(n, i, d):
            if n is None:
                return []
            if n == "LICENSE":
                i.external_attr = mode << 16
            return i, d
        return edit
    # FP-2 (archive) and FP-30: a member at 0755 and one at 0444 each fail the exact mode check (the only branch
    # that names "the mode the builder writes"); FP-1 is the builder's own archive passing it.
    r = fx("2-archive")
    _fp_rezip(r / a_arc, member_mode(0o755))
    row("FP-2", folder_parity_check, (r,), 1, "member LICENSE has mode 755, not 644 (the mode the builder writes)")
    r = fx("30")
    _fp_rezip(r / a_arc, member_mode(0o444))
    row("FP-30", folder_parity_check, (r,), 1, "member LICENSE has mode 444, not 644 (the mode the builder writes)")

    r = fx("a-uncovered", tree_version="1.1.1-dev\n", archives=False, extra={"plugin/aiqt/stray.txt": "x\n"})
    row("FPA", folder_parity_check, (r,), 1, "plugin/aiqt/stray.txt is covered by no .aiqt/gensrc.json target")

    r = fx("4")
    _fp_rezip(r / a_arc, lambda n, i, d: ((i, d + b"x") if n == "LICENSE" else (i, d)) if n is not None else [])
    row("FP-4", folder_parity_check, (r,), 1, "member LICENSE bytes differ from its file in the git index")

    r = attributes_after("5", "* text eol=lf\nplugin/aiqt/LICENSE filter=lfs\n")
    row("FP-5", folder_parity_check, (r,), 1, "plugin/aiqt/LICENSE has the filter attribute (lfs)")

    r = attributes_after("6", "* text eol=lf\nplugin/aiqt/LICENSE working-tree-encoding=UTF-16\n")
    row("FP-6", folder_parity_check, (r,), 1, "plugin/aiqt/LICENSE has the working-tree-encoding attribute (UTF-16)")

    r = fx("7", extra={"plugin/aiqt/skills/aiqt/CON.md": "x\n"})
    row("FP-7", folder_parity_check, (r,), 1, "part 'CON.md' is a reserved device name")

    r = fx("8", extra={"plugin/aiqt/skills/aiqt/skill.md": "x\n"})
    row("FP-8", folder_parity_check, (r,), 1, "names collide after case folding: plugin/aiqt/skills/aiqt/SKILL.md, "
        "plugin/aiqt/skills/aiqt/skill.md")

    r = attributes_after("9", "* text eol=lf\nplugin/aiqt/LICENSE !eol\n")
    row("FP-9", folder_parity_check, (r,), 1, "plugin/aiqt/LICENSE has eol unspecified, not lf")
    r = attributes_after("9-unset", "* text eol=lf\nplugin/aiqt/LICENSE -eol\n")
    row("FP-9", folder_parity_check, (r,), 1, "plugin/aiqt/LICENSE has eol unset, not lf")

    def needed(version):
        def edit(n, i, d):
            if n is None:
                return []
            if n == "LICENSE":
                i.extract_version = version
            return i, d
        return edit
    r = fx("10")
    _fp_rezip(r / a_arc, needed(45))
    row("FP-10", folder_parity_check, (r,), 1, "member LICENSE has version needed to extract 45, not 10 or 20")
    # Version needed 10 is no finding of its own: the one finding is of the whole bytes, since the builder writes 20.
    r = fx("10-ten")
    _fp_rezip(r / a_arc, needed(10))
    row("FP-10", folder_parity_check, (r,), 1, "FAIL: 1 folder parity finding(s)\n  FP {} is not, byte for byte, the "
        "archive the builder makes".format(a_arc))

    # FP-11: an archive the git index does not hold is exit 2 (a working copy beside it does not count).
    r = fx("11")
    _fp_fx_git(r, "rm", "-q", "--cached", "--", a_arc)
    # This row proves the not-staged branch by its text and not by its exit: without it the lookup raises KeyError.
    row("FP-11", folder_parity_check, (r,), 2, "{} is not staged in the git index; at release".format(a_arc))

    r = fx("12")
    (r / a_arc).write_bytes(b"not a zip\n")
    _fp_fx_stage(r, a_arc)
    row("FP-12", folder_parity_check, (r,), 2, "{} is not a readable zip".format(a_arc))

    r = fx("13")
    (r / ".git/index").write_bytes(b"DIRC corrupt")
    row("FP-13", folder_parity_check, (r,), 2, "FP git ls-files failed")

    # FP-14: the inputs come from the git index (_fp_index_files): one it does not hold, or holds unparseable, is
    # exit 2; a working copy alone is never read for the verdict. The absent row proves the not-staged branch by its
    # text and not by its exit: without it the lookup raises KeyError.
    r = fx("14-absent")
    _fp_fx_git(r, "update-index", "--force-remove", "--", ".aiqt/gensrc.json")
    row("FP-14", folder_parity_check, (r,), 2, "FP .aiqt/gensrc.json is not staged in the git index; FP and "
        "--catalogue read it from the git index only")
    r = fx("14-unparseable")
    (r / ".aiqt/gensrc.json").write_text("{", encoding="utf-8")
    _fp_fx_stage(r, ".aiqt/gensrc.json")
    row("FP-14", folder_parity_check, (r,), 2, "the gensrc registry is malformed")

    r = fx("15")
    tag(r)
    row("FP-15", catalogue_check, (r, str(tmp / "fp-15-absent.json")), 2, "fp-15-absent.json cannot be read")
    bad = tmp / "fp-15-bad.json"
    bad.write_text("{not json", encoding="utf-8")
    row("FP-15", catalogue_check, (r, str(bad)), 2, "fp-15-bad.json is not JSON")
    unreadable = tmp / "fp-15-unreadable.json"
    unreadable.write_text("{}", encoding="utf-8")
    os.chmod(unreadable, 0)
    try:
        if _fx_unreadable(unreadable, "fp-15-catalogue-unreadable"):
            row("FP-15", catalogue_check, (r, str(unreadable)), 2, "fp-15-unreadable.json cannot be read")
    finally:
        os.chmod(unreadable, 0o600)

    # FPC: the catalogue entry judged against C, the commit the annotated tag v1.1.1 names at HEAD; a matching one
    # passes, a wrong sha, path or url is exit 1.
    commit = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()

    def catalogue(label, sha, path="plugin/aiqt", url=CATALOGUE_REPO_URL, extra=()):
        p = tmp / "fp-c-{}.json".format(label)
        p.write_text(json.dumps({"name": "plugins", "plugins": [{"name": "aiqt", "source": {
            "source": "git-subdir", "url": url, "path": path, "sha": sha}}] + list(extra)}), encoding="utf-8")
        return str(p)
    row("FPC", catalogue_check, (r, catalogue("ok", commit)), 0,
        "PASS: the catalogue pins aiqt of release 1.1.1 at {}; no other entry is judged".format(commit))
    row("FPC", catalogue_check, (r, catalogue("sha", "0" * 40)), 1, "FPC entry aiqt source is")
    row("FPC", catalogue_check, (r, catalogue("path", commit, "plugin/other")), 1, "FPC entry aiqt source is")
    row("FP-31", catalogue_check, (r, catalogue("url", commit, url="https://example.invalid/x.git")), 1,
        "FPC entry aiqt source is {'source': 'git-subdir', 'url': 'https://example.invalid/x.git'")
    d = fx("c-dev", tree_version="1.1.1-dev\n", archives=False)
    # This row proves the development VERSION guard by its text and exit only. Without the guard no other branch
    # refuses this input: the version None would reach _fp_tag_commit and end in an uncaught TypeError, so the
    # guard is the line that keeps every input from ending that way.
    row("FPC", catalogue_check, (d, catalogue("dev", commit)), 2, "runs at a bare X.Y.Z VERSION at or above 1.1.1 only")
    # FP-32 to FP-35: C is the tag's commit; no tag, a tag at an earlier commit and a staged change are each
    # refused (exit 2) with their own text, and a lightweight tag that names a tree does not resolve to a commit.
    r = fx("32")
    row("FP-32", catalogue_check, (r, catalogue("ok", commit)), 2, "the release tag refs/tags/v1.1.1 does not exist")
    r = fx("33")
    tag(r)
    tagged = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
    (r / "README.md").write_text("later\n", encoding="utf-8")
    _fp_fx_commit(r)
    row("FP-33", catalogue_check, (r, catalogue("ok", tagged)), 2, "the release tag refs/tags/v1.1.1 names commit "
        "{}, not HEAD".format(tagged))
    r = fx("34")
    tag(r)
    (r / "plugin/aiqt/LICENSE").write_text("staged\n", encoding="utf-8")
    _fp_fx_git(r, "add", "plugin/aiqt/LICENSE")
    row("FP-34", catalogue_check, (r, catalogue("ok", commit)), 2, "the git index differs from HEAD at 1 path(s)")
    r = fx("35")
    tree_oid = _fp_fx_git(r, "rev-parse", "HEAD^{tree}").decode("ascii").strip()
    _fp_fx_git(r, "update-ref", "refs/tags/v" + _FX_V, tree_oid)
    # This row proves its branch by its text and not by its exit: without it the run ends in a TypeError.
    row("FP-35", catalogue_check, (r, catalogue("ok", commit)), 2, "does not resolve to a commit")

    # FP-36 to FP-40: entries the catalogue run does not judge, and entries it refuses.
    r = fx("36")
    tag(r)
    commit = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
    row("FP-36", catalogue_check, (r, catalogue("other", commit, extra=[{"name": "other\nx", "source": {}}])), 0,
        "(note) catalogue entry 'other\\nx' is not a plugin of this repository; not judged")
    row("FP-37", catalogue_check, (r, catalogue("hooks-absent", commit)), 0,
        "(note) plugin aiqt-hooks of this repository has no catalogue entry; not judged")
    row("FP-38", catalogue_check, (r, catalogue("notobj", commit, extra=["aiqt"])), 1,
        "FPC catalogue entry 1 is not an object")
    row("FP-39", catalogue_check, (r, catalogue("noname", commit, extra=[{"source": {}}])), 1,
        "FPC catalogue entry 1 has no string name")
    row("FP-40", catalogue_check, (r, catalogue("intname", commit, extra=[{"name": 7}])), 1,
        "FPC catalogue entry 1 has no string name")
    # FP-89: an entry of another name with our url or the path of a plugin root is a finding, whatever its sha;
    # an entry of another project at another path passes, not judged.
    for label, url, path, sha, rc, want in (
            ("legacy-wrong", CATALOGUE_REPO_URL, "plugin/aiqt", "0" * 40, 1, "FPC entry aiqt-legacy is not a plugin "
             "name of this repository, but its source url https://github.com/jposluns/guardrails.git is this"),
            ("legacy-right", CATALOGUE_REPO_URL.upper()[:-4] + "/", "plugin/aiqt", commit, 1, "FPC entry aiqt-legacy "
             "is not a plugin name of this repository, but its source url HTTPS://GITHUB.COM/JPOSLUNS/GUARDRAILS/"),
            ("legacy-path", "https://example.invalid/x.git", "./plugin/aiqt-hooks/", commit, 1, "but its source path "
             "./plugin/aiqt-hooks/ is the path of a plugin root of this repository"),
            ("legacy-other", "https://example.invalid/x.git", "plugins/x", "1" * 40, 0, "(note) catalogue entry "
             "'aiqt-legacy' is not a plugin of this repository; not judged")):
        row("FP-89", catalogue_check, (r, catalogue(label, commit, extra=[{"name": "aiqt-legacy", "source": {
            "source": "git-subdir", "url": url, "path": path, "sha": sha}}])), rc, want)
    # FP-90: an entry added with intent only outside the plugin folders, at an empty file HEAD holds (taken out of the
    # index and added again) and at a path HEAD lacks, is a whole index that differs from HEAD, exit 2.
    for label, rel in (("90-empty", "empty.txt"), ("90-new", "new.txt")):
        r = fx(label, extra={"empty.txt": ""})
        tag(r)
        at_head = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
        if rel == "empty.txt":
            _fp_fx_git(r, "update-index", "--force-remove", "--", rel)
        else:
            (r / rel).write_text("new\n", encoding="utf-8")
        _fp_fx_git(r, "add", "-N", "--", rel)
        row("FP-90", catalogue_check, (r, catalogue(label, at_head)), 2,
            "the git index differs from HEAD at 1 path(s) ({})".format(ascii(rel)))
    # FP-91: a gitlink taken out of the index only, under a submodule's ignore = all in the committed .gitmodules or in
    # the repository config: before the tag a path FP names as different from HEAD, at the tag exit 2 in both modes.
    modules = '[submodule "s"]\n\tpath = plugin/aiqt/sub\n\turl = ./s\n'
    for label, text in (("91-modules", modules + "\tignore = all\n"), ("91-config", modules)):
        r = fx(label, extra={".gitmodules": text})
        _fp_fx_git(r, "update-index", "--add", "--cacheinfo", "160000,{},plugin/aiqt/sub".format("1" * 40))
        _fp_fx_git(r, "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "-m", "gitlink")
        if label == "91-config":
            _fp_fx_git(r, "config", "submodule.s.ignore", "all")
        _fp_fx_git(r, "update-index", "--force-remove", "--", "plugin/aiqt/sub")
        row("FP-91", folder_parity_check, (r,), 0, "): 'plugin/aiqt/sub'\n")
        tag(r)
        at_head = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
        for fn, args in ((folder_parity_check, (r,)), (catalogue_check, (r, catalogue(label, at_head)))):
            row("FP-91", fn, args, 2, "the git index differs from HEAD at 1 path(s) ('plugin/aiqt/sub')")
    # FP-92: an attribute line in another case does not unset an attribute where the repository config has
    # core.ignoreCase true: the call with the pin false still sees the filter.
    r = fx("92", attributes="* text eol=lf\nplugin/aiqt/LICENSE filter=x\nPLUGIN/AIQT/LICENSE -filter\n")
    _fp_fx_git(r, "config", "core.ignoreCase", "true")
    row("FP-92", folder_parity_check, (r,), 1, "FP plugin/aiqt/LICENSE has the filter attribute (x); its checked-out "
        "bytes would depend on the client, where core.ignoreCase is false")
    # FP-93 and FP-94: an attribute line in another case that asks eol=crlf is a finding where core.ignoreCase is
    # true; one that asks eol=lf changes nothing and passes.
    r = attributes_after("93", "* text eol=lf\nPLUGIN/AIQT/LICENSE eol=crlf\n")
    row("FP-93", folder_parity_check, (r,), 1, "FP plugin/aiqt/LICENSE has eol crlf, not lf, where core.ignoreCase "
        "is true")
    r = attributes_after("94", "* text eol=lf\nPLUGIN/AIQT/LICENSE eol=lf\n")
    row("FP-94", folder_parity_check, (r,), 0, "each archive equals its folder in the index")
    # FP-95: a .gitattributes in other letters where git reads one for a plugin file is a finding; one in another
    # folder is not. The one inside a plugin folder collides with no other name and is covered by the registry, so this
    # rule alone finds it.
    for label, rel, rc, want in (
            ("95-inside", "plugin/aiqt/skills/aiqt/.GitAttributes", 1, "FAIL: 1 folder parity finding(s)\n  FP "
             "plugin/aiqt/skills/aiqt/.GitAttributes is a .gitattributes in other letters where git reads one for a "
             "plugin file"),
            ("95-root", ".GitAttributes", 1, "FP .GitAttributes is a .gitattributes in other letters where git "
             "reads one for a plugin file"),
            ("95-folder", "PLUGIN/.gitattributes", 1, "FP PLUGIN/.gitattributes is a .gitattributes in other "
             "letters where git reads one for a plugin file"),
            ("95-docs", "docs/.GitAttributes", 0, "each archive equals its folder in the index")):
        row("FP-95", folder_parity_check, (fx(label, extra={rel: "plugin/aiqt/LICENSE filter=x\n"}),), rc, want)
    # FP-96: a member named LICENSE, a NUL and Q (zipfile cuts filename at the NUL) is judged by its whole name.
    r = fx("96")

    def nul_name(n, i, d):
        if n == "LICENSE":
            i.filename = "LICENSE\0Q"
        return (i, d) if n is not None else []
    _fp_rezip(r / a_arc, nul_name)
    row("FP-96", folder_parity_check, (r,), 1, "member LICENSE\\x00Q is not in the plugin folder in the git index")
    row("FP-96", folder_parity_check, (r,), 1, "has no member LICENSE that the plugin folder in the git index holds")
    # FP-97: an attributes file named by the repository config's core.attributesFile is not read.
    r = fx("97")
    (tmp / "fp-97.attributes").write_text("plugin/aiqt/LICENSE filter=x\n", encoding="utf-8")
    _fp_fx_git(r, "config", "core.attributesFile", str(tmp / "fp-97.attributes"))
    row("FP-97", folder_parity_check, (r,), 0, "each archive equals its folder in the index")
    # FP-98: under a plugin root p*/aiqt, FP compares p*/.gitattributes as a literal pathspec, so a staged change of
    # pz/.gitattributes, which the pattern p* would match, is not among the paths FP compares.
    r = fx("98", tree_version="1.1.1-dev\n", archives=False, extra={"p*/aiqt/LICENSE": "x\n", "pz/.gitattributes": ""})
    mp_path = r / ".claude-plugin/marketplace.json"
    mp = json.loads(mp_path.read_text(encoding="utf-8"))
    mp["plugins"][0]["source"] = "./p*/aiqt"
    mp_path.write_text(json.dumps(mp), encoding="utf-8")
    _fp_fx_commit(r)
    (r / "pz/.gitattributes").write_text("* -text\n", encoding="utf-8")
    _fp_fx_stage(r, "pz/.gitattributes")
    row("FP-98", folder_parity_check, (r,), 1, "(note) FP judged the git index, which equals HEAD")
    # FP-99: every path of the index, plugin folder or not, passes portable_name_problems in FP and, for the first
    # three and the console names, in --catalogue; names that look alike and do not collide pass, and so do COM0 and
    # LPT0, which the rule does not refuse (a stated limit).
    for label, rel, want in (
            ("99-conin", "CONIN$", "FP CONIN$ is not a portable name: part 'CONIN$' is a reserved device name"),
            ("99-conout", "docs/conout$.txt", "FP docs/conout$.txt is not a portable name: part 'conout$.txt' is a "
             "reserved device name"),
            ("99-conin-dir", "docs/Conin$/x.md", "FP docs/Conin$/x.md is not a portable name: part 'Conin$' is a "
             "reserved device name"),
            ("99-dir", "plugin/AIQT/extra.md", "FP names collide after case folding: plugin/AIQT, plugin/aiqt\n"),
            ("99-top", "Plugin/aiqt/hooks.json", "FP names collide after case folding: Plugin, plugin\n"),
            ("99-lic", "plugin/AIQT/LICENSE", "FP names collide after case folding: plugin/AIQT/LICENSE, "
             "plugin/aiqt/LICENSE\n"),
            ("99-dotless", "plug\u0131n/x.md", "FP plug\\u0131n/x.md is not a portable name: it holds a character "
             "that is not ASCII"),
            ("99-docs", "docs/Read.md", "FP names collide after case folding: docs/Read.md, docs/read.md"),
            ("99-nul", "nul.md", "FP nul.md is not a portable name: part 'nul.md' is a reserved device name"),
            ("99-dot", "docs./x.md", "FP docs./x.md is not a portable name: part 'docs.' ends in a dot or a space")):
        r = fx(label, extra={rel: "other\n", "docs/read.md": "x\n"})
        row("FP-99", folder_parity_check, (r,), 1, "\n  " + want)
        if label in ("99-dir", "99-top", "99-lic", "99-conin", "99-conout", "99-conin-dir"):
            tag(r)
            at_head = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
            row("FP-99", catalogue_check, (r, catalogue(label, at_head)), 1,
                "\n  FPC at the release commit: " + want)
    r = fx("99-clean", extra={"docs/read.md": "x\n", "docs/read-me.md": "x\n", "docs/readme.md": "x\n",
                              "docs/read.md.txt": "x\n", "plugins/aiqt/x.md": "x\n", "plugin-aiqt/x.md": "x\n",
                              "COM0": "x\n", "docs/lpt0.txt": "x\n"})
    row("FP-99", folder_parity_check, (r,), 0, "each archive equals its folder in the index")
    # FP-100: replace objects are off, so a refs/replace ref naming another blob for plugin/aiqt/LICENSE changes no
    # byte FP reads. They are off twice, by --no-replace-objects and by GIT_NO_REPLACE_OBJECTS in the environment, so
    # this row fails only when both are taken out.
    r = fx("100")
    other = _fp_fx_git(r, "hash-object", "-w", "--stdin", stdin=b"other\n").decode("ascii").strip()
    lic = _fp_fx_git(r, "rev-parse", ":plugin/aiqt/LICENSE").decode("ascii").strip()
    _fp_fx_git(r, "update-ref", "refs/replace/" + lic, other)
    row("FP-100", folder_parity_check, (r,), 0, "each archive equals its folder in the index")

    # FP-16 to FP-19 and FP-78: the inputs are read from the git index, so the plan's unreadable and absent inputs
    # are inputs the index holds unmerged, holds at another mode or does not hold, each exit 2 by its own text.
    def unmerge(base, rel):
        oid = _fp_fx_git(base, "rev-parse", "HEAD:" + rel).decode("ascii").strip()
        _fp_fx_git(base, "update-index", "--index-info", stdin=("0 {}\t{}\n".format("0" * 40, rel) + "".join(
            "100644 {} {}\t{}\n".format(oid, s, rel) for s in (1, 2, 3))).encode("utf-8"))
    r = fx("16")
    unmerge(r, ".gitattributes")
    row("FP-16", folder_parity_check, (r,), 2, "FP .gitattributes is unmerged in the git index (stage 1)")
    r = fx("17")
    unmerge(r, a_arc)
    row("FP-17", folder_parity_check, (r,), 2, "FP {} is unmerged in the git index (stage 1)".format(a_arc))
    r = fx("18")
    gensrc_oid = _fp_fx_git(r, "rev-parse", "HEAD:.aiqt/gensrc.json").decode("ascii").strip()
    _fp_fx_git(r, "update-index", "--cacheinfo", "120000,{},.aiqt/gensrc.json".format(gensrc_oid))
    row("FP-18", folder_parity_check, (r,), 2, "FP .aiqt/gensrc.json is in the git index at mode 120000, not 100644 "
        "(a symbolic link)")
    r = fx("19")
    _fp_fx_git(r, "update-index", "--force-remove", "--", ".gitattributes")
    row("FP-19", folder_parity_check, (r,), 2, "FP .gitattributes is not staged in the git index; FP and "
        "--catalogue read it from the git index only")
    r = fx("78")
    _fp_fx_git(r, "update-index", "--chmod=+x", "--", "VERSION")
    row("FP-78", folder_parity_check, (r,), 2, "FP VERSION is in the git index at mode 100755, not 100644 (an "
        "executable file)")

    # FPW: FP and --catalogue judge the git index and HEAD and nothing else. With a right index, at a development
    # VERSION and at a bare one (the tag at HEAD), each working copy below missing, changed, unreadable, a FIFO or a
    # link, and a required clean filter that fails set in the working .gitattributes, gives the exit and the output
    # of the clean working tree, one fixture per VERSION and each state put back after its run. Each run has a bound
    # of its own (a read of a working FIFO would block), its SIGALRM handler put back after it. Where the caller has
    # a real-time timer armed already, the rows run without that bound: to borrow the timer would mean to put it back
    # with the time of the run taken off, and these rows do not need that.
    def fpw_bounded(fn, *args, bound=20):
        import signal  # noqa: PLC0415  only this row sets an alarm
        if signal.getitimer(signal.ITIMER_REAL)[0]:
            return _run_mode(fn, *args)

        def stop(_sig, _frame):
            raise TimeoutError("FPW row bound of {} s".format(bound))
        handler = signal.signal(signal.SIGALRM, stop)
        try:
            signal.setitimer(signal.ITIMER_REAL, bound)
            try:
                return _run_mode(fn, *args)
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
        finally:
            signal.signal(signal.SIGALRM, handler)

    def fpw_armed():
        """The real-time timer before and after one fpw_bounded run, armed here only where the caller has none."""
        import signal  # noqa: PLC0415  only this row arms a timer
        own = not signal.getitimer(signal.ITIMER_REAL)[0]
        if own:
            signal.setitimer(signal.ITIMER_REAL, 3600)
        try:
            before = signal.getitimer(signal.ITIMER_REAL)[0]
            fpw_bounded(folder_parity_check, r)
            return before, signal.getitimer(signal.ITIMER_REAL)[0]
        finally:
            if own:
                signal.setitimer(signal.ITIMER_REAL, 0)
    armed = fpw_armed()
    expect("FPW", 0 < armed[1] < armed[0], "a real-time timer that is armed must outlive a bounded run, with the time "
           "of the run off it (before and after: {!r})".format(armed))
    for vlabel, version_text, arcs in (("dev", "1.1.1-dev\n", False), ("bare", "1.1.1\n", True)):
        r = fx("w-" + vlabel, tree_version=version_text, archives=arcs)
        tag(r)
        cat = catalogue("w-" + vlabel, _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip())
        clean = [_run_mode(fn, *args) for fn, args in ((folder_parity_check, (r,)), (catalogue_check, (r, cat)))]
        expect("FPW", clean[0][0] == 0 and "PASS: plugin folder parity holds" in clean[0][1] and (
            clean[1][0] == 0 if arcs else "runs at a bare X.Y.Z VERSION at or above 1.1.1 only" in clean[1][1]),
            "the clean {} fixture must pass ({!r})".format(vlabel, clean))
        cases = [(rel, kind) for rel in ("VERSION", ".aiqt/gensrc.json", ".gitattributes", "plugin/aiqt/LICENSE",
                                         a_arc) for kind in ("missing", "changed", "unreadable", "fifo", "link")]
        for rel, kind in cases + [(".gitattributes", "filter")]:
            p = r / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            saved_bytes = p.read_bytes() if p.is_file() else None
            try:
                if kind == "filter":
                    _fp_fx_git(r, "config", "filter.fpreq.clean", "false")
                    _fp_fx_git(r, "config", "filter.fpreq.required", "true")
                    p.write_text("* text eol=lf filter=fpreq\n", encoding="utf-8")
                    lic = r / "plugin/aiqt/LICENSE"
                    lic.write_bytes(lic.read_bytes())
                    os.utime(lic, (1, 1))
                elif os.path.lexists(p):
                    os.unlink(p)
                if kind in ("changed", "unreadable"):
                    p.write_bytes(b"changed\n")
                    if kind == "unreadable":
                        os.chmod(p, 0)
                elif kind == "fifo":
                    os.mkfifo(p)
                elif kind == "link":
                    os.symlink(os.devnull, p)
                got = [fpw_bounded(fn, *args) for fn, args in ((folder_parity_check, (r,)),
                                                                (catalogue_check, (r, cat)))]
                expect("FPW", got == clean, "{} {} {} must change no exit and no output ({!r} against {!r})".format(
                    vlabel, ascii(rel), kind, got, clean))
            finally:
                if kind == "filter":
                    _fp_fx_git(r, "config", "--unset", "filter.fpreq.required")
                if os.path.lexists(p):
                    if not os.path.islink(p):
                        os.chmod(p, 0o600)
                    os.unlink(p)
                if saved_bytes is not None:
                    p.write_bytes(saved_bytes)

    # FPB: the git states. A staged change under a plugin folder is judged as the index holds it and named in a
    # note; a repository with no commit, a tree outside any git work tree and a missing git are each exit 2.
    r = fx("b-index", tree_version="1.1.1-dev\n", archives=False)
    (r / "plugin/aiqt/LICENSE").write_text("staged\n", encoding="utf-8")
    _fp_fx_git(r, "add", "plugin/aiqt/LICENSE")
    row("FPB", folder_parity_check, (r,), 0, "the git index, which differs from HEAD")
    r = _fx_tree(tmp / "fp-b-nocommit")
    (r / ".gitattributes").write_text("* text eol=lf\n", encoding="utf-8")
    _fp_fx_git(r, "init", "-q", "--template=", "-b", "main")
    # This row and the next prove only _fp_git's non-zero exit branch, whose text any failing rev-parse prints; no
    # text of their own marks the no-commit or no-work-tree state.
    row("FPB", folder_parity_check, (r,), 2, "FP git rev-parse failed")
    r = _fx_tree(tmp / "fp-b-nogit")
    (r / ".gitattributes").write_text("* text eol=lf\n", encoding="utf-8")
    # Outside any work tree rev-parse fails; under some enclosing repository its top level is not this root.
    row("FPB", folder_parity_check, (r,), 2, ("FP git rev-parse failed", "is not the repository root"))
    outer = _fp_fx(tmp / "fp-b-outer", tree_version="1.1.1-dev\n", archives=False)
    r = _fx_tree(outer / "inner")
    (r / ".gitattributes").write_text("* text eol=lf\n", encoding="utf-8")
    row("FPB", folder_parity_check, (r,), 2, "is not the repository root")
    # The same with an inner root holding a whole release tree, its archives included, tracked and committed by the
    # enclosing repository: only the top-level branch can end this run (without it the run passes, exit 0).
    outer = _fp_fx(tmp / "fp-b-outer-full", tree_version="1.1.1-dev\n", archives=False)
    r = _fx_tree(outer / "inner")
    (r / ".gitattributes").write_text("* text eol=lf\n", encoding="utf-8")
    _fp_fx_archives(r)
    _fp_fx_commit(outer)
    row("FPB", folder_parity_check, (r,), 2, "is not the repository root")
    r = fx("b-nobinary")
    saved = globals()["FP_GIT"]
    globals()["FP_GIT"] = str(tmp / "fp-no-such-git")
    try:
        row("FPB", folder_parity_check, (r,), 2, "FP git is not available")
    finally:
        globals()["FP_GIT"] = saved
    # check_main runs both legs: a 100755 entry that run_check alone passes (exit 0) is exit 1 through --check.
    r = fx("b-main", tree_version="1.1.1-dev\n", archives=False)
    _fp_fx_git(r, "update-index", "--chmod=+x", "plugin/aiqt/LICENSE")
    _fp_fx_git(r, "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "-m", "x")
    row("FPB", run_check, (r,), 0, "PASS: plugin release files hold")
    row("FPB", check_main, (r,), 1, "plugin/aiqt/LICENSE is tracked at mode 100755")
    # And the other way round: a wrong archive in the working tree only, which the parity leg alone passes (exit 0),
    # is exit 1 through --check, by run_check's own finding.
    own, allow = _fx_lists([archive_rel(n, _FX_V).split("/")[-1] for n in ("aiqt", "aiqt-hooks")])
    r = fx("b-main-tree", extra={".aiqt/core/ownership.toml": own, "tools/check_portability.py": allow})
    (r / a_arc).write_bytes((r / a_arc).read_bytes() + b"x")
    row("FPB", folder_parity_check, (r,), 0, "each archive equals its folder in the index")
    row("FPB", check_main, (r,), 1, "{} is out of date with the build".format(a_arc))

    # FP-41 to FP-45: the release commit before it is made (a bare VERSION, a changed plugin file and its new
    # archives staged, HEAD still the development commit) passes and says the index differs from HEAD; one wrong
    # archive byte there is exit 1; an unstaged plugin edit is not judged, and the one scope sentence says so; the
    # CI shape says the index equals HEAD; and an unstaged edit with an archive built from it is not judged.
    def release_shape(label):
        base = fx(label, tree_version="1.1.1-dev\n", archives=False)
        (base / "VERSION").write_text(_FX_V + "\n", encoding="utf-8")
        (base / "plugin/aiqt/LICENSE").write_text("changed for the release\n", encoding="utf-8")
        _fp_fx_archives(base)
        _fp_fx_git(base, "add", "-A")
        return base
    r = release_shape("41")
    row("FP-41", folder_parity_check, (r,), 0, ("(note) FP judged the git index, which differs from HEAD",))
    expect("FP-41", _run_mode(folder_parity_check, r)[1].count("each archive equals its folder in the index") == 1,
           "the staged release shape must pass the archive comparison")
    r = release_shape("42")
    _fp_rezip(r / a_arc, lambda n, i, d: ((i, d[:-1] + b"X") if n == "LICENSE" else (i, d)) if n is not None else [])
    row("FP-42", folder_parity_check, (r,), 1, "member LICENSE bytes differ from its file in the git index")
    r = fx("43", tree_version="1.1.1-dev\n", archives=False)
    (r / "plugin/aiqt/LICENSE").write_text("unstaged\n", encoding="utf-8")
    row("FP-43", folder_parity_check, (r,), 0, "(note) FP judges the git index and HEAD only: what is not staged is "
        "not judged here; gen_manifest.py --check compares the working-tree bytes of the files the release manifest "
        "lists with the manifest there; neither shows that the working tree equals the index\n")
    r = fx("44")
    row("FP-44", folder_parity_check, (r,), 0, "(note) FP judged the git index, which equals HEAD")
    # FP-45: a right staged archive with an unstaged plugin edit and an archive rebuilt from it in the working tree
    # passes: the index is judged.
    r = fx("45")
    (r / "plugin/aiqt/LICENSE").write_text("unstaged\n", encoding="utf-8")
    _fp_fx_archives(r)
    row("FP-45", folder_parity_check, (r,), 0, "release 1.1.1: each archive equals its folder in the index")

    # FP-55 and FP-56: the archive is read from the git index. One wrong byte staged with a right working copy is
    # exit 1; a staged plugin edit whose rebuilt archive is left unstaged is exit 1 (the staged archive is the old
    # one).
    r = fx("55")
    good = (r / a_arc).read_bytes()
    _fp_rezip(r / a_arc, lambda n, i, d: ((i, d[:-1] + b"X") if n == "LICENSE" else (i, d)) if n is not None else [])
    (r / a_arc).write_bytes(good)
    row("FP-55", folder_parity_check, (r,), 1, "member LICENSE bytes differ from its file in the git index")
    r = fx("56")
    (r / "plugin/aiqt/LICENSE").write_text("staged for the release\n", encoding="utf-8")
    _fp_fx_stage(r, "plugin/aiqt/LICENSE")
    _fp_fx_archives(r)
    row("FP-56", folder_parity_check, (r,), 1, "member LICENSE bytes differ from its file in the git index")

    # FP-58 to FP-60: at the commit the release tag names, the whole index must equal HEAD (exit 2 otherwise, as
    # --catalogue); untagged, a difference is a note; tagged and equal passes.
    r = fx("58")
    tag(r)
    row("FP-58", folder_parity_check, (r,), 0, "(note) FP judged the git index, which equals HEAD")
    r = fx("59")
    tag(r)
    (r / "README.md").write_text("staged elsewhere\n", encoding="utf-8")
    _fp_fx_stage(r, "README.md")
    row("FP-59", folder_parity_check, (r,), 2, "FP at the commit the release tag refs/tags/v1.1.1 names: the git "
        "index differs from HEAD at 1 path(s) ('README.md')")
    r = fx("60")
    (r / "plugin/aiqt/LICENSE").write_text("staged, untagged\n", encoding="utf-8")
    _fp_fx_archives(r)
    _fp_fx_git(r, "add", "-A")
    row("FP-60", folder_parity_check, (r,), 0, "(note) FP judged the git index, which differs from HEAD")

    # FP-61: a tracked name that is not UTF-8 outside every plugin folder, staged, is a finding of the portable-name
    # rules (decoded with surrogateescape it holds a character that is not ASCII); at the tagged commit the whole
    # index is compared with HEAD first and it is exit 2 with its own text.
    r = fx("61", tree_version="1.1.1-dev\n", archives=False)
    (r / "docs").mkdir(exist_ok=True)
    with open(os.path.join(str(r).encode("utf-8"), b"docs/odd-\xff.txt"), "wb") as fh:
        fh.write(b"x\n")
    _fp_fx_git(r, "add", "-A")
    row("FP-61", folder_parity_check, (r,), 1, "FP docs/odd-\\udcff.txt is not a portable name: it holds a character "
        "that is not ASCII")
    r = fx("61-tag")
    tag(r)
    (r / "docs").mkdir(exist_ok=True)
    with open(os.path.join(str(r).encode("utf-8"), b"docs/odd-\xff.txt"), "wb") as fh:
        fh.write(b"x\n")
    _fp_fx_git(r, "add", "-A")
    # This row proves the non-UTF-8 branch by its text and not by its exit: without it another exit 2 text prints.
    row("FP-61", folder_parity_check, (r,), 2, "the git index differs from HEAD at a path that is not UTF-8 "
        "(b'docs/odd-\\xff.txt')")

    # FP-62: a file written again with the same bytes (stale index stat data) passes; the index is judged.
    r = fx("62", tree_version="1.1.1-dev\n", archives=False)
    lic_bytes = (r / "plugin/aiqt/LICENSE").read_bytes()
    (r / "plugin/aiqt/LICENSE").write_bytes(lic_bytes)
    os.utime(r / "plugin/aiqt/LICENSE", (1, 1))
    listed = _fp_fx_git(r, "diff-files", "--name-only", "-z").decode("utf-8")
    text62 = _run_mode(folder_parity_check, r)[1]
    expect("FP-62", "plugin/aiqt/LICENSE" in listed and "PASS: plugin folder parity holds" in text62,
           "a path with stale stat data only must pass ({!r}; {!r})".format(listed, text62[-300:]))

    # FP-63: unset filter and working-tree-encoding give the blob's bytes and pass; the set forms stay refused
    # (FP-5, FP-6).
    r = attributes_after("63", "* text eol=lf -filter -working-tree-encoding\n")
    row("FP-63", folder_parity_check, (r,), 0, "PASS: plugin folder parity holds in the git index")

    # FP-64: a member name holding a newline prints as one escaped field on its finding line.
    r = fx("64")
    _fp_rezip(r / a_arc, lambda n, i, d: (i, d) if n is not None else [("x\nPASS: y", b"x\n")])
    row("FP-64", folder_parity_check, (r,), 1, "\n  FP {} member x\\nPASS: y is not in the plugin folder in the git "
        "index (a name difference)\n".format(a_arc))

    # FP-65 to FP-70: VERSION, the marketplace and .aiqt/gensrc.json come from the git index for FP and --catalogue;
    # an unstaged working copy of each changes nothing FP judges, one of VERSION or the marketplace nothing --catalogue
    # judges, and one of VERSION leaves the parity finding printed under --check.
    r = fx("65")
    _fp_rezip(r / a_arc, lambda n, i, d: ((i, d[:-1] + b"X") if n == "LICENSE" else (i, d)) if n is not None else [])
    (r / "VERSION").write_text("1.1.2-dev\n", encoding="utf-8")
    row("FP-65", folder_parity_check, (r,), 1, "member LICENSE bytes differ from its file in the git index")
    row("FP-65", check_main, (r,), 1, "member LICENSE bytes differ from its file in the git index")
    r = fx("66", tree_version="1.1.1-dev\n", archives=False)
    (r / "VERSION").write_text(_FX_V + "\n", encoding="utf-8")
    row("FP-66", folder_parity_check, (r,), 0, "development state: folders in the index only")
    mp_rel = "/".join(REPO_MARKETPLACE_PARTS)

    def drop_hooks(base):
        data = json.loads((base / mp_rel).read_text(encoding="utf-8"))
        data["plugins"] = [p for p in data["plugins"] if p.get("name") != "aiqt-hooks"]
        (base / mp_rel).write_text(json.dumps(data), encoding="utf-8")
    r = fx("67")
    h_arc = archive_rel("aiqt-hooks", _FX_V)
    _fp_rezip(r / h_arc, lambda n, i, d: (i, d + b"x") if n is not None else [])
    drop_hooks(r)
    row("FP-67", folder_parity_check, (r,), 1, "FP {} member".format(h_arc))
    r = fx("68", tree_version="1.1.1-dev\n", archives=False, extra={"plugin/aiqt/stray.txt": "x\n"})
    reg = json.loads((r / ".aiqt/gensrc.json").read_text(encoding="utf-8"))
    reg["generated"].append({"kind": "file", "target": "plugin/aiqt/stray.txt"})
    (r / ".aiqt/gensrc.json").write_text(json.dumps(reg), encoding="utf-8")
    row("FP-68", folder_parity_check, (r,), 1, "plugin/aiqt/stray.txt is covered by no .aiqt/gensrc.json target")
    r = fx("69")
    tag(r)
    c69 = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
    (r / "VERSION").write_text("1.1.2-dev\n", encoding="utf-8")
    row("FP-69", catalogue_check, (r, catalogue("v69", c69)), 0, "PASS: the catalogue pins aiqt of release 1.1.1")
    r = fx("70")
    tag(r)
    c70 = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
    drop_hooks(r)
    row("FP-70", catalogue_check, (r, catalogue("v70", c70)), 0,
        "(note) plugin aiqt-hooks of this repository has no catalogue entry; not judged")

    # FP-71 and FP-72: a working copy written again with the same bytes, at mode 100755 and under a name holding a
    # newline, leaves FP judging the index.
    r = fx("71", tree_version="1.1.1-dev\n", archives=False)
    _fp_fx_git(r, "update-index", "--chmod=+x", "plugin/aiqt/LICENSE")
    _fp_fx_git(r, "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "-m", "x")
    os.chmod(r / "plugin/aiqt/LICENSE", 0o755)
    for label, rel in (("71", "plugin/aiqt/LICENSE"), ("72", "plugin/aiqt/a\nb.md")):
        if label == "72":
            r = fx("72", tree_version="1.1.1-dev\n", archives=False, extra={rel: "x\n"})
        (r / rel).write_bytes((r / rel).read_bytes())
        os.utime(r / rel, (1, 1))
        listed = _fp_fx_git(r, "diff-files", "--name-only", "-z").decode("utf-8")
        text = _run_mode(folder_parity_check, r)[1]
        expect("FP-" + label, rel in listed and "FP judged the git index" in text,
               "a path written again with the same bytes must leave the index judged ({!r}; {!r})".format(
                   listed, text[-300:]))

    # FP-73 and FP-74: an archive the index holds at another mode is exit 2 by its kind.
    r = fx("73")
    _fp_fx_git(r, "update-index", "--chmod=+x", "--", a_arc)
    row("FP-73", folder_parity_check, (r,), 2, "FP {} is in the git index at mode 100755, not 100644 (an "
        "executable file)".format(a_arc))
    r = fx("74")
    arc_oid = _fp_fx_git(r, "rev-parse", "HEAD:" + a_arc).decode("ascii").strip()
    _fp_fx_git(r, "update-index", "--cacheinfo", "120000,{},{}".format(arc_oid, a_arc))
    row("FP-74", folder_parity_check, (r,), 2, "FP {} is in the git index at mode 120000, not 100644 (a symbolic "
        "link)".format(a_arc))

    # FP-75 and FP-76: a release tag that exists and names no commit (a tree, a missing object) is exit 2.
    r = fx("75")
    _fp_fx_git(r, "update-ref", "refs/tags/v" + _FX_V,
               _fp_fx_git(r, "rev-parse", "HEAD^{tree}").decode("ascii").strip())
    row("FP-75", folder_parity_check, (r,), 2, "FP the release tag refs/tags/v1.1.1 names no commit")
    r = fx("76")
    (r / ".git/refs/tags").mkdir(parents=True, exist_ok=True)
    (r / ".git/refs/tags/v1.1.1").write_text("1" * 40 + "\n", encoding="ascii")
    row("FP-76", folder_parity_check, (r,), 2, "FP the release tag refs/tags/v1.1.1 names no commit")

    # FP-46 to FP-49 and FP-26, FP-27: the attributes come from the git index (git check-attr --cached). ident in
    # the root file, in a nested file and through a root macro, each staged, is exit 1; -ident passes; the same
    # ident change left unstaged is not judged (exit 0); and an index with no .gitattributes is exit 2.
    r = staged_attributes("46", ".gitattributes", "* text eol=lf\nplugin/aiqt/LICENSE ident\n",
                          tree_version="1.1.1-dev\n", archives=False)
    row("FP-46", folder_parity_check, (r,), 1, "plugin/aiqt/LICENSE has the ident attribute (set)")
    r = staged_attributes("47", "plugin/.gitattributes", "aiqt/LICENSE ident\n", tree_version="1.1.1-dev\n",
                          archives=False)
    row("FP-47", folder_parity_check, (r,), 1, "plugin/aiqt/LICENSE has the ident attribute (set)")
    r = staged_attributes("48", ".gitattributes", "[attr]fpmacro ident\n* text eol=lf\nplugin/aiqt/LICENSE fpmacro\n",
                          tree_version="1.1.1-dev\n", archives=False)
    row("FP-48", folder_parity_check, (r,), 1, "plugin/aiqt/LICENSE has the ident attribute (set)")
    r = staged_attributes("49", ".gitattributes", "* text eol=lf -ident\n", tree_version="1.1.1-dev\n",
                          archives=False)
    row("FP-49", folder_parity_check, (r,), 0, "development state: folders in the index only")
    r = staged_attributes("27", ".gitattributes", "* text eol=lf\nplugin/aiqt/LICENSE ident\n", stage=False,
                          tree_version="1.1.1-dev\n", archives=False)
    row("FP-27", folder_parity_check, (r,), 0, "development state: folders in the index only")
    r = fx("26", tree_version="1.1.1-dev\n", archives=False)
    _fp_fx_git(r, "rm", "-q", "--cached", "--", ".gitattributes")
    # These two rows prove the not-staged branch by their text and not by their exit: without it a KeyError.
    row("FP-26", folder_parity_check, (r,), 2, "FP .gitattributes is not staged in the git index")
    r = fx("26-nested", tree_version="1.1.1-dev\n", archives=False, extra={"plugin/.gitattributes": "** text eol=lf\n"})
    _fp_fx_git(r, "rm", "-q", "--cached", "--", ".gitattributes")
    row("FP-26", folder_parity_check, (r,), 2, "FP .gitattributes is not staged in the git index")

    # FP-50 to FP-52: one form of the kind for index entries: a symlink and a gitlink are named by kind, and an
    # unmerged entry is exit 2, never judged as a file.
    r = fx("50", tree_version="1.1.1-dev\n", archives=False)
    lic = _fp_fx_git(r, "rev-parse", "HEAD:plugin/aiqt/LICENSE").decode("ascii").strip()
    head = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
    _fp_fx_git(r, "update-index", "--add", "--cacheinfo", "120000,{},plugin/aiqt/link".format(lic))
    row("FP-50", folder_parity_check, (r,), 1, "plugin/aiqt/link is tracked at mode 120000, not 100644 (a symbolic "
        "link)")
    r = fx("51", tree_version="1.1.1-dev\n", archives=False)
    _fp_fx_git(r, "update-index", "--add", "--cacheinfo", "160000,{},plugin/aiqt/sub".format(head))
    row("FP-51", folder_parity_check, (r,), 1, "plugin/aiqt/sub is tracked at mode 160000, not 100644 (a gitlink")
    r = fx("52", tree_version="1.1.1-dev\n", archives=False)
    unmerged = "0 {}\tplugin/aiqt/LICENSE\n".format("0" * 40) + "".join(
        "100644 {} {}\tplugin/aiqt/LICENSE\n".format(lic, s) for s in (1, 2, 3))
    _fp_fx_git(r, "update-index", "--index-info", stdin=unmerged.encode("ascii"))
    row("FP-52", folder_parity_check, (r,), 2, "FP plugin/aiqt/LICENSE is unmerged in the git index (stage 1)")

    # FP-83: at a bare VERSION a symbolic link and a gitlink are exit 1 by their kind, the archive holding a member of
    # that name; a gitlink names a commit, so no blob is read for it. FP-84: --check there, run_check passing.
    for label, mode, oid, kind in (("83-link", "120000", lic, "a symbolic link"),
                                   ("83-sub", "160000", head, "a gitlink")):
        r = fx(label)
        _fp_fx_git(r, "update-index", "--add", "--cacheinfo", "{},{},plugin/aiqt/sub".format(mode, oid))
        _fp_rezip(r / a_arc, lambda n, i, d: (i, d) if n is not None else [("sub", b"licence\n")])
        row("FP-83", folder_parity_check, (r,), 1, "FP plugin/aiqt/sub is tracked at mode {}, not 100644 ({}".format(
            mode, kind))
    own, allow = _fx_lists([archive_rel(n, _FX_V).split("/")[-1] for n in ("aiqt", "aiqt-hooks")])
    r = fx("84", extra={".aiqt/core/ownership.toml": own, "tools/check_portability.py": allow})
    _fp_fx_git(r, "update-index", "--add", "--cacheinfo", "160000,{},plugin/aiqt/sub".format(head))
    row("FP-84", run_check, (r,), 0, "PASS: plugin release files hold (release 1.1.1)")
    row("FP-84", check_main, (r,), 1, "FP plugin/aiqt/sub is tracked at mode 160000, not 100644 (a gitlink")

    # FP-85: an entry added with intent only, at a path HEAD lacks and at one HEAD holds, at a development and at a
    # bare VERSION, is exit 2 by its own text.
    for vlabel, version_text, arcs in (("dev", "1.1.1-dev\n", False), ("bare", "1.1.1\n", True)):
        for rel in ("plugin/aiqt/skills/aiqt/new.md", "plugin/aiqt/LICENSE"):
            r = fx("85-{}-{}".format(vlabel, len(rel)), tree_version=version_text, archives=arcs)
            (r / rel).write_text("new\n", encoding="utf-8")
            if rel.endswith("LICENSE"):
                _fp_fx_git(r, "update-index", "--force-remove", "--", rel)
            _fp_fx_git(r, "add", "-N", "--", rel)
            row("FP-85", folder_parity_check, (r,), 2, "FP entries added with intent only (git add -N): {};".format(
                ascii(rel)))
    # FP-85: two entries added with intent only, in two plugin folders, are both named.
    r = fx("85-two", tree_version="1.1.1-dev\n", archives=False)
    for rel in ("plugin/aiqt/new.md", "plugin/aiqt-hooks/new.md"):
        (r / rel).write_text("new\n", encoding="utf-8")
        _fp_fx_git(r, "add", "-N", "--", rel)
    row("FP-85", folder_parity_check, (r,), 2, "FP entries added with intent only (git add -N): "
        "'plugin/aiqt-hooks/new.md', 'plugin/aiqt/new.md';")

    # FP-86: a DEFLATE member whose data is corrupt is a zip that cannot be read (zlib.error), exit 2.
    r = fx("86")

    def deflated(n, i, d):
        if n == "LICENSE":
            i.compress_type = zipfile.ZIP_DEFLATED
        return (i, d) if n is not None else None
    _fp_rezip(r / a_arc, deflated, stage=False)
    blob = bytearray((r / a_arc).read_bytes())
    at = blob.find(b"PK\x03\x04")
    while at != -1 and blob[at + 30:at + 37] != b"LICENSE":
        at = blob.find(b"PK\x03\x04", at + 4)
    blob[at + 37 + int.from_bytes(blob[at + 28:at + 30], "little")] = 0xFF
    (r / a_arc).write_bytes(bytes(blob))
    _fp_fx_stage(r, a_arc)
    row("FP-86", folder_parity_check, (r,), 2, "is not a readable zip: Error -3 while decompressing data")

    # FP-87: a VERSION in the git index that does not parse is exit 2 with the parser's text.
    r = fx("87", tree_version="1.1.1-dev\n", archives=False)
    (r / "VERSION").write_text("1.1\n", encoding="utf-8")
    _fp_fx_stage(r, "VERSION")
    row("FP-87", folder_parity_check, (r,), 2, "VERSION '1.1\\n' is not X.Y.Z or X.Y.Z-dev followed by one newline")

    # FP-88: portable_name_problems itself; each arm, the NFC pair among them, and one name that passes.
    for names, want in ((["a\x7fb"], "a\\x7fb is not a portable name: a part holds a control character"),
                        (["x /y"], "part 'x ' ends in a dot or a space"),
                        (["COM1.txt"], "part 'COM1.txt' is a reserved device name"),
                        (["d/LPT9"], "part 'LPT9' is a reserved device name"),
                        (["\u00e9", "e\u0301"], "names collide after case folding: e\\u0301, \\xe9"),
                        (["A/x", "a/y"], "names collide after case folding: A, a"),
                        (["caf\u00e9.md"], "caf\\xe9.md is not a portable name: it holds a character that is not "
                                           "ASCII"),
                        (["skills/aiqt/SKILL.md", "LICENSE"], None)):
        got = portable_name_problems(names)
        expect("FP-88", any(want in g for g in got) if want else got == [], "{} must give {!r} ({!r})".format(
            ascii(names), want, got))
    # Each refused character other than the colon, which FP-20 holds, is the one finding of its own name.
    for c in '<>"|?*\\':
        want = ["FP {} is not a portable name: a part holds a control character or one of < > : \" | ? * \\".format(
            _fp_show("a" + c + "b"))]
        got = portable_name_problems(["a" + c + "b"])
        expect("FP-88", got == want, "a name with the character {} must give {!r} ({!r})".format(ascii(c), want, got))

    # FP-20 to FP-29: the remaining portable-name, archive, folder and attributes-file branches.
    r = fx("20", tree_version="1.1.1-dev\n", archives=False, extra={"plugin/aiqt/skills/aiqt/a:b.md": "x\n"})
    row("FP-20", folder_parity_check, (r,), 1, "skills/aiqt/a:b.md is not a portable name: a part holds a control "
        "character")
    r = fx("21", tree_version="1.1.1-dev\n", archives=False, extra={"plugin/aiqt/skills/aiqt/x.": "x\n"})
    row("FP-21", folder_parity_check, (r,), 1, "part 'x.' ends in a dot or a space")
    import warnings  # noqa: PLC0415  zipfile warns when it writes the repeated name this fixture needs
    r = fx("23")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        _fp_rezip(r / a_arc, lambda n, i, d: (i, d) if n is not None else [("LICENSE", (r / "plugin/aiqt/LICENSE")
                                                                             .read_bytes())])
    row("FP-23", folder_parity_check, (r,), 1, "{} names member LICENSE more than once".format(a_arc))
    # FP-101: a second central record of LICENSE at the same offset is the repeated member finding, and zipfile's
    # warning on the overlap stays off stderr.
    r = fx("101")
    data = (r / a_arc).read_bytes()
    eocd = data.rindex(b"PK\x05\x06")
    count, size, off = (int.from_bytes(data[eocd + a:eocd + z], "little") for a, z in ((10, 12), (12, 16), (16, 20)))
    cd, pos, rec = data[off:off + size], 0, b""
    while pos < len(cd):
        nl = int.from_bytes(cd[pos + 28:pos + 30], "little")
        end = pos + 46 + sum(int.from_bytes(cd[pos + k:pos + k + 2], "little") for k in (28, 30, 32))
        rec = cd[pos:end] if cd[pos + 46:pos + 46 + nl] == b"LICENSE" else rec
        pos = end
    (r / a_arc).write_bytes(data[:off] + cd + rec + data[eocd:eocd + 8] + (count + 1).to_bytes(2, "little") * 2
                            + (size + len(rec)).to_bytes(4, "little") + data[eocd + 16:])
    _fp_fx_stage(r, a_arc)
    rc, text = _run_mode(folder_parity_check, r)
    expect("FP-101", rc == 1 and "{} names member LICENSE more than once".format(a_arc) in text and rec
           and "Warning" not in text, "must be exit 1 naming the repeated member, no warning (exit {}: {!r})".format(
               rc, text[-400:]))
    # FP-102: a member whose central record has an extra field is a finding, since the builder writes none; here a
    # field of the kind 0x7075 gives LICENSE the name evil.md in a program that reads that field.
    r = fx("102")
    field = (b"\x75\x70" + (12).to_bytes(2, "little") + b"\x01" + zlib.crc32(b"LICENSE").to_bytes(4, "little")
             + b"evil.md")

    def with_extra(n, i, d):
        if n is None:
            return []
        if n == "LICENSE":
            i.extra = field
        return i, d
    _fp_rezip(r / a_arc, with_extra)
    row("FP-102", folder_parity_check, (r,), 1,
        "{} member LICENSE has an extra field in its central record".format(a_arc))

    # FP-103 to FP-107: an archive zipfile reads as the plugin folder and whose bytes are not the builder's is one
    # finding, by the comparison of the whole bytes alone.
    def recontained(label, method=zipfile.ZIP_STORED, stream=b"licence\n", local=b"licence\n", extra=b"", attr=0,
                    comment=b""):
        """A fixture whose staged aiqt archive has LICENSE at method with the data stream, a local header giving the
        CRC and size of local and holding extra, attr in the low 16 bits of its external attributes, and comment."""
        base = fx(label)
        data = (base / a_arc).read_bytes()
        end = data.rindex(b"PK\x05\x06")
        off = int.from_bytes(data[end + 16:end + 20], "little")
        body, cd = data[:off], bytearray(data[off:end])
        name_at = cd.index(b"LICENSE")
        at = int.from_bytes(cd[name_at - 4:name_at], "little")
        rest = at + 37 + len(b"licence\n")
        new = (body[at:at + 8] + method.to_bytes(2, "little") + body[at + 10:at + 14]
               + zlib.crc32(local).to_bytes(4, "little") + len(stream).to_bytes(4, "little")
               + len(local).to_bytes(4, "little") + body[at + 26:at + 28] + len(extra).to_bytes(2, "little")
               + b"LICENSE" + extra + stream)
        moved = at + len(new) - rest
        rec = name_at - 46
        cd[rec + 10:rec + 12] = method.to_bytes(2, "little")
        cd[rec + 20:rec + 24] = len(stream).to_bytes(4, "little")
        cd[rec + 38:rec + 40] = attr.to_bytes(2, "little")
        pos = 0
        while pos < len(cd):
            start = int.from_bytes(cd[pos + 42:pos + 46], "little")
            if start > at:
                cd[pos + 42:pos + 46] = (start + moved).to_bytes(4, "little")
            pos += 46 + int.from_bytes(cd[pos + 28:pos + 30], "little")
        (base / a_arc).write_bytes(body[:at] + new + body[rest:] + bytes(cd) + data[end:end + 16]
                                   + (off + moved).to_bytes(4, "little") + len(comment).to_bytes(2, "little") + comment)
        _fp_fx_stage(base, a_arc)
        return base
    longer = b"licence\nMORE BYTES\n"
    packer = zlib.compressobj(9, zlib.DEFLATED, -15)
    packed = packer.compress(longer) + packer.flush()
    whole = ("FAIL: 1 folder parity finding(s)\n  FP {} is not, byte for byte, the archive the builder makes from the "
             "plugin folder in the git index; stage the plugin folder, rebuild the archive and stage it, with the "
             "Python that built the release\n".format(a_arc))
    r = recontained("103", method=zipfile.ZIP_DEFLATED, stream=packed, local=longer)
    row("FP-103", folder_parity_check, (r,), 1, whole)
    r = recontained("104", method=zipfile.ZIP_DEFLATED, stream=packed)
    row("FP-104", folder_parity_check, (r,), 1, whole)
    r = recontained("105", attr=0x10)
    row("FP-105", folder_parity_check, (r,), 1, whole)
    r = recontained("106", extra=b"\xfe\xca\x02\x00hi")
    row("FP-106", folder_parity_check, (r,), 1, whole)
    r = recontained("107", comment=b"a comment")
    row("FP-107", folder_parity_check, (r,), 1, whole)
    # FP-108 to FP-110: a member whose LZMA or Zstandard data its decoder rejects while the check reads it, and one
    # whose zip64 header offset is too large for seek, is a zip that cannot be read (LZMAError, ZstdError,
    # OverflowError), exit 2.
    # The data is written by hand, so the rows also run on a Python without lzma or zstd, where zipfile refuses the
    # method by the second text.
    unread = "FP {} is not a readable zip: ".format(a_arc)
    r = recontained("108", method=zipfile.ZIP_LZMA, stream=b"\x09\x04\x05\x00\x5d\x00\x00\x80\x00" + b"\xff" * 16)
    row("FP-108", folder_parity_check, (r,), 2, (
        unread + "Corrupt input data", unread + "Compression requires the (missing) lzma module"))
    r = recontained("109", method=zipfile.ZIP_ZSTANDARD, stream=b"not a zstd frame")
    row("FP-109", folder_parity_check, (r,), 2, (
        unread + "Unable to decompress Zstandard data", unread + "Compression requires the (missing) compression.zstd"))
    r = fx("110")
    data = (r / a_arc).read_bytes()
    eocd = data.rindex(b"PK\x05\x06")
    off = int.from_bytes(data[eocd + 16:eocd + 20], "little")
    cd = bytearray(data[off:eocd])
    at = cd.index(b"LICENSE")
    cd[at - 16:at - 14] = (12).to_bytes(2, "little")
    cd[at - 4:at] = b"\xff" * 4
    cd[at + 7:at + 7] = b"\x01\x00\x08\x00" + (1 << 63).to_bytes(8, "little")
    (r / a_arc).write_bytes(data[:off] + cd + data[eocd:eocd + 12] + len(cd).to_bytes(4, "little") + data[eocd + 16:])
    _fp_fx_stage(r, a_arc)
    row("FP-110", folder_parity_check, (r,), 2, unread + "Python int too large to convert to C")
    # FP-111: a tracked path that is, from the plugin folder, one byte longer than a zip can name is exit 2 where the
    # check calls the builder (struct.error).
    r = fx("111")
    lic = _fp_fx_git(r, "rev-parse", "HEAD:plugin/aiqt/LICENSE").decode("ascii").strip()
    _fp_fx_git(r, "update-index", "--add", "--index-info", stdin="100644 {}\tplugin/aiqt/skills/{}\n".format(
        lic, "x" * (65536 - len("skills/"))).encode("ascii"))
    row("FP-111", folder_parity_check, (r,), 2, "FP {} cannot be built from the plugin folder in the git index: a path "
        "there is longer than the 65535 bytes a zip can name".format(a_arc))
    r = fx("24")
    blob = bytearray((r / a_arc).read_bytes())
    at = blob.find(b"PK\x01\x02")
    while at != -1:
        size = int.from_bytes(blob[at + 28:at + 30], "little")
        if blob[at + 46:at + 46 + size] == b"LICENSE":
            blob[at + 8:at + 10] = (int.from_bytes(blob[at + 8:at + 10], "little") | 0x0800).to_bytes(2, "little")
        at = blob.find(b"PK\x01\x02", at + 46)
    (r / a_arc).write_bytes(bytes(blob))
    _fp_fx_stage(r, a_arc)
    row("FP-24", folder_parity_check, (r,), 1, "member LICENSE has general purpose flags 0x0800, not 0")
    r = fx("25", tree_version="1.1.1-dev\n", archives=False)
    _fp_fx_git(r, "rm", "-r", "-q", "--cached", "--", "plugin/aiqt-hooks")
    row("FP-25", folder_parity_check, (r,), 1, "FP plugin aiqt-hooks: the git index holds no file under "
        "plugin/aiqt-hooks/")
    r = fx("28", tree_version="1.1.1-dev\n", archives=False)
    (r / ".git/info").mkdir()
    (r / ".git/info/attributes").write_text("* -text\n", encoding="utf-8")
    row("FP-28", folder_parity_check, (r,), 2, ".git/info/attributes is present and not an empty file")
    # A link to an empty file and an empty folder are refused there too: neither is itself an empty file.
    r = fx("28-link", tree_version="1.1.1-dev\n", archives=False)
    (r / ".git/info").mkdir()
    (r / ".git/info/empty").write_bytes(b"")
    os.symlink("empty", r / ".git/info/attributes")
    row("FP-28", folder_parity_check, (r,), 2, ".git/info/attributes is present and not an empty file")
    r = fx("28-folder", tree_version="1.1.1-dev\n", archives=False)
    (r / ".git/info/attributes").mkdir(parents=True)
    row("FP-28", folder_parity_check, (r,), 2, ".git/info/attributes is present and not an empty file")
    r = fx("29", tree_version="1.1.1-dev\n", archives=False)
    (r / ".git/info").write_text("not a directory\n", encoding="utf-8")
    row("FP-29", folder_parity_check, (r,), 2, "FP cannot examine .git/info/attributes")

    # FPG: git output that does not parse, FPV: a git that refuses check-attr's --cached option, and FP-53: a git
    # call that runs past FP_GIT_TIMEOUT. A fixture program stands in for git through the FP_GIT seam: it answers
    # the one call under test, hands every other call to the real git by its absolute path, and records each call
    # so the row can show its answer was used.
    import shutil  # noqa: PLC0415  the real git's absolute path, for the fixture program only
    saved = globals()["FP_GIT"]
    real_git = shutil.which(saved)
    if real_git is None:
        expect("FPG", False, "NOT RUN: no absolute path for git; coverage that did not run FAILS the self-test")
        return
    real_git = os.path.abspath(real_git)
    fake_body = (
        "import json, subprocess, sys, time\n"
        "args = sys.argv[1:]\n"
        "at = args.index('-C') + 2 if '-C' in args else len(args)\n"
        "sub = args[at] if at < len(args) else ''\n"
        "def real(data=None):\n"
        "    return subprocess.run([REAL] + args, input=sys.stdin.buffer.read() if data is None else data,\n"
        "                          capture_output=True)\n"
        "def answer(out=b'', err=b'', rc=0):\n"
        "    with open(LOG, 'a', encoding='utf-8') as fh:\n"
        "        fh.write(json.dumps(['answered', MODE, args]) + '\\n')\n"
        "    sys.stdout.buffer.write(out)\n"
        "    sys.stderr.buffer.write(err)\n"
        "    sys.stdout.flush()\n"
        "    sys.exit(rc)\n"
        "with open(LOG, 'a', encoding='utf-8') as fh:\n"
        "    fh.write(json.dumps(['call', MODE, args]) + '\\n')\n"
        "if MODE == 'top' and sub == 'rev-parse' and '--show-toplevel' in args:\n"
        "    answer(b'/nonexistent-fp-top\\n')\n"
        "if MODE == 'head' and sub == 'rev-parse' and '--verify' in args:\n"
        "    answer(real().stdout.upper())\n"
        "if MODE == 'entry' and sub == 'ls-files' and 'plugin/aiqt/' in args:\n"
        "    answer(real().stdout + b'100644 ' + b'0' * 40 + b'\\0')\n"
        "if MODE == 'utf8' and sub == 'ls-files' and 'plugin/aiqt/' in args:\n"
        "    answer(real().stdout + b'100644 ' + b'0' * 40 + b' 0\\tplugin/aiqt/\\xff\\0')\n"
        "if MODE == 'folder' and sub == 'ls-files' and 'plugin/aiqt/' in args:\n"
        "    answer(real().stdout + b'100644 ' + b'0' * 40 + b' 0\\tplugin/aiqt/LICENSE/x\\0')\n"
        "if MODE == 'folder' and sub == 'ls-files' and '-s' not in args:\n"
        "    answer(real().stdout + b'plugin/aiqt/LICENSE/x\\0')\n"
        "if MODE in ('blob', 'big', 'trunc', 'size') and sub == 'cat-file':\n"
        "    oid = sys.stdin.buffer.read().split(b'\\n')[0]\n"
        "    answer({'blob': oid + b' tree 5\\nabcde\\n',\n"
        "            'big': oid + b' blob ' + str(BIG).encode() + b'\\n' + b'x' * BIG + b'\\n',\n"
        "            'trunc': oid + b' blob 5\\nab',\n"
        "            'size': oid + b' blob 5x\\nabcde\\n'}[MODE])\n"
        "if MODE.startswith('size-') and sub == 'cat-file':\n"
        "    got = real().stdout\n"
        "    head, _sep, rest = got.partition(b'\\n')\n"
        "    f = head.split(b' ')\n"
        "    form = {'size-plus': b'+' + f[2], 'size-under': b'0_' + f[2], 'size-space': b' ' + f[2]}[MODE]\n"
        "    answer(f[0] + b' ' + f[1] + b' ' + form + b'\\n' + rest)\n"
        "if MODE == 'err2' and sub == 'diff-index':\n"
        "    answer(err=b'fatal: one\\nfatal: two\\n', rc=128)\n"
        "if MODE == 'slow' and sub == 'diff-index':\n"
        "    with open(LOG, 'a', encoding='utf-8') as fh:\n"
        "        fh.write(json.dumps(['answered', MODE, args]) + '\\n')\n"
        "    time.sleep(120)\n"
        "if MODE.startswith('attr') and sub == 'check-attr':\n"
        "    data = sys.stdin.buffer.read()\n"
        "    if MODE == 'attr-option':\n"
        "        answer(err=b\"error: unknown option `cached'\\nusage: git check-attr [-a | --all | <attr>...] [--] \"\n"
        "               b'<pathname>...\\n', rc=129)\n"
        "    got = real(data).stdout\n"
        "    answer({'attr-parse': got + b'x', 'attr-unasked': got + b'plugin/aiqt/LICENSE\\0text\\0set\\0',\n"
        "            'attr-missing': b''}[MODE])\n"
        "import os\n"
        "os.execv(REAL, [REAL] + args)\n")

    def faked(tag, label, mode, want_rc, want_text, base, timeout=None):
        prog = tmp / "fp-git-{}".format(label)
        log = tmp / "fp-git-{}.log".format(label)
        prog.write_text("#!{} -I\nMODE, LOG, REAL, BIG = {!r}, {!r}, {!r}, {!r}\n{}".format(
            sys.executable, mode, str(log), real_git, MAX_READ_BYTES + 1, fake_body),
            encoding="utf-8")
        os.chmod(prog, 0o700)
        saved_timeout = globals()["FP_GIT_TIMEOUT"]
        globals()["FP_GIT"] = str(prog)
        if timeout is not None:
            globals()["FP_GIT_TIMEOUT"] = timeout
        try:
            row(tag, folder_parity_check, (base,), want_rc, want_text)
        finally:
            globals()["FP_GIT"] = saved
            globals()["FP_GIT_TIMEOUT"] = saved_timeout
        calls = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
        expect(tag, any(json.loads(c)[0] == "answered" for c in calls),
               "the fixture git must have answered the call under test ({} calls recorded)".format(len(calls)))

    d = fx("g-dev", tree_version="1.1.1-dev\n", archives=False)
    rel = fx("g-rel")
    # top proves the samefile OSError branch by its text (without that branch the OSError ends the run as exit 2
    # with Python's text); the branch for another top level is proved by the FPB row with an enclosing repository.
    faked("FPG", "top", "top", 2, "FP cannot compare the git top level '/nonexistent-fp-top'", d)
    # head proves the commit-shape branch alone: without it the uppercase answer passes (exit 0).
    faked("FPG", "head", "head", 2, "FP HEAD names no commit", d)
    # FP-77: git's error output of two lines prints escaped on the one error line. This row proves the escaping by
    # its text and not by its exit, which is 2 either way.
    faked("FP-77", "err2", "err2", 2, "error: folder parity: FP git diff-index failed (exit 128): fatal: one\\n"
          "fatal: two; fail-closed\n", d)
    faked("FPG", "entry", "entry", 2, "FP git printed a malformed entry", d)
    faked("FPG", "utf8", "utf8", 2, "FP git printed a path that is not UTF-8", d)
    # FP-22 proves the file-and-folder text is printed; its exit 1 also comes from the coverage finding for the
    # added path, so the exit alone does not prove that branch.
    faked("FP-22", "folder", "folder", 1, "FP plugin/aiqt/LICENSE is both a file and a folder", d)
    # The blob rows need the release state: only there does FP read a blob.
    faked("FPG", "blob", "blob", 2, "FP git cat-file did not give blob", rel)
    faked("FPG", "big", "big", 2, "is larger than {} bytes (MAX_READ_BYTES)".format(MAX_READ_BYTES), rel)
    faked("FPG", "trunc", "trunc", 2, "is truncated", rel)
    faked("FP-54", "size", "size", 2, "FP git cat-file --batch printed a size that is not an integer for object", rel)
    # size-plus and size-under give every blob's true bytes with a first size of +N or 0_N, which int() takes and
    # the pattern refuses: only the pattern's branch can end these runs (without it they pass, exit 0).
    faked("FP-54", "size-plus", "size-plus", 2, "printed a size that is not an integer for object", rel)
    faked("FP-54", "size-under", "size-under", 2, "printed a size that is not an integer for object", rel)
    # size-space (a size after two spaces) is refused earlier, by the field count, so it does not reach the pattern.
    faked("FP-54", "size-space", "size-space", 2, "FP git cat-file did not give blob", rel)
    faked("FPG", "attr-parse", "attr-parse", 2, "FP git check-attr printed output that does not parse", d)
    # attr-unasked proves the unasked branch by its text; without it the run still ends as exit 2, through the
    # no-answer branch. attr-missing proves the no-answer branch by its text; without it a KeyError escapes.
    faked("FPG", "attr-unasked", "attr-unasked", 2, "which was not asked", d)
    faked("FPG", "attr-missing", "attr-missing", 2, "FP git check-attr gave no answer for every attribute of", d)
    faked("FPV", "attr-option", "attr-option", 2, "FP git check-attr failed (exit 129): error: unknown option "
          "`cached'", d)
    # The bound holds for every call of the run, so it leaves the earlier ones time on a loaded host and is still a
    # twentieth of the 120 seconds the fixture git sleeps.
    faked("FP-53", "slow", "slow", 2, "FP git diff-index ran past its 6 s bound (FP_GIT_TIMEOUT) and was stopped", d,
          timeout=6)

    # FPC: a catalogue with no plugins array, with no aiqt entry, and with the aiqt entry twice.
    r = fx("c-more")
    tag(r)
    commit = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()

    def entry(name):
        return {"name": name, "source": {"source": "git-subdir", "url": CATALOGUE_REPO_URL, "path": "plugin/" + name,
                                         "sha": commit}}
    for label, body, want in (("noarray", {"name": "plugins", "plugins": {}}, "FPC the catalogue has no plugins array"),
                              ("noaiqt", {"name": "plugins", "plugins": [entry("aiqt-hooks")]},
                               "FPC the catalogue has no aiqt entry"),
                              ("twice", {"name": "plugins", "plugins": [entry("aiqt"), entry("aiqt")]},
                               "FPC the catalogue lists aiqt more than once")):
        p = tmp / "fp-c-{}.json".format(label)
        p.write_text(json.dumps(body), encoding="utf-8")
        row("FPC", catalogue_check, (r, str(p)), 1, want)

    # FPR: FP and --catalogue, through a fixture git that records every call, make no diff-files and no
    # hash-object call (they read no file of the working tree through git).
    prog, log = tmp / "fp-git-record", tmp / "fp-git-record.log"
    prog.write_text("#!{} -I\nMODE, LOG, REAL, BIG = 'record', {!r}, {!r}, 0\n{}".format(
        sys.executable, str(log), real_git, fake_body), encoding="utf-8")
    os.chmod(prog, 0o700)
    globals()["FP_GIT"] = str(prog)
    try:
        got = [_run_mode(folder_parity_check, r)[0], _run_mode(catalogue_check, r, str(p))[0]]
    finally:
        globals()["FP_GIT"] = saved
    subs = []
    for c in (log.read_text(encoding="utf-8").splitlines() if log.exists() else []):
        args = json.loads(c)[2]
        at = args.index("-C") + 2 if "-C" in args else len(args)
        subs.append(args[at] if at < len(args) else "")
    expect("FPR", got == [0, 1] and "ls-files" in subs and "check-attr" in subs
           and not {"diff-files", "hash-object"} & set(subs),
           "FP and --catalogue must call no diff-files and no hash-object (exits {}, calls {})".format(got, subs))

    # FP-79 to FP-81: --catalogue judges, at C, each plugin root it judges by FP's own rules: plugin/aiqt or
    # plugin/ committed as a symbolic link leaves no file under plugin/aiqt/, and a link inside the plugin folder is
    # an entry at mode 120000, each exit 1 with the tag at HEAD.
    link_oid = None
    for label, gone, link, want in (
            ("79", "plugin/aiqt", "plugin/aiqt", "FP plugin aiqt: the git index holds no file under plugin/aiqt/"),
            ("80", "plugin", "plugin", "FP plugin aiqt: the git index holds no file under plugin/aiqt/"),
            ("81", "plugin/aiqt/skills", "plugin/aiqt/skills",
             "FP plugin/aiqt/skills is tracked at mode 120000, not 100644 (a symbolic link)")):
        r = fx(label)
        link_oid = _fp_fx_git(r, "hash-object", "-w", "--stdin", stdin=b"elsewhere").decode("ascii").strip()
        names = _fp_names(_fp_fx_git(r, "ls-files", "-z", "--", gone + "/"))
        _fp_fx_git(r, "update-index", "--force-remove", "-z", "--stdin", stdin=b"".join(
            n.encode("utf-8") + b"\0" for n in names))
        _fp_fx_git(r, "update-index", "--add", "--cacheinfo", "120000,{},{}".format(link_oid, link))
        _fp_fx_git(r, "-c", "commit.gpgsign=false", "commit", "-q", "--no-verify", "-m", "link")
        tag(r)
        c = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
        row("FP-" + label, catalogue_check, (r, catalogue("l" + label, c)), 1,
            "\n  FPC at the release commit: " + want + "\n")

    # FP-82: the path of --catalogue's FILE prints escaped as names are, so a newline in it cannot start a line.
    nl = str(tmp / "fp-c-nl\nPASS: x.json")
    want = "error: --catalogue {} cannot be read: {}; fail-closed\n".format(
        _fp_show(nl), _fp_show("[Errno 2] No such file or directory: " + repr(nl)))
    rc, text = _run_mode(catalogue_check, r, nl)
    expect("FP-82", rc == 2 and text == want, "must be exit 2 printing exactly {!r} (exit {}: {!r})".format(
        want, rc, text))
    # The same of a FILE that is there and is not JSON, whose message ends in the parser's own words.
    nl = str(tmp / "fp-c-nl-bad\nPASS: x.json")
    Path(nl).write_text("{not json", encoding="utf-8")
    want = "error: --catalogue {} is not JSON: ".format(_fp_show(nl))
    rc, text = _run_mode(catalogue_check, r, nl)
    expect("FP-82", rc == 2 and text.startswith(want) and text.count("\n") == 1,
           "must be exit 2 printing one line that begins {!r} (exit {}: {!r})".format(want, rc, text))

    # FP-112 and FP-113: a file renamed in the index, with diff.renames = copies in the repository config, is named by
    # both its paths: at the commit the release tag names in the exit 2 of the whole index against HEAD, and at a
    # development VERSION in the note on the paths FP compares.
    # FP-114 and FP-115: each of those two comparisons, seen through the fixture git that records every call, passes
    # --no-renames in both of its git calls. git's own default gives the same answer today, so these two rows hold the
    # option and not a behaviour.
    old, new = "plugin/aiqt/skills/aiqt/SKILL.md", "plugin/aiqt/skills/aiqt/MOVED.md"
    for label, pin, listing, tagged, want_rc, want in (
            ("FP-112", "FP-114", "--name-only", True, 2, "FP at the commit the release tag refs/tags/v1.1.1 names: the "
             "git index differs from HEAD at 2 path(s) ('{}', '{}')".format(new, old)),
            ("FP-113", "FP-115", "--name-status", False, 0, "): '{}', '{}'\n(note) FP judges the git index and HEAD "
             "only".format(new, old))):
        r = fx(label[3:], tree_version="1.1.1\n" if tagged else "1.1.1-dev\n", archives=tagged)
        if tagged:
            tag(r)
        os.rename(r / old, r / new)
        _fp_fx_git(r, "add", "-A")
        _fp_fx_git(r, "config", "diff.renames", "copies")
        shown = _fp_fx_git(r, "diff-index", "--cached", "--name-status", "-z", "-M", "HEAD")
        expect(label, shown == "R100\0{}\0{}\0".format(old, new).encode("ascii"),
               "the fixture must hold one staged rename and nothing else ({!r})".format(shown))
        row(label, folder_parity_check, (r,), want_rc, want)
        log.unlink(missing_ok=True)
        globals()["FP_GIT"] = str(prog)
        try:
            _run_mode(folder_parity_check, r)
        finally:
            globals()["FP_GIT"] = saved
        calls = [json.loads(c)[2] for c in (log.read_text(encoding="utf-8").splitlines() if log.exists() else [])]
        calls = [c for c in calls if "diff-index" in c and listing in c]
        expect(pin, ["--ita-invisible-in-index" in c for c in calls] == [False, True]
               and all("--no-renames" in c for c in calls),
               "both git diff-index {} calls must pass --no-renames (calls {})".format(listing, calls))

    # FP-116 to FP-118: --catalogue through the command line (sys.argv and main): a right FILE is exit 0 with the PASS
    # line, a wrong one is exit 1 with its finding, and a FILE that begins with a hyphen, an empty one and a missing one
    # are each exit 2 with the usage line. None of them writes: every name, mode and byte under the fixture, its git
    # index among them, is the same after the run.
    def command_line(argv, base):
        saved_argv = sys.argv
        sys.argv = ["build_plugin_release.py"] + argv
        try:
            return main(base)
        finally:
            sys.argv = saved_argv

    def on_disk(base):
        """{path: (mode, bytes, or the target of a link, or None for a folder)} of base and all under it."""
        out = {}
        for p in [base] + sorted(base.rglob("*")):
            mode = os.lstat(p).st_mode
            out[str(p)] = (mode, os.readlink(p) if stat.S_ISLNK(mode) else p.read_bytes() if stat.S_ISREG(mode) else None)
        return out
    r = fx("116")
    tag(r)
    c = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
    usage = "usage: build_plugin_release.py [--check | --self-test | --out DIR | --catalogue FILE]; fail-closed\n"
    for label, argv, want_rc, want in (
            ("FP-116", [catalogue("116", c)], 0,
             "PASS: the catalogue pins aiqt of release 1.1.1 at {}; no other entry is judged\n".format(c)),
            ("FP-117", [catalogue("117", "0" * 40)], 1, "FAIL: 1 catalogue finding(s)\n  FPC entry aiqt source is"),
            ("FP-118", ["-fp-c-116.json"], 2, usage), ("FP-118", [""], 2, usage), ("FP-118", [], 2, usage)):
        before = on_disk(r)
        row(label, command_line, (["--catalogue"] + argv, r), want_rc, want)
        after = on_disk(r)
        expect(label, ".git/index" in {os.path.relpath(p, r) for p in before} and after == before,
               "--catalogue {} must write nothing (changed: {})".format(argv, sorted(
                   os.path.relpath(p, r) for p in set(before) | set(after) if before.get(p) != after.get(p))))

    # FP-119: --check through the command line runs the folder parity leg. In each of the two states run_check alone is
    # exit 0, and --check is exit 1 by FP's own finding: a 100755 entry at a development VERSION, and at 1.1.1 one wrong
    # byte in the staged archive with a right working copy.
    r = fx("119-mode", tree_version="1.1.1-dev\n", archives=False)
    _fp_fx_git(r, "update-index", "--chmod=+x", "plugin/aiqt/LICENSE")
    row("FP-119", run_check, (r,), 0, "PASS: plugin release files hold")
    row("FP-119", command_line, (["--check"], r), 1, "FP plugin/aiqt/LICENSE is tracked at mode 100755, not 100644 (an "
        "executable file)")
    own, allow = _fx_lists([archive_rel(n, _FX_V).split("/")[-1] for n in ("aiqt", "aiqt-hooks")])
    r = fx("119-byte", extra={".aiqt/core/ownership.toml": own, "tools/check_portability.py": allow})
    good = (r / a_arc).read_bytes()
    _fp_rezip(r / a_arc, lambda n, i, d: ((i, d[:-1] + b"X") if n == "LICENSE" else (i, d)) if n is not None else [])
    (r / a_arc).write_bytes(good)
    row("FP-119", run_check, (r,), 0, "PASS: plugin release files hold (release 1.1.1)")
    row("FP-119", command_line, (["--check"], r), 1, "FP {} member LICENSE bytes differ from its file in the git "
        "index".format(a_arc))
    # FP-120: a parity leg that cannot judge (exit 2, no .gitattributes in the index) beside a run_check at exit 0 is
    # exit 2 of the whole, through check_main and through the command line.
    r = fx("120", tree_version="1.1.1-dev\n", archives=False)
    _fp_fx_git(r, "rm", "-q", "--cached", "--", ".gitattributes")
    row("FP-120", run_check, (r,), 0, "PASS: plugin release files hold")
    for fn, args in ((check_main, (r,)), (command_line, (["--check"], r))):
        row("FP-120", fn, args, 2, "error: folder parity: FP .gitattributes is not staged in the git index")

    # FP-121: an entry --catalogue judges holds only the keys of _FP_ENTRY_KEYS and, when it has a version, the release
    # version, and the catalogue has no pluginRoot key under metadata: each is the one finding of its run. An entry
    # with every accepted key passes, beside an entry of another plugin whose keys are not judged.
    r = fx("121")
    tag(r)
    at_head = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
    every = {"description": "d", "version": _FX_V, "author": {"name": "a"}, "homepage": "https://example.invalid/",
             "repository": "https://example.invalid/r", "license": "Apache-2.0", "keywords": ["k"], "category": "c",
             "tags": ["t"]}
    for label, keys, metadata, want_rc, want in (
            ("version", {"version": "1.1.2"}, {}, 1, "FAIL: 1 catalogue finding(s)\n  FPC entry aiqt has version "
             "'1.1.2', not the release version 1.1.1\n"),
            ("hooks", {"hooks": {}}, {}, 1, "FAIL: 1 catalogue finding(s)\n  FPC entry aiqt has the key hooks, which "
             "is not one of name, source, description, version, author, homepage, repository, license, keywords, "
             "category, tags\n"),
            ("root", {}, {"pluginRoot": "./plugin"}, 1, "FAIL: 1 catalogue finding(s)\n  FPC the catalogue has the key "
             "pluginRoot under metadata\n"),
            ("every", every, {"description": "d"}, 0, "PASS: the catalogue pins aiqt of release 1.1.1")):
        p = Path(catalogue("121-" + label, at_head, extra=[{"name": "other", "hooks": {}, "version": "9.9.9"}]))
        body = json.loads(p.read_text(encoding="utf-8"))
        body["plugins"][0].update(keys)
        body["metadata"] = metadata
        p.write_text(json.dumps(body), encoding="utf-8")
        row("FP-121", catalogue_check, (r, str(p)), want_rc, want)
    # The key and version rules hold for the hooks plugin's entry beside a right skill entry too, and a null version is
    # a version that is not the release's.
    for label, name, keys, want in (
            ("hooks-key", "aiqt-hooks", {"hooks": {}}, "the key hooks, which is not one of name, source, description,"),
            ("hooks-version", "aiqt-hooks", {"version": "1.1.2"}, "version '1.1.2', not the release version 1.1.1\n"),
            ("null-version", "aiqt", {"version": None}, "version None, not the release version 1.1.1\n")):
        entries = [{"name": n, "source": {"source": "git-subdir", "url": CATALOGUE_REPO_URL, "path": "plugin/" + n,
                                          "sha": at_head}} for n in ("aiqt", "aiqt-hooks")]
        next(e for e in entries if e["name"] == name).update(keys)
        p = tmp / "fp-c-121-{}.json".format(label)
        p.write_text(json.dumps({"name": "plugins", "plugins": entries}), encoding="utf-8")
        row("FP-121", catalogue_check, (r, str(p)), 1, "FAIL: 1 catalogue finding(s)\n  FPC entry {} has {}".format(
            name, want))

    # FP-122: a path git prints keeps its own bytes. A non-empty info/attributes in a git directory outside the folder
    # is exit 2 by its own text, under a plain name and under one that holds the byte FF (it sets the eol the committed
    # file leaves out, so a run that misses it passes); and a repository root whose name ends in a newline or holds that
    # byte is still the work tree's top level.
    for label, name in (("122-git-plain", b"fp-122-git"), ("122-git-ff", b"fp-122-git-\xff"),
                        ("122-top-newline", b"fp-122-top\n"), ("122-top-ff", b"fp-122-top-\xff")):
        r = fx(label, attributes="* text\n" if "git" in label else "* text eol=lf\n")
        moved = Path(os.fsdecode(os.path.join(os.fsencode(tmp), name)))
        try:
            os.rename(r / ".git" if "git" in label else r, moved)
        except OSError as exc:
            _SELF_TEST_NOT_RUN.append("fp-{} (this file system refuses the name {!r}: {})".format(
                label, name, exc.strerror))
            continue
        if "git" in label:
            (moved / "info").mkdir()
            (moved / "info/attributes").write_text("* eol=lf\n", encoding="utf-8")
            (r / ".git").write_bytes(b"gitdir: " + os.fsencode(moved) + b"\n")
            row("FP-122", folder_parity_check, (r,), 2, "FP {}/info/attributes is present and not an empty file".format(
                _fp_show(moved)))
        else:
            row("FP-122", folder_parity_check, (moved,), 0, "each archive equals its folder in the index")

    # FP-123: a release tag that is present as a loose ref and cannot be read is exit 2 in both modes, with words that
    # say so and never that it does not exist. git for-each-ref leaves each of these out and still exits 0.
    # FP-124: the forms a packed ref takes. A tag object with its peeled line passes; the null id and a missing object
    # name no commit; and a line git cannot parse ends the first git call that reads the refs.
    missing_tag = "the release tag refs/tags/v1.1.1 "
    unread_tag = missing_tag + "is present and cannot be read"
    no_commit = (missing_tag + "names no commit", missing_tag + "does not resolve to a commit")
    bad_line = ("FP git rev-parse failed (exit 128): fatal: unexpected line in .git/packed-refs",
                "FP git rev-parse failed (exit 128): fatal: unterminated line in .git/packed-refs")
    for number, label, text, want_rc, want in (
            ("FP-123", "empty", "", 2, unread_tag),
            ("FP-123", "garbage", "garbage\n", 2, unread_tag),
            ("FP-123", "symref", "ref: refs/tags/none\n", 2, unread_tag),
            ("FP-123", "null", "0" * 40 + "\n", 2, unread_tag),
            ("FP-124", "good", "{tag} refs/tags/v1.1.1\n^{head}\n", 0, ("each archive equals its folder in the index",
                                                                       "PASS: the catalogue pins aiqt of release")),
            ("FP-124", "null", "0" * 40 + " refs/tags/v1.1.1\n", 2, no_commit),
            ("FP-124", "missing", "1" * 40 + " refs/tags/v1.1.1\n", 2, no_commit),
            ("FP-124", "garbage", "garbage refs/tags/v1.1.1\n", 2, bad_line),
            ("FP-124", "short", "11111111 refs/tags/v1.1.1\n", 2, bad_line),
            ("FP-124", "unended", "{head} refs/tags/v1.1.1", 2, bad_line)):
        r = fx("{}-{}".format(number[3:], label))
        at_head = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
        tag(r)
        tag_oid = _fp_fx_git(r, "rev-parse", "refs/tags/v" + _FX_V).decode("ascii").strip()
        ref = r / ".git/refs/tags" / ("v" + _FX_V)
        ref.unlink()
        if number == "FP-123":
            ref.write_text(text, encoding="ascii")
        else:
            (r / ".git/packed-refs").write_text("# pack-refs with: peeled fully-peeled sorted \n" + text.format(
                tag=tag_oid, head=at_head), encoding="ascii")
        for fn, args in ((folder_parity_check, (r,)), (catalogue_check, (r, catalogue(number[3:] + label, at_head)))):
            row(number, fn, args, want_rc, want)
            expect(number, "does not exist" not in _run_mode(fn, *args)[1],
                   "a tag that is present ({}) must never be said not to exist".format(label))

    # FP-125: the caller's GIT_ variables do not reach git: with GIT_DIR naming no repository the run is the same.
    r = fx("125", tree_version="1.1.1-dev\n", archives=False)
    saved_git_dir = os.environ.get("GIT_DIR")
    os.environ["GIT_DIR"] = str(tmp / "fp-125-no-such-git-dir")
    try:
        row("FP-125", folder_parity_check, (r,), 0, "development state: folders in the index only")
    finally:
        if saved_git_dir is None:
            del os.environ["GIT_DIR"]
        else:
            os.environ["GIT_DIR"] = saved_git_dir
    # FP-126: the repository's own graft file is not opened: here it is a FIFO with no writer, at which a git that opens
    # it waits until its bound (lowered for this row).
    r = fx("126", tree_version="1.1.1-dev\n", archives=False)
    (r / ".git/info").mkdir()
    os.mkfifo(r / ".git/info/grafts")
    saved_timeout = globals()["FP_GIT_TIMEOUT"]
    globals()["FP_GIT_TIMEOUT"] = 10
    try:
        row("FP-126", folder_parity_check, (r,), 0, "development state: folders in the index only")
    finally:
        globals()["FP_GIT_TIMEOUT"] = saved_timeout
    # FP-127: a release tag that names another commit than HEAD changes nothing: a staged change passes, as untagged.
    r = fx("127")
    tag(r)
    (r / "README.md").write_text("later\n", encoding="utf-8")
    _fp_fx_commit(r)
    (r / "README.md").write_text("staged\n", encoding="utf-8")
    _fp_fx_stage(r, "README.md")
    row("FP-127", folder_parity_check, (r,), 0, "each archive equals its folder in the index")
    # FP-128: a .gitattributes in a folder above a plugin root is among the paths FP compares with HEAD.
    r = staged_attributes("128", "plugin/.gitattributes", "aiqt/LICENSE text\n", tree_version="1.1.1-dev\n",
                          archives=False)
    row("FP-128", folder_parity_check, (r,), 0, "): 'plugin/.gitattributes'\n")
    # FP-129: of eleven staged paths a note names ten and counts the rest.
    r = fx("129", tree_version="1.1.1-dev\n", archives=False)
    for i in range(11):
        (r / "plugin/aiqt/skills/aiqt/n{:02}.md".format(i)).write_text("x\n", encoding="utf-8")
    _fp_fx_git(r, "add", "-A")
    row("FP-129", folder_parity_check, (r,), 0, "'plugin/aiqt/skills/aiqt/n09.md' and 1 more\n")
    # FP-130: each judged entry must have the exact source: another source kind, and a wrong sha of the hooks plugin
    # beside a right skill entry, are each the one finding of their run.
    r = fx("130")
    tag(r)
    at_head = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
    for label, name, key, value in (("kind", "aiqt", "source", "github"), ("hooks", "aiqt-hooks", "sha", "0" * 40)):
        entries = [{"name": n, "source": {"source": "git-subdir", "url": CATALOGUE_REPO_URL, "path": "plugin/" + n,
                                          "sha": at_head}} for n in ("aiqt", "aiqt-hooks")]
        next(e for e in entries if e["name"] == name)["source"][key] = value
        p = tmp / "fp-c-130-{}.json".format(label)
        p.write_text(json.dumps({"name": "plugins", "plugins": entries}), encoding="utf-8")
        row("FP-130", catalogue_check, (r, str(p)), 1, "FAIL: 1 catalogue finding(s)\n  FPC entry {} source is {{".format(
            name))
    # FP-131: an empty info/attributes changes no answer of check-attr and is accepted.
    r = fx("131", tree_version="1.1.1-dev\n", archives=False)
    (r / ".git/info").mkdir()
    (r / ".git/info/attributes").write_bytes(b"")
    row("FP-131", folder_parity_check, (r,), 0, "development state: folders in the index only")
    # FP-132: a .gitattributes above a plugin root that the index holds as a symbolic link is a finding.
    r = fx("132", tree_version="1.1.1-dev\n", archives=False)
    os.symlink("elsewhere", r / "plugin/.gitattributes")
    _fp_fx_stage(r, "plugin/.gitattributes")
    row("FP-132", folder_parity_check, (r,), 1, "FAIL: 1 folder parity finding(s)\n  FP plugin/.gitattributes is a "
        "symbolic link\n")
    # FP-133: a bare VERSION below PACKAGING_FIRST_VERSION is judged as a development VERSION is, though a tag of that
    # version names HEAD: FP compares no archive, and --catalogue does not run.
    r = fx("133", tree_version="1.0.5\n", archives=False)
    _fp_fx_git(r, "update-ref", "refs/tags/v1.0.5", "HEAD")
    at_head = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
    row("FP-133", folder_parity_check, (r,), 0, "development state: folders in the index only; no archive compared")
    row("FP-133", catalogue_check, (r, catalogue("133", at_head)), 2,
        "error: --catalogue runs at a bare X.Y.Z VERSION at or above 1.1.1 only")
    # FP-134: a FILE that repeats a key is exit 2, also where the last value, which json.loads keeps, is the right one.
    r = fx("134")
    tag(r)
    at_head = _fp_fx_git(r, "rev-parse", "HEAD").decode("ascii").strip()
    p = Path(catalogue("134", at_head))
    p.write_text(p.read_text(encoding="utf-8").replace('"sha": ', '"sha": "0", "sha": '), encoding="utf-8")
    row("FP-134", catalogue_check, (r, str(p)), 2, "fp-c-134.json is not JSON: JSON object repeats the key 'sha'")


def _self_test_d(tmp, expect):
    """Split plan component D acceptance rows. Each row named "changed" failed before the fix it names; the rows
    named "coverage" held there."""

    def check(label, rc, text, want_rc, want):
        expect("D1", rc == want_rc and want in text, "{}: must be exit {} naming {!r} (exit {}: {!r})".format(
            label, want_rc, want, rc, text[-300:]))

    # D1, changed: one changed byte in an earlier retained archive passed --check (exit 0). run_check
    # read every recorded archive beneath the handles but discarded the bytes, and hashed only the archives of the
    # release the hosted marketplace names. Now each recorded archive on disk is hashed against its recorded digest
    # (retained_digest_problems). coverage: the intact tree passes. Both a development tree (1.1.3-dev) and the
    # release state of 1.1.2 are judged; the changed archive is 1.1.1's, an earlier retained one in both.
    old = "site/downloads/" + archive_name("aiqt", _FX_V)
    for state, tree_version in (("development", "1.1.3-dev\n"), ("release 1.1.2", "1.1.2\n")):
        for tamper in (False, True):
            r = _two_release_tree(tmp / "d1-{}-{}".format(state.replace(" ", "-"), int(tamper)))
            if r is None:
                expect("D1", False, "the two-release fixture ({}) could not be built".format(state))
                continue
            (r / "VERSION").write_text(tree_version, encoding="utf-8")
            if tamper:
                raw = bytearray((r / old).read_bytes())
                raw[len(raw) // 2] ^= 0x01
                (r / old).write_bytes(bytes(raw))
            rc, text = _run_mode(run_check, r)
            if tamper:
                check("--check in the {} state, one changed byte in the retained {}".format(state, old), rc, text, 1,
                      "T11 {} is recorded by release {} as sha256:".format(old, _FX_V))
            else:
                check("--check in the {} state, the intact retained archives (coverage)".format(state), rc, text, 0,
                      "PASS")

    # D2, changed: a self-test whose only shortfall was a NOT RUN row (a mode-000 fixture this user
    # can still read) printed the row and returned 0. coverage: no failure and no NOT RUN row is exit 0, and a
    # failure alone is exit 1.
    for failures, not_run, want_rc in (([], ["d2-probe (a fixture this user can still read)"], 1), ([], [], 0),
                                       (["x"], [], 1)):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = _self_test_verdict(list(failures), list(not_run))
        expect("D2", rc == want_rc, "the self-test verdict for {} failure(s) and {} NOT RUN row(s) must be exit {} "
               "(got {}: {!r})".format(len(failures), len(not_run), want_rc, rc, out.getvalue()[-200:]))
    # D2 also judges the exit self_test_main itself returns (changed: red with self_test_main deciding its exit
    # without _SELF_TEST_NOT_RUN, which still passed the helper rows above): a case set that records only a NOT RUN
    # row must make it exit 1 naming the row and never print SELF-TEST PASS. coverage: a case set that records
    # nothing is exit 0 with SELF-TEST PASS. The outer run's own NOT RUN rows are put back afterwards.
    saved_not_run = list(_SELF_TEST_NOT_RUN)
    try:
        for label, cases, want_rc in (
                ("a NOT RUN row only",
                 lambda _t, _e, _g: _SELF_TEST_NOT_RUN.append("d2-inner-probe (a fixture this user can still read)"),
                 1),
                ("no row at all (coverage)", lambda _t, _e, _g: None, 0)):
            inner = tmp / "d2-inner-{}".format(want_rc)

            def make_inner(prefix, inner=inner):
                inner.mkdir()
                return str(inner)
            rc, out_text, err_text = _captured(self_test_main, make_inner, cases)
            text = out_text + err_text
            if want_rc:
                ok = rc == 1 and "d2-inner-probe" in text and "SELF-TEST PASS" not in text
            else:
                ok = rc == 0 and "SELF-TEST PASS" in text
            expect("D2", ok, "self_test_main with {} must be exit {} (got {}: {!r})".format(
                label, want_rc, rc, text[-300:]))
    finally:
        _SELF_TEST_NOT_RUN[:] = saved_not_run

    # D3, changed (red with each read below unbounded, fh.read() or no fstat bound): the reads this tool makes through
    # its own handles took a file of any size, while _read_confined refuses one larger than MAX_READ_BYTES. Now each
    # holds to that bound. The bound is lowered to 64 bytes for these rows only (D's MAX_READ_BYTES; A's own bound is
    # not changed). coverage: a file of exactly the bound is read, and each call returns what that file holds.
    bound = 64
    saved_bound = globals()["MAX_READ_BYTES"]

    def json_of(size):
        return ('{"a": "' + "x" * (size - 10) + '"}\n').encode("ascii")

    def toml_of(size):
        head = '[bridge]\nplugins = ["b"]\n[plugin]\nname = "e"\n#'
        return (head + "x" * (size - len(head) - 1) + "\n").encode("ascii")

    def call_catalog(r, size):
        (r / "site").mkdir(exist_ok=True)
        (r / "site/marketplace.json").write_bytes(json_of(size))
        return read_catalog_bytes(r)

    def call_working(r, size):
        (r / "plugin/p/.claude-plugin").mkdir(parents=True, exist_ok=True)
        (r / "plugin/p/.claude-plugin/plugin.json").write_bytes(json_of(size))
        return working_manifest(r, "plugin/p")

    def call_members(r, size):
        (r / "plugin/m/.claude-plugin").mkdir(parents=True, exist_ok=True)
        (r / "plugin/m/.claude-plugin/plugin.json").write_bytes(b"{}\n")
        (r / "plugin/m/f.txt").write_bytes(b"x" * size)
        return collect_members(r, "plugin/m", ((), ("plugin/m/",)))

    def call_existing(r, size):
        (r / "e").mkdir(exist_ok=True)
        (r / "e/f.bin").write_bytes(b"x" * size)
        dfd = os.open(str(r / "e"), os.O_RDONLY | _O_DIRECTORY)
        try:
            return _existing_bytes(dfd, "f.bin", "e/f.bin")
        finally:
            os.close(dfd)

    def call_bridge(r, size):
        (r / ".aiqt/core/hooks").mkdir(parents=True, exist_ok=True)
        (r / ".aiqt/core/hooks/manifest.toml").write_bytes(toml_of(size))
        return bridge_declaration(r)

    globals()["MAX_READ_BYTES"] = bound
    try:
        # Each read at exactly the bound must return what the file holds, not only raise nothing.
        for label, fn, holds in (
                ("read_catalog_bytes (site/marketplace.json)", call_catalog, lambda got: got == json_of(bound)),
                ("working_manifest (a plugin.json)", call_working, lambda got: got == {"a": "x" * (bound - 10)}),
                ("collect_members (a plugin member)", call_members,
                 lambda got: isinstance(got, dict) and b"x" * bound in got.values()),
                ("_existing_bytes (a write-set file's earlier bytes)", call_existing, lambda got: got == b"x" * bound),
                ("bridge_declaration (the hooks manifest)", call_bridge,
                 lambda got: tuple(got[0]) == ("b",) and got[1] == "e")):
            r = _fx_tree(tmp / "d3-{}".format(fn.__name__), tree_version="1.1.1-dev\n")
            try:
                got = fn(r, bound)
                fit = None if holds(got) else "returned {!r}, not the file's content".format(got)
            except (BuildError, OSError) as exc:
                fit = str(exc)
            expect("D3", fit is None, "{}: a file of exactly the bound must be read (got {!r})".format(label, fit))
            try:
                fn(r, bound + 1)
                over = None
            except (BuildError, OSError) as exc:
                over = str(exc)
            expect("D3", over is not None and "larger than {} bytes".format(bound) in over,
                   "{}: a file one byte over the bound must be refused naming the bound (got {!r})".format(label, over))
    finally:
        globals()["MAX_READ_BYTES"] = saved_bound

    # D4, changed (red with the rules compared as sets): the alias block's rules are compared as sorted lists, so a
    # repeated rule is an extra rule, as the module docstring and the residue state. coverage: the same rules in
    # another order pass.
    want_rules = ["/downloads/{} /downloads/{} 302".format(latest_name(p), archive_name(p, _FX_V))
                  for p in ("aiqt", "aiqt-hooks")]
    for label, rules, want_n in (("the rules in another order (coverage)", list(reversed(want_rules)), 0),
                                 ("a repeated rule", want_rules + want_rules[:1], 1)):
        block = "\n".join(["/a /b 301", REDIRECT_BEGIN] + rules + [REDIRECT_END, ""])
        got = redirect_block_problems(block, ["aiqt", "aiqt-hooks"], _FX_V)
        expect("D4", len(got) == want_n, "the alias block with {} must give {} finding(s) (got {!r})".format(
            label, want_n, got))

    # D5, changed (red with the hosted marketplace's archives read again for their digests, on the development
    # tree; red with VERSION's archives read again for the build comparison, on the release tree): --check reads
    # each archive under site/downloads once, hashing it as it is read and keeping only its digest, and both
    # comparisons reuse the digest, so at most one archive read from site/downloads is held at a time (the release
    # state's in-memory build of VERSION's archives aside). coverage: the intact development tree after two cuts,
    # and the intact release tree, still pass, and each reads every archive its fixture holds (red with one archive
    # left unread).
    for label, r, versions in (("two-release development", _two_release_tree(tmp / "d5"), (_FX_V, "1.1.2")),
                               ("release-state", _released_tree(tmp / "d5-release"), (_FX_V,))):
        if r is None:
            expect("D5", False, "the {} fixture could not be built".format(label))
            continue
        reads = {}
        real_read = globals()["read_release_file"]

        def counting_read(root, rel):
            if rel.startswith("/".join(DOWNLOADS_PARTS) + "/") and rel.endswith(".zip"):
                reads[rel] = reads.get(rel, 0) + 1
            return real_read(root, rel)
        globals()["read_release_file"] = counting_read
        try:
            rc, text = _run_mode(run_check, r)
        finally:
            globals()["read_release_file"] = real_read
        twice = sorted(rel for rel, n in reads.items() if n != 1)
        want = sorted(archive_rel(p, ver) for ver in versions for p in ("aiqt", "aiqt-hooks"))
        expect("D5", rc == 0 and sorted(reads) == want and not twice,
               "--check on the intact {} tree must pass reading each of its archives once (exit {}, read {}, want {}, "
               "read more than once: {}; {!r})".format(label, rc, sorted(reads), want, twice, text[-200:]))
    # coverage: the release-state build comparison still names an archive that differs from the build.
    r = _released_tree(tmp / "d5-release-stale")
    if r is None:
        expect("D5", False, "the release-state fixture for the stale archive could not be built")
    else:
        stale = r / "site/downloads" / archive_name("aiqt", _FX_V)
        stale.write_bytes(stale.read_bytes() + b"\0")
        rc, text = _run_mode(run_check, r)
        want = "{} is out of date with the build".format(archive_rel("aiqt", _FX_V))
        expect("D5", rc == 1 and want in text, "a changed {} in the release state must be the finding {!r} (exit {}; "
               "{!r})".format(archive_rel("aiqt", _FX_V), want, rc, text[-300:]))

    # D6, changed (red without the matching check in bridge_declaration): a [plugin] name or a bridge plugin name
    # starting with a reserved prefix, and a digit-leading bridge plugin name, each gave a bridge declaration, while
    # gen_hooks refuses all three. Now each is exit 2 naming why. coverage: the fixture's own names pass.
    hooks_rel = "/".join(HOOKS_MANIFEST_PARTS)
    r = _fx_bridge_tree(tmp / "d6-coverage", tree_version="1.1.1-dev\n")
    got = _run_mode(bridge_declaration, r)
    expect("D6", isinstance(got[0], tuple) and got[0][1] == "aiqt-enforcement",
           "the fixture's bridge declaration must be read (got {!r})".format(got))
    for label, kwargs, want in (
            ("reserved-plugin-name", {"plugin_table": '\n[plugin]\nname = "claude-enf"\n'},
             hooks_rel + ": [plugin] name 'claude-enf' must not start with 'claude-'"),
            ("reserved-bridge-name", {"bridge": '[bridge]\nplugins = ["anthropic-br"]\n'},
             hooks_rel + ": [bridge] plugins entry name 'anthropic-br' must not start with 'anthropic-'"),
            ("digit-bridge-name", {"bridge": '[bridge]\nplugins = ["9br"]\n'},
             hooks_rel + ": [bridge] plugins entry '9br' must match ^[a-z][a-z0-9-]*$")):
        r = _fx_bridge_tree(tmp / ("d6-" + label), tree_version="1.1.1-dev\n", **kwargs)
        rc, _out, err = _captured(run_check, r)
        expect("D6", rc == 2 and want in err, "{}: --check must be exit 2 naming {!r} (exit {}: {!r})".format(
            label, want, rc, err[-300:]))
    # RESERVED_NAME_PREFIXES is gen_hooks' own tuple (read statically, never imported here).
    gen_prefixes = None
    gh_src = (Path(__file__).resolve().parent / "gen_hooks.py").read_text(encoding="utf-8")
    for node in ast.parse(gh_src).body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id == "RESERVED_NAME_PREFIXES"):
            gen_prefixes = ast.literal_eval(node.value)
    expect("D6", gen_prefixes == RESERVED_NAME_PREFIXES, "RESERVED_NAME_PREFIXES {} must equal gen_hooks' {}".format(
        RESERVED_NAME_PREFIXES, gen_prefixes))

    # D7, changed (red with the newest release's names taken from today's repository marketplace after that release
    # recorded its archives): once development reopens after a recorded cut, a plugin added to the repository
    # marketplace had an archive name at the recorded version admitted, which lifecycle_problems calls an orphan.
    # coverage: the recorded archives and SHA256SUMS stay admitted.
    r = _released_tree(tmp / "d7")
    if r is None:
        expect("D7", False, "the release-state fixture could not be built")
    else:
        releases = load_releases(r)
        grown = {"plugins": list(load_repo_marketplace(r)["plugins"]) + [
            {"name": "aiqt-extra", "source": "./plugin/aiqt-extra", "description": "d", "version": _FX_V}]}
        admitted = release_downloads(releases, grown)
        names = {archive_name(p, _FX_V) for p in ("aiqt", "aiqt-hooks")}
        orphan = lifecycle_problems(names | {archive_name("aiqt-extra", _FX_V)}, recorded_archives(releases), None,
                                    ["aiqt", "aiqt-hooks", "aiqt-extra"])
        expect("D7", admitted == names | {SUMS_PARTS[-1]} and len(orphan) == 1,
               "after the recorded {} cut, an added plugin's archive must not be admitted (admits {}; the builder: "
               "{})".format(_FX_V, sorted(admitted), orphan))

    # D8, changed (red with read_catalog_bytes classifying the entry by a path lstat): site/ swapped for a link to a
    # directory without marketplace.json after _open_dir opened it made the path lstat raise FileNotFoundError, so
    # the hosted marketplace read as absent (None) and --check skipped its checks. Now the entry is classified beneath
    # the site/ handle, so the bytes of the directory that was opened are read. coverage: the unswapped read.
    r = _fx_tree(tmp / "d8", tree_version="1.1.1-dev\n")
    (r / "site/marketplace.json").write_bytes(b'{"d8": 1}\n')
    expect("D8", read_catalog_bytes(r) == b'{"d8": 1}\n', "the unswapped hosted marketplace must be read")
    real_open_dir = globals()["_open_dir"]

    def swapping_open_dir(root, parts):
        fd = real_open_dir(root, parts)
        os.rename(root / "site", root / "d8-site-opened")
        (root / "d8-site-empty").mkdir()
        os.symlink("d8-site-empty", root / "site")
        return fd
    globals()["_open_dir"] = swapping_open_dir
    try:
        got = read_catalog_bytes(r)
    except BuildError as exc:
        got = "BuildError: {}".format(exc)
    finally:
        globals()["_open_dir"] = real_open_dir
    expect("D8", got == b'{"d8": 1}\n', "site/ swapped for a link after the open must not make the hosted "
           "marketplace read as absent or through the link (got {!r})".format(got))

    # D9, changed (red with render_redirects replacing the generated block where it stood): the skill's latest alias,
    # which RELEASING.md step 3 has the maintainer set by hand above the generated block, passes --check there; set
    # after the block it fails --check in the release state (exit 1, site/_redirects out of date with the render),
    # because the render moves the block to the end of the file.
    skill_line = "/downloads/{} /downloads/{} 302".format(SKILL_LATEST_NAME, skill_archive_name(_FX_V))
    r = _released_tree(tmp / "d9")
    if r is None:
        expect("D9", False, "the release-state fixture could not be built")
    else:
        text = (r / "site/_redirects").read_text(encoding="utf-8")
        at = text.index(REDIRECT_BEGIN)
        for label, body, want_rc in (("above the generated block", text[:at] + skill_line + "\n" + text[at:], 0),
                                     ("after the generated block", text + skill_line + "\n", 1)):
            (r / "site/_redirects").write_text(body, encoding="utf-8")
            rc, out_text, err_text = _captured(run_check, r)
            expect("D9", rc == want_rc and (want_rc == 0 or "site/_redirects is out of date with the render" in
                                            out_text + err_text),
                   "the skill latest alias {} must give --check exit {} (exit {}: {!r})".format(
                       label, want_rc, rc, (out_text + err_text)[-300:]))

    # D10, coverage (release_downloads unchanged; red with either builder finding below dropped, or with the names
    # no longer differing as release_downloads' docstring says, which must then change with the rule): the two
    # transient states where release_downloads, which is not given VERSION, differs from what run_write leaves,
    # each failing the builder's own --check. (a) The freeze with a partial record of VERSION's plugin archives:
    # run_write wrote both archives, only the recorded one and SHA256SUMS are admitted, and --check is exit 1
    # naming the incomplete record. (b) VERSION still N-dev after the fold made N the newest [[release]]: run_write
    # writes nothing, N's archives are admitted, and --check is exit 1 naming each one on disk an orphan.
    names = [archive_name("aiqt", _FX_V), archive_name("aiqt-hooks", _FX_V)]
    dl = "site/downloads"
    r = _fx_tree(tmp / "d10-partial", listed=names, records=[("1.0.5", None), (_FX_V, None)])
    wrote = _quiet(run_write, r)
    part = {names[0]: sha256_hex((r / dl / names[0]).read_bytes())} if (r / dl / names[0]).is_file() else {}
    (r / "changelog.toml").write_text(_fx_changelog([("1.0.5", None), (_FX_V, part)]), encoding="utf-8")
    wrote2 = _quiet(run_write, r)
    listed = sorted(os.listdir(r / dl)) if (r / dl).is_dir() else []
    admitted = release_downloads(load_releases(r), load_repo_marketplace(r))
    rc, out_text, err_text = _captured(run_check, r)
    expect("D10", wrote == wrote2 == 0 and listed == sorted(names) and admitted == {names[0], SUMS_PARTS[-1]}
           and rc == 1 and "release {} records a plugin archive but not one for every plugin".format(_FX_V) in out_text,
           "(a) the partial record: run_write exits 0 and 0 writing {}, admits {{{}, SHA256SUMS}}, --check exit 1 "
           "naming the incomplete record (wrote {}, {}; listed {}; admits {}; exit {}: {!r})".format(
               names, names[0], wrote, wrote2, listed, sorted(admitted), rc, (out_text + err_text)[-300:]))
    r = _fx_tree(tmp / "d10-fold", tree_version=_FX_V + "-dev\n", listed=names,
                 records=[("1.0.5", None), (_FX_V, None)])
    wrote = _quiet(run_write, r)
    listed = sorted(os.listdir(r / dl)) if (r / dl).is_dir() else []
    admitted = release_downloads(load_releases(r), load_repo_marketplace(r))
    (r / dl).mkdir(parents=True, exist_ok=True)
    for n in names:
        (r / dl / n).write_bytes(b"d10\n")
    rc, out_text, err_text = _captured(run_check, r)
    expect("D10", wrote == 0 and listed == [] and admitted == set(names) and rc == 1
           and all("T11 site/downloads/{} is an orphan".format(n) in out_text for n in names),
           "(b) VERSION {}-dev after the fold: run_write writes nothing, admits {}, --check exit 1 naming each archive "
           "an orphan (wrote {}; listed {}; admits {}; exit {}: {!r})".format(
               _FX_V, names, wrote, listed, sorted(admitted), rc, (out_text + err_text)[-300:]))

    # D11, changed (red with size_problem dropped from build_archives and write_set): each member was held to
    # MAX_READ_BYTES but the archive combining them was not, so the first default run wrote an archive that --check
    # (_read_confined) and the second default run (_existing_bytes) then refused to read, both exit 2. Rows (a) and
    # (b) use the real bound, which equals the bound of A's _read_confined. (a) coverage: an archive of exactly the
    # bound is written, passes --check and is kept by a second run; changed: one byte more is exit 2 naming the bound,
    # with no archive written. (b) changed (red without the check in build_archives, exit 1 "missing from the
    # build"): --check on a tree with no archive on disk is exit 2 naming the bound. (c) changed (red without the
    # check in write_set): with D's bound lowered to 64 bytes for this row only, write_set refuses a 65-byte file
    # before making its directory; coverage: a 64-byte file is written.
    names = [archive_name("aiqt", _FX_V), archive_name("aiqt-hooks", _FX_V)]
    over_text = "larger than {} bytes (MAX_READ_BYTES)".format(MAX_READ_BYTES)
    for label, extra in (("exactly the bound (coverage)", 0), ("one byte over the bound", 1)):
        r = _fx_tree(tmp / "d11-{}".format(extra), listed=names)
        big = r / "plugin/aiqt/skills/aiqt/d11.bin"
        big.write_bytes(b"")
        overhead = len(build_archive(r, "plugin/aiqt", gensrc_coverage(r)))
        big.write_bytes(b"x" * (MAX_READ_BYTES - overhead + extra))
        arc = r / "site/downloads" / names[0]
        rc, out_text, err_text = _captured(run_write, r)
        size = arc.stat().st_size if arc.is_file() else None
        if not extra:
            checked = _quiet(run_check, r)
            wrote2 = _quiet(run_write, r)
            expect("D11", rc == 0 and size == MAX_READ_BYTES and checked == 0 and wrote2 == 0,
                   "(a) an archive of {}: the default run, --check and a second run must each exit 0 (got {}, archive "
                   "{} bytes, {}, {})".format(label, rc, size, checked, wrote2))
        else:
            expect("D11", rc == 2 and over_text in err_text and size is None,
                   "(a) an archive {}: the default run must be exit 2 naming the bound, writing no archive (exit {}, "
                   "archive {} bytes: {!r})".format(label, rc, size, (out_text + err_text)[-300:]))
            rc, out_text, err_text = _captured(run_check, r)
            expect("D11", rc == 2 and "the archive of plugin aiqt would be" in err_text and over_text in err_text,
                   "(b) --check with an archive {} and none on disk must be exit 2 naming the bound (exit {}: "
                   "{!r})".format(label, rc, (out_text + err_text)[-300:]))
    saved_bound = globals()["MAX_READ_BYTES"]
    globals()["MAX_READ_BYTES"] = 64
    try:
        for size, want_ok in ((64, True), (65, False)):
            base = tmp / "d11-write-set-{}".format(size)
            base.mkdir()
            try:
                write_set(base, {"sub/f.bin": b"x" * size})
                got = None
            except BuildError as exc:
                got = str(exc)
            if want_ok:
                ok = got is None and (base / "sub/f.bin").read_bytes() == b"x" * size
            else:
                ok = got is not None and "larger than 64 bytes" in got and not (base / "sub").exists()
            expect("D11", ok, "(c) write_set with a {}-byte file under a 64-byte bound must {} (got {!r})".format(
                size, "write it" if want_ok else "refuse it before making its directory", got))
    finally:
        globals()["MAX_READ_BYTES"] = saved_bound

    # D11 (d), changed (red with refuse_oversized dropped from run_out: write_set still refuses, but only after the
    # --out directory was made, so it is left behind and a corrected retry at the same path is refused as existing):
    # a repository marketplace within the bound renders a hosted marketplace above it once the archive URLs and
    # digests replace the sources, while every archive fits. The first plugin's description is padded to the larger
    # archive's size, and D's bound is set to the rendered catalog's size for this row only. coverage: at exactly
    # that bound --out writes the catalog; one byte under it, --out is exit 2 naming marketplace.json and leaves no
    # directory, for a path outside the repository and one inside it.
    r = _fx_tree(tmp / "d11-out")
    mp_file = r / ".claude-plugin/marketplace.json"
    mp = load_repo_marketplace(r)
    pad = max(len(blob) for blob in build_archives(r, mp, _FX_V).values())
    mp_obj = json.loads(mp_file.read_text(encoding="utf-8"))
    mp_obj["plugins"][0]["description"] = "x" * pad
    mp_file.write_text(json.dumps(mp_obj, indent=2) + "\n", encoding="utf-8")
    mp = load_repo_marketplace(r)
    archives = build_archives(r, mp, _FX_V)
    catalog_size = len(render_catalog(mp, _FX_V, {p: sha256_hex(b) for p, b in archives.items()}))
    fits = mp_file.stat().st_size < catalog_size and max(len(b) for b in archives.values()) < catalog_size
    saved_bound = globals()["MAX_READ_BYTES"]
    try:
        globals()["MAX_READ_BYTES"] = catalog_size
        dest = tmp / "d11-out-at-bound"
        rc, out_text, err_text = _captured(run_out, r, dest)
        written = (dest / "marketplace.json").stat().st_size if (dest / "marketplace.json").is_file() else None
        expect("D11", fits and rc == 0 and written == catalog_size,
               "(d) --out with a {}-byte hosted marketplace under a bound of exactly that size must write it (fits {}, "
               "exit {}, written {}: {!r})".format(catalog_size, fits, rc, written, (out_text + err_text)[-300:]))
        globals()["MAX_READ_BYTES"] = catalog_size - 1
        for label, dest in (("outside the repository", tmp / "d11-out-over"), ("inside it", r / "d11-out-over")):
            rc, out_text, err_text = _captured(run_out, r, dest)
            expect("D11", fits and rc == 2 and "marketplace.json would be {} bytes".format(catalog_size) in err_text
                   and not os.path.lexists(dest),
                   "(d) --out {} with a {}-byte hosted marketplace one byte over the bound must be exit 2 naming it and "
                   "leave no directory (fits {}, exit {}, directory left {}: {!r})".format(
                       label, catalog_size, fits, rc, os.path.lexists(dest), (out_text + err_text)[-300:]))
    finally:
        globals()["MAX_READ_BYTES"] = saved_bound

    # D11 (e), changed (red with the _remove_out_dir call dropped from run_out: the write set rolls its files back
    # but the --out directory it was writing into stays, empty, and the retry at the same path is refused as
    # existing): a rename failure injected at the second rename of an --out run, for a path outside the repository
    # and one inside it, is exit 2 leaving no directory, and the retry at the same path then exits 0 and writes the
    # catalog. Changed (red without the message for a directory that remains): when the failing rename also leaves
    # a file of its own in the directory, so it cannot be removed, the exit 2 message names the directory with
    # "remove it before a retry" and never says nothing written.
    r = _fx_tree(tmp / "d11-out-fail")

    def out_with_failure(dest, stray):
        calls = []

        def failing_replace(src, dst, dir_fd):
            calls.append(dst)
            if len(calls) == 2:
                if stray:
                    os.close(os.open("d11-stray", os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_CLOEXEC, 0o666,
                                     dir_fd=dir_fd))
                raise OSError("injected rename failure")
            _replace_beneath(src, dst, dir_fd)

        saved_replace = globals()["_REPLACE"]
        globals()["_REPLACE"] = failing_replace
        try:
            try:
                return _captured(run_out, r, dest) + (len(calls),)
            except Exception as exc:  # an escaped error is a failure of this row
                return "raised {}".format(type(exc).__name__), "", "", len(calls)
        finally:
            globals()["_REPLACE"] = saved_replace

    for label, dest in (("outside the repository", tmp / "d11-out-fail-dest"), ("inside it", r / "d11-out-fail")):
        rc, out_text, err_text, calls = out_with_failure(dest, False)
        left = os.path.lexists(dest)
        rc2, out2, err2 = _captured(run_out, r, dest)
        expect("D11", rc == 2 and calls == 2 and not left and rc2 == 0 and (dest / "marketplace.json").is_file(),
               "(e) --out {} with a rename failure must be exit 2 leaving no directory, and the retry at the same "
               "path must exit 0 (exit {}, renames {}, directory left {}, retry exit {}: {!r})".format(
                   label, rc, calls, left, rc2, (out_text + err_text + out2 + err2)[-400:]))
    for label, dest in (("outside the repository", tmp / "d11-out-stray-dest"), ("inside it", r / "d11-out-stray")):
        rc, out_text, err_text, calls = out_with_failure(dest, True)
        kept = sorted(os.listdir(dest)) if os.path.isdir(dest) else None
        expect("D11", rc == 2 and kept == ["d11-stray"] and "--out directory {} this run made could not be "
               "removed".format(dest) in err_text and "remove it before a retry" in err_text
               and "nothing written" not in err_text,
               "(e) --out {} whose directory cannot be removed after a write failure must be exit 2 naming it for "
               "removal, never nothing written (exit {}, left {}: {!r})".format(
                   label, rc, kept, (out_text + err_text)[-400:]))

    # D11 (e), the cleanup's parent close (P1, #378), changed (red with that close error read as the directory
    # remaining): an --out run inside the repository whose rename fails, whose cleanup rmdir then removes the
    # directory and whose close of the parent's descriptor after that rmdir fails the way close(2) documents (the
    # number released, then EIO), is exit 2 leaving no directory; its message names that close error, never says the
    # directory could not be removed or asks for its removal, and the retry at the same path exits 0.
    dest = r / "d11-out-rclose"
    held, fired = [], []
    real_open_dir, real_close, real_remove = globals()["_open_dir"], os.close, globals()["_remove_out_dir"]

    def rclose_open_dir(*args, **kwargs):
        fd = real_open_dir(*args, **kwargs)
        held.append(fd)
        return fd

    def rclose_close(fd):
        real_close(fd)
        if fd in held and not fired:
            fired.append(fd)
            raise OSError(errno.EIO, "self-test injected close failure")

    def rclose_remove(*args):
        globals()["_open_dir"], os.close = rclose_open_dir, rclose_close
        try:
            return real_remove(*args)
        finally:
            globals()["_open_dir"], os.close = real_open_dir, real_close
    globals()["_remove_out_dir"] = rclose_remove
    try:
        rc, out_text, err_text, calls = out_with_failure(dest, False)
    finally:
        globals()["_remove_out_dir"] = real_remove
    left = os.path.lexists(dest)
    rc2, out2, err2 = _captured(run_out, r, dest)
    expect("D11", rc == 2 and calls == 2 and fired and not left and "self-test injected close failure" in err_text
           and "could not be removed" not in err_text and "remove it before a retry" not in err_text
           and rc2 == 0 and (dest / "marketplace.json").is_file(),
           "(e) --out inside the repository whose cleanup removes the directory and then fails to close its parent "
           "must be exit 2 naming that close error, never the directory as left for removal, and the retry must "
           "exit 0 (exit {}, renames {}, close failed {}, directory left {}, retry exit {}: {!r})".format(
               rc, calls, bool(fired), left, rc2, (out_text + err_text + out2 + err2)[-400:]))

    # D11 (e), the parent's close (P1, #378): an --out run inside the repository whose close of the new directory's
    # parent descriptor fails the way close(2) documents (the number released, then EIO), after the exclusive mkdir
    # made the directory, is exit 2 leaving no directory, and the retry at the same path exits 0. Red when run_out
    # records that it made the directory only after that close (the close error then skips the removal).
    r = _fx_tree(tmp / "d11-out-pclose")
    dest = r / "d11-out-pclose"
    held, fired = [], []
    real_open_dir, real_close = globals()["_open_dir"], os.close

    def pclose_open_dir(*args, **kwargs):
        fd = real_open_dir(*args, **kwargs)
        if kwargs.get("create") and not held:
            held.append(fd)
        return fd

    def pclose_close(fd):
        real_close(fd)
        if held and fd == held[0] and not fired:
            fired.append(fd)
            raise OSError(errno.EIO, "self-test injected close failure")
    globals()["_open_dir"], os.close = pclose_open_dir, pclose_close
    try:
        try:
            rc, out_text, err_text = _captured(run_out, r, dest)
        except Exception as exc:  # noqa: BLE001  an escaped error is a failure of this row
            rc, out_text, err_text = "raised {}".format(type(exc).__name__), "", ""
    finally:
        globals()["_open_dir"], os.close = real_open_dir, real_close
    left = os.path.lexists(dest)
    rc2, out2, err2 = _captured(run_out, r, dest)
    expect("D11", rc == 2 and fired and not left and rc2 == 0 and (dest / "marketplace.json").is_file(),
           "(e) --out inside the repository whose parent close fails after the mkdir must be exit 2 leaving no "
           "directory, and the retry must exit 0 (exit {}, close failed {}, directory left {}, retry exit {}: "
           "{!r})".format(rc, bool(fired), left, rc2, (out_text + err_text + out2 + err2)[-400:]))

    # B6, the hooks manifest's descriptor (P1, #378): an fstat of it that fails (EIO, injected once) is BuildError
    # with the descriptor closed once even when that close fails the way close(2) documents (red by OSError when
    # the close is a raw os.close: the close error replaces the BuildError); an fstat that raises an exception other
    # than OSError closes it once, that close failing the same way, and that exception reaches the caller (red by no
    # close without the handler, and by OSError when that close is a raw os.close).
    class _HooksSentinel(BaseException):
        pass

    def hooks_fd_case(label, fstat_exc):
        r = _fx_tree(tmp / ("b6-fd-" + label), tree_version="1.1.1-dev\n")
        (r / ".aiqt/core/hooks").mkdir(parents=True, exist_ok=True)
        (r / ".aiqt/core/hooks/manifest.toml").write_bytes(b"")
        held, closes = [], []
        real_beneath, real_fstat, real_close = globals()["_open_beneath"], os.fstat, os.close

        def beneath_spy(*args, **kwargs):
            fd = real_beneath(*args, **kwargs)
            held.append(fd)
            return fd

        def fstat_spy(fd, *args, **kwargs):
            if held and fd == held[0] and not closes:
                raise fstat_exc
            return real_fstat(fd, *args, **kwargs)

        def close_spy(fd):
            real_close(fd)
            if held and fd == held[0]:
                closes.append(fd)
                raise OSError(errno.EIO, "self-test injected close failure")
        globals()["_open_beneath"], os.fstat, os.close = beneath_spy, fstat_spy, close_spy
        try:
            try:
                bridge_declaration(r)
                got = None
            except BaseException as exc:  # noqa: BLE001  every outcome is judged below
                got = exc
        finally:
            globals()["_open_beneath"], os.fstat, os.close = real_beneath, real_fstat, real_close
        return held, closes, got

    held, closes, got = hooks_fd_case("fstat-fails", OSError(errno.EIO, "self-test injected fstat failure"))
    expect("B6", len(held) == 1 and closes == held and type(got) is BuildError,
           "a hooks manifest whose fstat fails and whose close then fails must close its descriptor once and keep "
           "the BuildError (opened {}, closed {}, got {!r})".format(held, closes, got))
    sentinel = _HooksSentinel("in flight from the fstat of the hooks manifest")
    held, closes, got = hooks_fd_case("fstat-raises", sentinel)
    expect("B6", len(held) == 1 and closes == held and got is sentinel,
           "a hooks manifest whose fstat raises other than OSError and whose close then fails must close its "
           "descriptor once and let that exception through (opened {}, closed {}, got {!r})".format(held, closes, got))

    # T11, run_write's backstop: an OSError or a ValueError that reaches run_write (write_set replaced for the row
    # by one that raises it) is exit 2 naming it with fail-closed, never an uncaught traceback. Red when that
    # handler is removed.
    names = [archive_name("aiqt", _FX_V), archive_name("aiqt-hooks", _FX_V)]
    for label, raised in (("oserror", OSError(errno.EIO, "self-test injected write failure")),
                          ("valueerror", ValueError("self-test injected embedded null byte"))):
        r = _fx_tree(tmp / ("t11-backstop-" + label), listed=names)
        called = []
        real_write_set = globals()["write_set"]

        def raising_write_set(base, files, raised=raised):
            called.append(base)
            raise raised
        globals()["write_set"] = raising_write_set
        try:
            try:
                rc, out_text, err_text = _captured(run_write, r)
            except Exception as exc:  # noqa: BLE001  an escaped error is a failure of this row
                rc, out_text, err_text = "raised {}".format(type(exc).__name__), "", ""
        finally:
            globals()["write_set"] = real_write_set
        expect("T11", rc == 2 and called and str(raised) in err_text and "fail-closed" in err_text,
               "run_write reached by {} must be exit 2 naming it, fail-closed (exit {}, write_set called {}: "
               "{!r})".format(type(raised).__name__, rc, bool(called), (out_text + err_text)[-300:]))


def _parse_args(argv):
    if argv == []:
        return ("write", None)
    if argv == ["--check"]:
        return ("check", None)
    if argv == ["--self-test"]:
        return ("self-test", None)
    if len(argv) == 2 and argv[0] == "--out" and argv[1] and not argv[1].startswith("-"):
        return ("out", Path(argv[1]))
    if len(argv) == 2 and argv[0] == "--catalogue" and argv[1] and not argv[1].startswith("-"):
        return ("catalogue", argv[1])
    return None


def main(_root=None):
    """The command line. _root is a self-test seam (B12) standing for repo_root()."""
    parsed = _parse_args(sys.argv[1:])
    if parsed is None:
        print("usage: build_plugin_release.py [--check | --self-test | --out DIR | --catalogue FILE]; fail-closed",
              file=sys.stderr)
        return 2
    mode, out = parsed
    if mode == "self-test":
        return self_test_main()
    root = repo_root() if _root is None else _root
    if mode == "check":
        return check_main(root)
    if mode == "catalogue":
        return catalogue_check(root, out)
    if mode == "out":
        return run_out(root, out)
    return run_write(root)


if __name__ == "__main__":
    sys.exit(main())
