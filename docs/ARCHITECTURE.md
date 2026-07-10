# Architecture

The project preserves the original high-control skill system while adding portability layers around it.

The canonical runtime source is the root `SKILL.md` plus the nine root subskill folders. The `core/` directory is a portable projection for agents that cannot directly load nested skill packages.

![Subskill architecture](diagrams/02_subskill_architecture.svg)

## Layers

### Canonical root skill

The root `SKILL.md` and the nine root subskills preserve the original execution logic. This layer is the source of truth for the skill's behavior.

### Specs and configuration

`specs/`, `pool.yaml`, and `databases.yaml` define the subskill protocol, environment rules, checkpoint behavior, tool pool, and database templates.

### Portable core

`core/` translates the original workflow into a platform-neutral instruction layer. It is useful for agents that cannot load the original nested skill structure.

### Runtime workdir

Every reproduction run writes state into a user-approved `workdir`, including `session.yaml`, interpretation outputs, generated scripts, checkpoints, and reports.

`adapters/` maps the universal workflow onto specific agent runtimes. An adapter may explain how the platform reads files, requests approval, uses search, executes commands, or writes artifacts.

## Data flow

1. The user provides a paper, optional data, and a mode.
2. The main `SKILL.md` initializes or resumes `session.yaml`.
3. The main skill dispatches subskills and interprets their return JSON.
4. Subskills exchange data only through the agreed `workdir` schema.
5. Checkpoints and manifests make execution recoverable.
6. The report analyzer compares reproduced evidence against biological claims.
7. Adapters and `core/` expose the same system to other agent runtimes.

## Design goals

- Portable across AI agents.
- Preserve the original main-skill plus subskill execution force.
- Conservative around data download and code execution.
- Clear evidence boundaries.
- Reproducible by default.
- Recoverable after interruption.
