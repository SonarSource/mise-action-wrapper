#!/usr/bin/env bash
# Prints the platform and config digest that make up the S3 cache key, as
# GITHUB_OUTPUT lines. Run it from the directory mise runs in.

set -euo pipefail

: "${RUNNER_OS:?}" "${RUNNER_ARCH:?}"

# The config files step-security/mise-action hashes into its own cache key.
CONFIG_PATTERNS=(
  '.config/mise/conf.d/*.toml'
  '.config/mise/conf.d/*/mise*.toml'
  '.config/mise/config.toml'
  '.config/mise/config.lock'
  '.config/mise/config.*.toml'
  '.config/mise/config.*.lock'
  '.config/mise/mise.toml'
  '.config/mise/mise.*.toml'
  '.config/mise/mise.lock'
  '.config/mise/mise.*.lock'
  '.config/mise.toml'
  '.config/mise.lock'
  '.config/mise.*.toml'
  '.config/mise.*.lock'
  '.mise/conf.d/*.toml'
  '.mise/conf.d/*/mise*.toml'
  '.mise/config.toml'
  '.mise/config.lock'
  '.mise/config.*.toml'
  '.mise/config.*.lock'
  'mise/conf.d/*.toml'
  'mise/conf.d/*/mise*.toml'
  'mise/config.toml'
  'mise/config.lock'
  'mise/config.*.toml'
  'mise/config.*.lock'
  '.mise.toml'
  '.mise.lock'
  '.mise.*.toml'
  '.mise.*.lock'
  'mise.toml'
  'mise.lock'
  'mise.*.toml'
  'mise.*.lock'
  '.tool-versions'
)

platform() {
  local libc=""
  if [[ "$RUNNER_OS" == "Linux" ]]; then
    local ldd_out
    ldd_out=$(ldd --version 2>&1 || true)
    if [[ "$ldd_out" == *musl* ]]; then
      libc="-musl"
    fi
  fi
  printf '%s-%s%s-%s\n' "$RUNNER_OS" "$RUNNER_ARCH" "$libc" "${ImageOS:-self-hosted}"
}

# mise reads config from the directory it runs in and from its parents, so hash
# both, stopping at the workspace like step-security/mise-action. A directory
# outside the workspace, such as a composite action's own path, still hashes itself.
config_dirs() {
  local dir workspace
  dir=$(pwd -P)
  workspace=$(cd "${GITHUB_WORKSPACE:-$dir}" && pwd -P)
  printf '%s\n' "$dir"
  while [[ "$dir" == "$workspace"/* ]]; do
    dir=$(dirname "$dir")
    printf '%s\n' "$dir"
  done
}

config_digest() {
  local dir pattern file
  shopt -s nullglob
  {
    printf '%s\n%s\n%s\n' "${MISE_TOML_INPUT:-}" "${TOOL_VERSIONS_INPUT:-}" "${INSTALL_INPUTS:-}"
    if [[ "${MONOREPO_INPUT:-true}" != "true" ]]; then
      printf 'monorepo=%s\n' "$MONOREPO_INPUT"
    fi
    printf 'mise_env=%s\n' "${MISE_ENV_INPUT:-${MISE_ENV:-}}"
    while IFS= read -r dir; do
      for pattern in "${CONFIG_PATTERNS[@]}"; do
        for file in "$dir"/$pattern; do
          [[ -f "$file" ]] || continue
          printf '%s\n' "${file#"$dir"/}"
          cat "$file"
        done
      done
    done < <(config_dirs)
  } | sha256sum | cut -d' ' -f1
}

printf 'platform=%s\n' "$(platform)"
printf 'digest=%s\n' "$(config_digest)"
