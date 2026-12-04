# Security policy

## Reporting a vulnerability

Please do not open a public issue. Report it privately through GitHub's
**Report a vulnerability** button (Security tab → Advisories), with steps to reproduce and
the impact you expect. You will get an answer within a few days.

## Supported versions

Only the latest commit on `main` is supported.

## How security is handled in this project

The project is built secure by design: threats are identified before each stage and the
controls ship with the feature. See:

- [docs/threat-model.md](docs/threat-model.md): data flows, trust boundaries, STRIDE analysis
  and accepted risks.
- [README → Security](README.md#security): a summary of the controls in place.

Automated checks on every push: gitleaks (secrets), pip-audit (dependency CVEs), Grype
(container image CVEs), zizmor (workflow security), Ruff security rules (bandit), mypy strict,
and integration tests that verify the database privilege model.
