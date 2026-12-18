# mise-action-wrapper

Wrapper for [`step-security/mise-action`](https://github.com/step-security/mise-action) within SonarSource CI.

This wrapper centralises:

- Pinned `step-security/mise-action` and `mise` versions
- S3-backed caching via [`SonarSource/gh-action_cache`](https://github.com/SonarSource/gh-action_cache)
- Restored mise binaries are validated by `step-security/mise-action`, which reinstalls mise when needed
- Repox authentication for mise backends (`pipx`, `uv`, `npm`, Maven)
- Poetry short name forced onto `pipx:poetry` so installs go through Repox, not
  the vfox installer that contacts PyPI

## Usage

```yaml
- name: Install tools using mise
  uses: SonarSource/mise-action-wrapper@v2
```

Inputs use the same names as [`step-security/mise-action`](https://github.com/step-security/mise-action), so a
`with:` block written for it works here, apart from the inputs listed under [Not supported](#not-supported).

The point of this wrapper is its S3 cache. The key is made of:

- the runner OS, CPU architecture, C library (`musl` on Alpine-like containers) and runner image (`ImageOS`, or
  `self-hosted`), so tools built for one platform are never restored on another;
- the mise version;
- the mise configuration files that `step-security/mise-action` itself hashes (`mise.toml`, `mise.*.toml`, lock files,
  `conf.d` fragments, `.tool-versions`, ...), in `working_directory` and every parent directory up to the workspace;
- `MISE_ENV` (from `mise_env` or the job environment), `mise_toml`, `tool_versions`, `install`, `install_args`, `plugins`,
  the `bootstrap*` inputs, and `monorepo` when it is not `true`.

Config files of monorepo subprojects are not part of the key. Jobs that install different tool sets from the same configuration
get different keys without setting `cache_key_prefix`.
On an exact miss, the most recent cache for the same platform and mise version is restored and `mise install` adds what
is missing. Restore keys never cross mise versions: tools installed by another mise version can be listed as installed
while their binaries are missing from `PATH`. `step-security/mise-action` is always called with `cache: false`, and it
verifies a restored mise binary against the release checksums before running it, reinstalling it on mismatch.
After a restore, any mise executable in the restored shims directory is removed, so later steps run the verified mise binary.

mise resolves a fuzzy request such as `node = "26"` to the newest installed match, so a restored cache would keep
serving the release that was current when the cache was saved, even after a security fix. After a restore, the wrapper
sets up the verified mise binary, runs `mise outdated --local` and installs the newest release in range of every
restored tool that has one, before `mise install` runs. Tools whose config file has a mise lock file keep the locked
version, and only the tools named in `install_args` are refreshed when it is set. A problem during this refresh only
warns. On an exact cache hit the newer release is downloaded again on each run until the configuration changes; pin an
exact version, or use a lock file, to avoid that download.

The cache is saved in the post step of a successful job, under the branch scope rules of `SonarSource/gh-action_cache`.
Set `cache: false` to skip both restore and save, for example in release jobs; Vault and Repox are still configured.

## Inputs

### Same as step-security/mise-action

Passed through unchanged, with the upstream default: `add_shims_to_path`, `bootstrap`, `bootstrap_args`,
`bootstrap_skip`, `env`, `experimental`, `export_path`, `fetch_from_github`, `github_token`, `install`,
`install_args`, `log_level`, `mise_env`, `mise_toml`, `monorepo`, `plugins`, `reshim`, `sha256`, `tool_versions`,
`working_directory`.

Passed through with a different default:

| Input | Default | Why |
|-------|---------|-----|
| `persist_github_token` | `true` | Keeps MISE_GITHUB_TOKEN available to later steps, as in mise-action v2 to v5.1.0. |
| `version` | `2026.11.7` | Pinned so every job runs a known mise release; Renovate bumps it. |

### Implemented by the wrapper

| Input | Default | Description |
|-------|---------|-------------|
| `cache` | `true` | Restore and save mise tools with the S3 cache. `false` skips the cache; Vault and Repox are still configured |
| `cache_key_prefix` | `mise` | Prefix of the S3 cache key |
| `artifactory_reader_role` | _(auto)_ | Vault Artifactory role suffix (`public-reader` / `private-reader`) |
| `repox_url` | `https://repox.jfrog.io` on GitHub-hosted runners, `https://repox.sonar.build` (production Edge) on self-hosted runners | Repox base URL. The Vault token mount follows its exact host: `artifactory` for `repox.jfrog.io`, `artifactory-edge-prod` for `repox.sonar.build`, `artifactory-edge-dev` for `repox.dev.sonar.build`. Any other host fails the step |
| `vault_url` | `https://vault.sonar.build` | Vault URL for credential fetch |

### Not supported

Setting any of these fails the job with the reason:

| Input | Reason |
|-------|--------|
| `auto_update` | The wrapper pins the mise version. |
| `cache_key` | The wrapper builds its own S3 cache key; use cache_key_prefix. |
| `cache_save` | The wrapper saves its S3 cache whenever cache is true; set cache to false to skip it. |
| `cache_save_post` | The wrapper saves its S3 cache in the post step whenever cache is true; set cache to false to skip it. |
| `cache_max_age_days` | Upstream caching is always disabled; the wrapper manages its own S3 cache. |
| `cache_restore_retry_budget` | Upstream caching is always disabled; the wrapper manages its own S3 cache. |
| `cache_save_retry_budget` | Upstream caching is always disabled; the wrapper manages its own S3 cache. |
| `install_dir` | Deprecated upstream. |
| `minimum_release_age` | The wrapper pins the mise version, so upstream ignores it. |
| `mise_dir` | The wrapper's cache relies on the default mise directory. A `MISE_DATA_DIR` set by the job to another directory fails for the same reason. |
| `wings_enabled` | Sends downloads through a third-party asset cache. |

## Outputs

| Output | Description |
|--------|-------------|
| `cache-hit` | `true` when the S3 cache was restored from an exact key match |
| `versions` | JSON object of the installed tool versions, as reported by `step-security/mise-action` |

## Upgrading from v1

2.0.0 renames the inputs that differed from `step-security/mise-action`. The old names fail the job with the new name,
instead of being ignored with a warning.

| v1 | v2 |
|----|----|
| `artifactory-reader-role` | `artifactory_reader_role` |
| `cache-key-prefix` | `cache_key_prefix` |
| `mise-toml` | `mise_toml` |
| `mise-version` | `version` |
| `repox-url` | `repox_url` |
| `vault-url` | `vault_url` |

[`SonarSource/renovate-config`](https://github.com/SonarSource/renovate-config) bumps the pinned `version:` of
v2 callers as it bumped `mise-version:` for v1 callers.

The cache key now also covers `install`, `install_args`, `plugins` and the `bootstrap*` inputs, so expect one cache miss
per job after upgrading. 2.2.0 adds the platform and more configuration files to the key, with the same one-time miss.

## Staying aligned with step-security/mise-action

[`upstream-inputs.yaml`](upstream-inputs.yaml) classifies every input of the pinned `step-security/mise-action`.
CI runs [`scripts/check_upstream_contract.py`](scripts/check_upstream_contract.py), which fails when an upstream input
is added, removed or changes its default, when a forwarded input is not passed through, or when an input is declared
but unused. When a Renovate update of the pinned action fails this check, classify the new inputs in
`upstream-inputs.yaml` and update `action.yaml`.

## Repox behaviour

The wrapper always:

1. Fetches Artifactory credentials via [`SonarSource/vault-action-wrapper@v3`](https://github.com/SonarSource/vault-action-wrapper)
2. Exports Python index env vars (`PIP_INDEX_URL`, `UV_DEFAULT_INDEX`, `MISE_PIPX_REGISTRY_URL`)
3. Forces the `poetry` short name onto the pipx backend (`MISE_BACKENDS_POETRY=pipx:poetry`) so `poetry = "…"` in `mise.toml` does not use
   mise’s default vfox plugin (which curls `install.python-poetry.org` and looks up `pypi.org/pypi/poetry/json`)
4. Writes `~/.npmrc` for the npm backend
5. Writes `~/.netrc` and `MISE_URL_REPLACEMENTS` so mise HTTP downloads from Maven Central go through Repox (`/maven2/` stripped to match
   Artifactory layout). Apache Maven distributions (`maven = "…"`, from `archive.apache.org`, `dlcdn.apache.org` or
   `downloads.apache.org`) and their checksums are fetched from the same artifact on Maven Central through Repox
   (`central/org/apache/maven/apache-maven/<version>/`), so a slow or unreachable Apache archive does not break `mise install`

You do **not** need to run `config-pip` before mise for tools installed through mise (`pipx:`, `uv`, `poetry`, etc.). Keep using
[`config-pip`](https://github.com/SonarSource/ci-github-actions/tree/master/config-pip) for `setup-python`, standalone `pip`, or `pipx` that
do not go through mise.

### Poetry backend

Mise’s registry prefers [`vfox:mise-plugins/vfox-poetry`](https://github.com/mise-plugins/vfox-poetry)
over `pipx:poetry`. That plugin fetches `install.python-poetry.org` and resolves versions via
`pypi.org/pypi/poetry/json`, so the install still reaches the public internet even with
`PIP_INDEX_URL` set. This wrapper
overrides it with [`MISE_BACKENDS_POETRY`](https://mise.jdx.dev/registry.html#environment-variable-overrides)
so both of these install Poetry from Repox:

```toml
[tools]
python = "3.13"
poetry = "2.2.1"        # rewritten to pipx:poetry
"pipx:poetry" = "2.2.1" # explicit; same backend
```

pipx needs a Python interpreter on `PATH`. Declare `python` in the same `mise.toml` (or ensure the runner already has one). vfox-only
options such as `pyproject` auto-venv / `MISE_POETRY_VENV_AUTO` do not apply on this path.

## Requirements

- Job must have `id-token: write` (Vault JWT auth)
- Repository must have a matching Artifactory reader token in Vault

## Reference

Based on the local
[`sonar-security` mise wrapper](https://github.com/SonarSource/sonar-security/blob/master/.github/actions/mise-wrapper/action.yml).
