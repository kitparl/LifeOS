# LifeOS project instructions

## Project and production

- LifeOS has a FastAPI backend in `backend/` and an Angular 19 frontend in `frontend/`.
- The production VPS, `kitparl-server`, runs Python 3.10.12 and Node v25.9.0. Keep dependencies, syntax, resource usage, and deployment changes compatible with that environment.
- Before development, consult the repository-root private production notes for the VPS specifications. Look for `.secret_note` or `.secret_notes`. If the notes are unavailable, use the documented runtimes and flag any production assumption that affects the change. Keep private values out of code, plans, logs, and replies.
- Use [runProject.md](runProject.md) for local setup and validation commands and [code-quality.md](code-quality.md) for the repo's architecture and conventions.

## Scope and workflow

- Solve the requested problem with the smallest correct, maintainable change. Preserve existing behavior and call out unrelated issues separately. Avoid speculative features, validation, configuration, refactors, moves, and renames.
- Before writing code, trace the affected data flow and search for existing utilities, services, types, and constants. Use the established pattern. Where the repo has no precedent, use an idiomatic pattern for the relevant framework.
- Consider likely review concerns, edge cases, and long-term maintenance before editing. Explain material tradeoffs or risky changes, including breaking changes, security implications, and tight coupling. Flag an outdated pattern before deviating from it.
- Ask when material requirements are ambiguous. Confirm large UI or architectural changes if they fall outside the agreed scope.
- Keep planning and testing proportionate. Handle small fixes directly. For substantial features or coordinated changes, use the [`lifeos-feature-workflow` skill](.agents/skills/lifeos-feature-workflow/SKILL.md) and keep any specs and plans under the ignored `docs/superpowers/` directory.
- Never commit or push. Leave changes uncommitted for review. Use the current checkout unless the user asks for a Git worktree.

## Implementation and validation

- Keep the backend API, service, and repository responsibilities separate. Reuse existing components, helpers, types, constants, and error-handling patterns.
- Keep functions focused, names meaningful, and types precise. Share code when multiple callers need the same behavior. Keep single-use logic close to its caller and avoid speculative abstractions.
- Validate inputs at trust boundaries. Add or update focused tests for changed logic where the repo has a testing pattern. Run checks relevant to the change and remove dead code and unused imports introduced during the work.

## UI

- Keep the current design unless the user explicitly requests a redesign. Reuse LifeOS components, colors, spacing, typography, icons, and interactions, including the Ubuntu-style theme where present.
- Preserve the existing folder structure and coding conventions. Prefer adapting existing components. Avoid unnecessary animation, gradients, shadows, and decorative elements.
- Follow the shared [UI design rules](.claude/rules/ui-style.md) for UI changes.

## MCP review

For every new, significantly changed or removed capability, follow the shared
[feature checklist](docs/mcp/README.md#feature-checklist). Record an explicit
reason for exclusions. Keep all new exposure opt-in and run the MCP contract
tests as part of the backend gate.
