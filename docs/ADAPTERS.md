# Adapters

Adapters make the universal workflow usable in different agent runtimes.

## Adapter responsibilities

An adapter should define how the target platform handles:

- reading local files and PDFs;
- searching external sources;
- requesting user approval;
- writing artifacts;
- running shell commands;
- managing long-running jobs;
- resuming checkpoints;
- reporting final results.

## Current adapters

| Adapter | Path | Purpose |
|---|---|---|
| Codex | `adapters/codex/microbiome-reproduction` | A Codex skill package with `SKILL.md`, `agents/openai.yaml`, and references |
| Generic | `adapters/generic/AGENT_INSTRUCTIONS.md` | Plain instructions for any capable assistant |
| Platform template | `adapters/platform-template/CAPABILITY_MAP.md` | Fill-in checklist for new agent platforms |

## Creating a new adapter

1. Copy `adapters/platform-template/CAPABILITY_MAP.md`.
2. Fill in the platform's file, search, approval, shell, and persistence capabilities.
3. Point the platform to `core/UNIVERSAL_AGENT.md`.
4. Keep platform-specific tool names out of `core/`.
5. Test the adapter with `extract` mode before attempting full reproduction.

## What should not go into an adapter

Do not duplicate the full scientific workflow unless the platform requires it. Prefer referencing `core/` so updates remain centralized.
