# Changelog

## 0.3.2 — 2026-11-30

- fiskwise-workflow routes a PowerPoint request to wise-presentations' new "PowerPoint" section (Quarto's native `pptx` format), with the same route when the pack is not installed.
- Registry: RstoxUtils pinned to 0.6.1 (works without attaching; ERS depth fix).

## 0.3.1 — 2026-11-30

- GitHub R packages in `packages.json` are pinned to reviewed commit SHAs; `update` moves its own installs to the pin and keeps a ref the user chose. The install consent text says so.
- The install-deny switch is `FISKWISE_INSTALL_MISSING=false`; the old `R_AW_INSTALL_MISSING=false` still works.

## 0.3.0 — 2026-11-30

- Start the 0.3 series after the ecosystem review, shared by the knowledge packs (index-wise was already in it): wrong-result fixes, lifecycle and security hardening, one database lookup and one detached-run script across the packs, portability to paths with spaces, and shorter skill descriptions. Details in 0.2.8–0.2.10 and in each pack.

## 0.2.10 — 2026-11-30

- Shorten every pack skill description to a front-loaded trigger with a "Use when" clause and "use X instead" pointers between overlapping skills, so the descriptions fit the agents' skill-listing budget. Add `license` fields to pack skills.
- Bring the changelog, brand notes and migration ledger up to date.

## 0.2.9 — 2026-11-28

- Registry: ggFishPlots from GitHub for gadget-wise; complete the R package lists for index-wise, spict-wise and BAIT; drop BAIT `forwarded_skills`.

## 0.2.8 — 2026-11-28

- Lifecycle hardening from the ecosystem review: `update` is a no-op after `uninstall` and skips unknown components; the install preview lists every write; per-entry error handling; quoted paths in the agent instruction blocks.
- Git calls never prompt for credentials and time out; atomic 0600 UTF-8 registry writes; the R manager merges only `r_packages`.
- Version hook trusted by hash and safe under amend, cherry-pick and revert; R installs follow `Remotes:` only to allowlisted owners; feedback scan covers the issue title, IPv6 and tokens.

## 0.2.7 — 2026-11-20

- Document `~/Fiskwise_data` as the shared local database folder.

## 0.2.6 — 2026-11-19

- Add the `"visibility": "internal"` registry field and register the IMR-internal hpc-wise pack as an opt-in component.

## 0.2.5 — 2026-11-18

- Redesign the knowledge pack overviews and link wise-writing and wise-presentations to their core tools (0.2.1–0.2.5).

## 0.2.4 — 2026-11-18

- Add `docs/AI-DISCLOSURE.md`: AI tools are disclosed, not credited as authors; a "Use of generative AI" statement per repository, per-function AI records in R packages, and a review-before-replace rule for newer models. Linked from AGENTS.md, README.md and the managed agent instruction block.

## 0.2.0 — 2026-11-04

- Start the 0.2 series shared by all Fiskwise knowledge packs.

- Add `fiskwise-feedback`: agents record pack defects, wrong instructions, user corrections, and uncovered tasks in `~/.fiskwise/feedback/pending.md` and offer approved, sanitised GitHub issues or PRs to the owning pack.
- Add `scripts/feedback_scan.py`, a deterministic block on personal paths, credentials, emails, hosts, coordinates, and data tables in draft reports.
- Route the trigger through `fiskwise-workflow`, `fiskwise-check`, AGENTS.md, and the managed agent instruction block; add an agent-report issue form and PR template.

## 0.1.6 — 2026-10-24

- Record the published ggOceanMaps revisions after preserving a concurrent upstream fix.

## 0.1.5 — 2026-10-24

- Standardize patch-per-commit version/date hooks across all maintained knowledge packs and R source packages.
- Require explicit user requests for minor/major bumps, preserve custom hooks and unstaged metadata, and activate owned hooks during lifecycle operations.
- Document shared version ownership and add isolated hook/synchronization checks.

## 0.1.4 — 2026-10-24

- Make the three short install/update/uninstall prompts the complete user interface; repository entry points bootstrap the full lifecycle skills.
- Register native discovery paths for common coding agents, deduplicate shared roots, and update routing blocks across recorded agents.
- Resolve copied lifecycle skills through the installation registry so copy-only hosts can find repository helpers and docs.
- Document supported hosts and preserve ownership checks for every agent during update and uninstall.

## 0.1.3 — 2026-10-23

- Preserve selected development/prerelease toolchains and versions newer than stable metadata during runtime checks.

## 0.1.2 — 2026-10-23

- Record successful coordinated deployment and legacy R-interface compatibility validation.

## 0.1.1 — 2026-10-23

- Make local Git fixtures independent of the host default branch and record final integration validation.
- Verify the presentation starter package declaration through an executable preflight and full sampler render.

## 0.1.0 — 2026-10-23

- Introduce Fiskwise workflow, installation, update, and uninstall skills.
- Coordinate core and optional packs through a local ownership and consent registry.
- Give shared R-quality and reporting capabilities one owner in wise-writing.
- Add confirmed, recoverable removal with database creation provenance.
- Publish ecosystem installation and maintenance guidance and a versioned website.

Ordinary commits increment the patch version. Minor or major version changes require an explicit user request; tags and GitHub releases are separate, deliberate actions.
