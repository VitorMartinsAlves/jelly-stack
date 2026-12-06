# Security policy

## Reporting a vulnerability

Please do not disclose exploitable vulnerabilities, secrets or unredacted configuration files in a public issue. If GitHub private vulnerability reporting is enabled, use the repository's Security tab to submit a private report. Otherwise, contact the maintainer privately through an available contact channel before sharing sensitive details.

Include the affected commit or version, deployment mode, a minimal reproduction, impact and sanitized diagnostic information. Avoid testing against systems you do not own or administer.

## Deployment security

- Keep administrative interfaces on loopback or a secured private network.
- Protect .env, configuration directories, snapshots and diagnostic logs.
- Use strong and preferably separate service credentials.
- Review upstream container security notices and apply tested updates.
- Treat VPN connectivity and leak protection as environment-specific; the smoke test does not establish complete anonymity or leak resistance.

No formal support SLA or security response timeline is currently guaranteed.
