# Security Policy

This repository provides an agent workflow that may generate scripts, plan software environments, and work with large biological datasets.

Use the safety rules in [docs/SECURITY.md](docs/SECURITY.md) as the project policy.

## Reporting a security issue

If you find a security concern, avoid posting private data or credentials in a public issue. Open a minimal issue describing the risk category, or contact the repository maintainer through the GitHub account associated with this project.

## High-impact operations

Agents using this workflow must request explicit user approval before:

- downloading large datasets;
- creating or modifying software environments;
- installing packages;
- downloading reference databases;
- executing generated scripts;
- deleting, moving, or overwriting user data.
