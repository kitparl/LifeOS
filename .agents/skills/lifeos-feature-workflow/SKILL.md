---
name: lifeos-feature-workflow
description: Plan and validate substantial LifeOS features or coordinated backend and frontend changes. Use when acceptance criteria or an implementation plan would clarify the work. Skip routine fixes.
---

# LifeOS feature workflow

1. Trace the existing entry points, data flow, and module boundaries. Look for established patterns and shared logic before proposing new code.
2. State the intended behavior, acceptance criteria, and any material compatibility risks. Compare approaches when the choice changes user behavior, maintainability, or production requirements. Clarify unresolved scope decisions before implementing them.
3. Use a short implementation plan when the work spans multiple steps or modules. If the plan or spec needs a file, save it under the repository's ignored `docs/superpowers/` directory.
4. Implement through the feature's normal entry points. Cover changed behavior and meaningful edge cases using the repository's existing test patterns. Run the relevant checks and report any gaps in verification.
5. For new, changed or removed features, complete the [MCP integration checklist](../../../docs/mcp/README.md#feature-checklist). Record the exposure or exclusion decision, verify scope and side effects, update relevant contracts and run the integration tests.
6. Leave changes uncommitted for review. Follow the root `AGENTS.md` for production compatibility, UI conventions, and worktree rules.
