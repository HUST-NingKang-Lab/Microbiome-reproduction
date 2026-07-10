# Contributing

Contributions are welcome when they improve reproducibility, clarity, portability, or safety.

## Preferred contribution types

- Improve workflow modules in `core/references/`.
- Add new platform adapters under `adapters/`.
- Add examples that do not contain private data.
- Improve diagrams and documentation.
- Add validation scripts that do not require large datasets.

## Adapter contributions

New adapters should:

- reference `core/UNIVERSAL_AGENT.md`;
- keep platform-specific tool names out of `core/`;
- document approval and execution behavior clearly;
- support `extract` mode before claiming full reproduction support.

## Safety expectations

Do not contribute raw sequencing data, credentials, private manuscripts, unpublished results, or scripts that perform destructive actions by default.
