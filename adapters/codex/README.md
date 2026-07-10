# Codex Adapter

This adapter packages the workflow as a Codex skill.

Install or copy the folder:

```text
adapters/codex/microbiome-reproduction
```

into your Codex skills directory, then restart Codex.

Example request:

```text
Use $microbiome-reproduction to assess and reproduce this microbiome paper.
```

The Codex adapter mirrors the universal core but uses Codex skill metadata:

- `SKILL.md`
- `agents/openai.yaml`
- `references/`

Keep broad workflow changes in `core/` first, then update this adapter if needed.
