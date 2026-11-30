# Lifecycle implementation

The three short user requests in README/AGENTS.md select the `skills/fiskwise-*/SKILL.md` agent instructions; `fiskwise-workflow` handles research routing. The user never needs the technical commands below. Python's standard-library helper performs **only** repository/agent/config operations. It never installs R packages, system software or databases. An agent coordinates the separate runtime checks and specialist entry points; a successful helper command alone does not mean runtime setup is complete.

## Bootstrap and use

Read the repository and preview before applying. With an existing clone:

```sh
python3 scripts/fiskwise.py install
python3 scripts/fiskwise.py install --apply
python3 scripts/check_runtime.py
Rscript scripts/manage_r_packages.R
```

Install reuses canonical/legacy pack configs and sibling checkouts or clones missing core packs. It registers wise-writing and Fiskwise, using links with a copy fallback. `--agent` selects a documented [agent discovery profile](AGENT-SUPPORT.md); without it the helper detects configured coding agents. Shared targets are registered once; BAIT knowledge aliases remain compatible across all three historical roots. `--include BAIT`, `--include index-wise`, `--include spict-wise`, or `--include gadget-wise` registers optional packs with their dependencies. `--adopt-existing` explicitly brings all available local public packs under coordination. `--no-clone` is useful offline. Never use it to claim an existing database was created by Fiskwise.

The install preview lists every write that `--apply` makes: clones, skill and BAIT `knowledge` registrations, routing blocks, component configs (`~/.<pack>/config.json`), version-hook changes (`git config core.hooksPath .githooks`, only for a hook byte-identical to a known canonical release) and adoption of an existing BAIT database. A registration or block that the user has modified is preserved and reported in `history[].preserved`; it does not abort the rest of install or repair. Clones and fetches run without credential prompts (`GIT_TERMINAL_PROMPT=0`) and time out after 10 minutes. On Windows, call the helpers with `py -3` when `python3` is not on the path.

## Component visibility

A `packages.json` entry may set `visibility`: `public` (the default when absent) or `internal`. An internal component lives in a restricted repository, such as IMR GitLab, and is opt-in: install never selects it by default or through `--adopt-existing`; only an explicit user request, passed as `--include NAME`, does. Before cloning, the helper runs `git ls-remote` on its repository without prompting for credentials. Without access it reports `NAME is IMR-internal and requires IMR GitLab access`, skips the component (and anything depending on it) and continues the rest of the install without error. Update skips an installed internal component whose checkout is absent without reporting it. The website shows an internal component only as a minimal "IMR internal" card with one link to its repository; installation and usage instructions live in that repository's README. Never put internal details (server or host names, accounts, project numbers, paths) in this public repository.

On systems without Python, an agent can use native filesystem tools: clone/reuse the core repositories; enumerate their inventory `skill_roots`; skip forwarding metadata; back up an existing exact skill registration; link/copy only canonical directories to the active host’s documented discovery directory in [AGENT-SUPPORT.md](AGENT-SUPPORT.md). Preserve unrelated files. Record the same schema below with fingerprints and backups before registering; append only the managed marker block, preserving other instructions. If the agent cannot implement fingerprints/atomic registry writes reliably, install core skill files with explicit adoption and defer lifecycle automation until Python is available. Missing R never prevents skill bootstrap. Windows uses directory copies when symlinks are unavailable.

## Registry and consent

`~/.fiskwise/config.json` schema version 1 stores:

- `components`: path, created/adopted origin, version/date/revision, optional `pinned` flag.
- `registrations`: exact path, owner, kind, created/adopted origin, prior fingerprint and backup, source, installed fingerprint. Links are fingerprinted by their target; copies by file contents.
- `consent.r_packages`: null/false/true, with time recorded. `consent allow` requires explicit user permission; `consent revoke` withdraws it.
- `config_resources` and `components.*.version_hook`: component configuration backups/previous state and the last version-hook status. These are retained on uninstall so standalone packs remain usable.
- `databases`: existing/adopted or token-based newly created provenance. Unknown provenance is never removal permission.
- `history`: installation/update/removal audit trail. No raw research data or credentials.

The registry is written atomically as UTF-8 through a private (0600) temporary file. `status` prints a summary; `status --full` prints the whole registry. `manage_r_packages.R` replaces only the `r_packages` key of the current registry, so a concurrent lifecycle change is kept. It installs GitHub packages at the revision it resolved and verified, and follows `Remotes:` only to GitHub owners that the registry itself declares; any other remote blocks automatic changes until the user reviews and installs it. GitHub packages in `packages.json` are pinned: `ref` is a reviewed full commit SHA (or `preserve-installed`), so `update` never installs an unreviewed default branch. To move a pin, review the upstream diff, set the new SHA in `packages.json` and commit it; a user-chosen ref other than the pin is preserved and reported.

