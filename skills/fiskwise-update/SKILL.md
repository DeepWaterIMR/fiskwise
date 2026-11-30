---
name: fiskwise-update
description: Update Fiskwise, its installed packs and its managed R packages. Use when the user says "update Fiskwise" or "update the Fiskwise ecosystem". Database refreshes are separate (biotic-server-setup).
license: MIT
---

# Update installed Fiskwise software

The user only needs `update Fiskwise` (case-insensitive).
Run the full workflow below; do not ask for longer prompts or user-run scripts.
Resolve the local Fiskwise repository from `~/.fiskwise/config.json` →
`components.fiskwise.path`, or the checkout you are currently reading. If neither
exists, report that Fiskwise is not installed and stop; do not clone. Read its AGENTS.md.
Read `docs/LIFECYCLE.md` and `docs/AGENT-SUPPORT.md` **relative to that repository**;
run helper scripts there by absolute path. A copied skill's directory is not the
repository root. Do not rely on `../../docs` from a registered copy.


Use the repository lifecycle documentation above. Inspect the registry and show the update plan with `python3 scripts/fiskwise.py update --fetch`, which lists each component's incoming commits and changed hook, script and skill files without changing a checkout. Summarise them for the user, and point out any change under `.githooks/` or `scripts/`, before applying with `--apply`. If the result is `disabled`, Fiskwise was uninstalled: report it and offer `install Fiskwise` instead. Update installed packs only, once in dependency order, preserving selected branches, version pins, dirty or diverged checkouts. Missing/unavailable repositories must be reported, not replaced silently; the exception is an internal component (`"visibility": "internal"`) whose checkout is absent, which is skipped silently.

Delegate any specialist post-update setup to the pack's existing update entry point in **managed mode**, avoiding recursive ecosystem updates and repeated prerequisite updates. Refresh canonical agent registrations only when fingerprints still match; preserve user-modified copies. Record version plus Git revision in the report.

Read saved revocable R-package permission before running `scripts/manage_r_packages.R --apply`. Check managed CRAN packages, tidyverse components, required dependencies and installed GitHub revisions. Do not update the entire user library. The helper installs into the first writable existing `R_LIBS_USER` entry, else the first writable `.libPaths()` entry, as `install.packages()` does: R adds `R_LIBS_USER` to `.libPaths()` only when that folder exists, and on macOS the framework library is often user-writable and first. If the helper still reports no writable library, show `.libPaths()` and its write access to the user; never create a library folder or fall back to `sudo`. Honor renv, pins, development refs, and disabling controls such as `FISKWISE_INSTALL_MISSING=false` (legacy `R_AW_INSTALL_MISSING=false`). A declined permission or offline service leaves a clearly reported incomplete runtime update. Use `consent revoke` to withdraw permission immediately.

Refresh registrations across all recorded agent profiles, including native Antigravity
and Copilot paths and copy-only installations. Keep the managed short-command routing
blocks current when their fingerprints match. If the lifecycle helper itself was updated,
reload its entry point in a fresh process before subsequent setup. If the user has added
another coding agent since setup, register that host through the install skill's filesystem
stage without repeating package/runtime work unnecessarily.

Check R and Quarto CLI through `academic-toolchain-setup`; ask before system changes. Newly generated code defaults to no automatic package installation. Leave existing research projects unchanged. Never refresh the Biotic database as a side effect of software updates; offer BAIT's separate data-refresh workflow only when appropriate.


When maintaining source repositories, follow `docs/VERSIONING.md`: every ordinary
commit increments patch by 0.0.1 and the update date. R packages use DESCRIPTION;
knowledge packs use VERSION. Minor/major changes require the user's explicit request.
A software update does not authorize a minor/major version decision or a release.
