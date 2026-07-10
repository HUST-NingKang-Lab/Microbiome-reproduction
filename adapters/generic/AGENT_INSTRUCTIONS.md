# Generic Agent Instructions

Use `core/UNIVERSAL_AGENT.md` as the main instruction file.

## Minimal prompt

```text
Use the universal microbiome reproduction workflow in core/UNIVERSAL_AGENT.md.
Mode: extract first.
Input paper: <paper path, DOI, URL, or pasted text>
Workdir: <output directory>
Do not download data, create environments, install packages, or execute scripts until I approve.
```

## Capability mapping

If your agent platform has named tools, map them as follows:

| Universal need | Platform-specific implementation |
|---|---|
| Read PDF / files | Use the platform's file reader |
| Search external evidence | Use web search or database connectors |
| Write artifacts | Use local file-writing capability |
| Ask approval | Use user confirmation / permission request |
| Run commands | Use shell, terminal, container, or remote execution |
| Resume | Read `session.yaml` and checkpoint files |

## Safety

If the platform cannot enforce approval before high-impact operations, run only `extract`, `audit`, or `batch_survey` modes.