All CLI previews are read-only. Package checks are read-only by default. System tools always require their own approval. R installs/updates require saved consent plus an explicit apply, honor disabling controls and project libraries/pins, and use only a writable existing library: the first writable `R_LIBS_USER` entry, else the first writable `.libPaths()` entry. No library directory is ever created. Quarto CLI is distinct from the R package `quarto`.

## Updates

```sh
python3 scripts/fiskwise.py update
python3 scripts/fiskwise.py update --fetch
python3 scripts/fiskwise.py update --apply
```

`update --fetch` fetches remotes without changing any checkout and lists, per component, the incoming commits and the changed hook, script and skill files. Show these to the user before `--apply`: a fast-forward brings in code that agents and the version hook will run. After `uninstall`, `update` does nothing and reports `disabled`; run install to register Fiskwise again. A recorded component that is no longer an available pack in `packages.json` is reported as `unknown-component-skipped` and left as it is.

Only registered installed components are updated in dependency order. Local modifications, detached/pinned states, ahead/divergent branches and unavailable remotes are preserved/reported. The current upstream and branch remain selected. Pack-specific post-install/setup is performed through its update skill in managed mode. Check shared runtime dependencies once. Database refresh is never part of software update.

## Reversible uninstall

```sh
python3 scripts/fiskwise.py uninstall
# After the user approves this exact preview:
python3 scripts/fiskwise.py uninstall --apply --confirm PREVIEW_DIGEST
```

Adopted entries are retained by default; separately preview `--include-adopted` to detach them and restore previous registrations. Changed entries or missing/modified backups are retained. Managed instruction blocks are restored independently of surrounding text. The audit registry, component config files/backups, clones, version hooks, R packages and research projects remain. Source skill directories are never deleted.

Local databases live in the shared data folder `~/Fiskwise_data/` (Windows: `%USERPROFILE%\Fiskwise_data\`, never a OneDrive-redirected Documents folder), one subfolder per database: `IMR_biotic_BES_database/` (BAIT) and `IMR_seafood_SEAT_database/` (SEAT). Databases installed earlier directly in the home folder keep working; packs fall back to that legacy location, and `fiskwise-check` offers migration.

For an explicitly authorized new BAIT database, call `database-begin /absolute/new.duckdb` **before** BAIT creates it; call `database-complete TOKEN --bait-verified` only after BAIT verifies its connection. A pending token alone proves nothing. Record existing databases as adopted; never manufacture a token retrospectively.

Database removal needs a separate `database-preview PATH`, user approval of exact path, size and recovery destination, then `database-remove PATH --confirm DIGEST`. The helper fails closed on unknown provenance, symlinks, WALs, open writers or unprovable closure. It uses macOS Trash or Windows Recycle Bin. Else obtain explicit approval for `--quarantine /same/filesystem/directory`. Associated files are retained, not implicitly removed. No tests use real Biotic data.

## Versioning

Follow [VERSIONING.md](VERSIONING.md) for all ecosystem commits, including R packages.
Knowledge packs use VERSION; R packages use DESCRIPTION Version/Date. Every ordinary
commit increments patch and date; minor/major changes require an explicit user request
and a one-command `FISKWISE_VERSION_BUMP=minor|major`. Installation/update enables the
repository hooks while preserving unrelated custom configuration. Website builds read
VERSION and never modify it; no automatic tags/releases are created.

The R helper needs `jsonlite` to read the registry. If absent, the agent must first
verify saved consent through native JSON/file tools and bootstrap that one dependency
into the chosen existing user library; otherwise report the package check incomplete.
Successful applied checks record installed R versions and GitHub SHAs in `r_packages`.
Explicit per-package pins can be recorded in the registry's `r_package_pins` map
(package name to pin/reason); the helper excludes them, including dependency updates.
Optional R-package components (`kind: "r"`, `core: false`, such as RstoxUtils) are never
installed by install/update runs. Suggest them only when a task needs the package, then
install with `Rscript scripts/manage_r_packages.R --component NAME --apply` under the same
consent. Once installed, routine updates keep them current.
Do not run concurrent registry writers. Re-run checks after any interrupted package job.

Maintain the standalone presentation helper with `python3 scripts/sync_package_helper.py`
(check-only) or its reviewed `--apply` mode. Index/SPiCT scaffolds copy the canonical
helper at generation time. Explicit package pins currently stop the automatic R apply
job for manual dependency review; check-only mode still reports unpinned packages.
