# DUBX Agent Instructions

These instructions apply to every human or AI contributor working in this repository.

## Start here

Before changing code, read:

1. `PLAN.md` for the product roadmap, current milestone, and acceptance criteria.
2. `README.md` for setup instructions and the actual current capabilities.
3. Relevant source files, tests, and documentation for the area you are changing.

Do not assume that a roadmap item is implemented just because its directory or placeholder file exists. Inspect the implementation.

## Product and architecture goals

DUBX is a modular AI-powered movie dubbing and localization studio. Its intended pipeline is:

1. Media ingestion and inspection.
2. Audio extraction and preparation.
3. Speech recognition and speaker diarization.
4. Translation and dialogue adaptation.
5. Voice generation.
6. Emotion, delivery, and timing.
7. Lip synchronization.
8. Audio mixing and soundtrack preservation.
9. Final video rendering and export.
10. Studio interface and workflow management.

Keep engines independently testable. Put shared domain types and stable interfaces in the appropriate shared/core layer. Keep provider-specific code behind provider adapters. Use orchestration for multi-step jobs rather than coupling engines directly to one another.

Do not introduce a framework, service, database, model dependency, or abstraction without a concrete requirement. Prefer the smallest design that supports the current milestone and does not block the planned architecture.

## Repository working rules

- Work on the existing `main` branch by default. Do not create branches unless the user explicitly requests them.
- Inspect `git status` and the current diff before editing. Never overwrite or discard unrelated user changes.
- Do not reset, force-push, rebase away, or amend existing user commits.
- Make focused changes and use clear commit messages.
- Do not claim a command, test, build, or manual check passed unless you actually ran it and observed the result.
- If local execution is unavailable, state exactly what was not verified and provide the commands needed to verify it.
- Do not commit secrets, credentials, access tokens, private media, generated datasets, model weights, or large checkpoints.
- Keep imported source media immutable. Store generated artifacts separately within the relevant project.
- Preserve existing behavior unless the task explicitly changes it.

## Implementation workflow

For each task:

1. Read the relevant plan item and its completion criteria.
2. Inspect the current code, tests, and repository state.
3. State the intended scope and identify the files/modules to be touched.
4. Check whether the task depends on a shared contract. Reuse existing contracts where possible; update documentation and tests if a contract must change.
5. Implement the smallest complete vertical slice.
6. Add or update tests for normal behavior, invalid input, and important failure paths.
7. Run formatting, linting, type checks, and tests relevant to the change. Run the full project check when practical.
8. Inspect the final diff for unrelated edits, secrets, accidental generated files, and source-media changes.
9. Update `PLAN.md` only for work actually implemented and verified.
10. Report the result using the completion format below.

## Parallel-agent coordination

Parallel development is allowed when work can be separated cleanly.

- Give each agent a specific task, acceptance criteria, and explicit file/module ownership.
- Prefer disjoint modules and tests. Avoid concurrent edits to shared files such as configuration, dependency manifests, shared models, and central API routers.
- Agree on shared interfaces before agents implement dependent modules.
- Do not let multiple agents write to the same branch or files concurrently. Parallelize investigation and isolated implementation; serialize integration and commits to `main`.
- Before integrating another agent's work, inspect its diff, reconcile contracts, run relevant tests, and check for duplicated functionality.
- If a conflict or incompatible design appears, stop and resolve it before proceeding.

## Definition of done

A task is done only when:

- The requested behavior is implemented, not simulated or represented by placeholders.
- Relevant tests are present and pass, or unavailability is explicitly documented.
- Errors and invalid inputs are handled deliberately.
- Public API or configuration changes are documented.
- No unrelated changes or generated artifacts are included.
- The roadmap reflects verified progress.

## Completion report

Use this concise report after each task:

- **Task:** milestone and task completed.
- **Changes:** files and behavior changed.
- **Interfaces:** API, domain, or provider contracts added/changed.
- **Verification:** exact commands run and their observed results.
- **Not verified:** checks that could not be run.
- **Follow-ups:** remaining work or blockers.
- **Plan:** roadmap items updated, if any.

## Safety and permissions

Only process media the user has rights to use. Any voice cloning or replication feature must enforce the speaker's explicit permission. Do not weaken these requirements for convenience or speed.
