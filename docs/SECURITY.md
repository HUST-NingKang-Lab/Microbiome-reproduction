# Security and Safety

This workflow can touch large datasets, generated code, and external software environments. Treat those operations as high impact.

## Default-deny operations

Do not perform these without explicit user approval:

- download raw sequencing data;
- download reference databases;
- create, modify, or delete Conda/Mamba environments;
- install software packages;
- run generated Bash, R, or Python scripts;
- delete, move, or overwrite user data;
- publish, upload, or share data externally.

## Evidence boundaries

Always separate:

- statements from the paper;
- evidence from official databases or repositories;
- agent inference;
- user-provided decisions.

Never invent sample counts, accessions, metadata fields, statistical values, software versions, or reproduction conclusions.

## Generated scripts

Generated scripts should:

- use explicit input and output paths;
- validate inputs before running;
- stop on errors;
- write logs;
- avoid destructive defaults;
- avoid embedding secrets or personal tokens;
- be repeatable.

## Data handling

Raw data should remain immutable. Derived outputs should go into `workdir`. Unknown existing directories should not be overwritten.

## Responsible audit language

When auditing papers, describe limitations and evidence. Do not accuse image manipulation or fabrication from weak signals such as compression artifacts, visual similarity alone, or missing source data.
