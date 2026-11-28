# Contributing

Start with the [engineering guide](docs/ENGINEERING-GUIDE.md), create a development branch, install the hash-locked dependencies and run the full suite. Use synthetic data for fixtures. Include an offline failure path for new providers and an unauthorized-call test for new tools. Keep dependency updates separate when practical.

In the pull request, describe what the user can do, the permission or persistence changes, and the commands you actually ran. Identify platform-specific checks that still require a device. Follow the [release process](docs/RELEASING.md) for packaging.

For release-candidate changes, run the deterministic evaluation and note whether an observation used an installed model, a fixture or actual Windows hardware. Record changes to data retention, recovery and grants in the threat model. Validate packaged resources whenever adding UI assets. [Maintainer handoff](docs/PHASE-4.md) · [Threat model](docs/THREAT-MODEL.md)
