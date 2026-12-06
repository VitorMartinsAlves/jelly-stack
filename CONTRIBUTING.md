# Contributing to Jelly Stack

Thanks for taking an interest in the project. Keep changes focused, reproducible and compatible with existing installations.

## Reporting problems

Use the repository's issue tracker for non-sensitive bugs. Include your Linux distribution, CPU architecture, Docker/Compose versions, storage mode, VPN mode, the failing command and a minimal sanitized log excerpt. Never include passwords, API keys, WireGuard credentials, cookies, full configuration databases or personally identifying information.

## Development

1. Create a branch from main.
2. Keep bootstrap operations idempotent. Do not overwrite customized credentials, migrate media or delete persistent data without an explicit migration plan.
3. Preserve direct and VPN modes as well as shared and split storage.
4. Add regression tests for behavioral changes and document any new configuration.
5. Run the checks below before proposing a pull request.

```bash
for script in deploy.sh update.sh restore.sh scripts/*.sh tests/*.sh; do bash -n "$script"; done
shellcheck deploy.sh update.sh restore.sh scripts/*.sh tests/*.sh
python3 -m py_compile bootstrap/*.py tests/*.py
python3 tests/test_bootstrap.py
python3 tests/test_deluge_init.py
bash tests/test-env-validation.sh
bash tests/test-env-generation.sh
```

Run integration tests only in a disposable environment: the stack uses fixed container and network names, bind mounts, and a deployment lock. Do not test restore operations on production data. Wait for the real-container CI before merging changes to deployment or recovery.

By submitting a contribution, you agree to license your contribution under the project's [MIT License](LICENSE). Please follow the [community code of conduct](CODE_OF_CONDUCT.md).
