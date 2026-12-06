#!/usr/bin/env bash
# Removes mise executables from the shims directory of the restored mise data
# directory, so later steps resolve mise to the verified binary. Never runs mise.
# Windows resolves a bare command through PATHEXT, so every extension listed
# there is removed in addition to the default ones.

set -euo pipefail

: "${MISE_DATA_DIR:?}"

shims="${MISE_DATA_DIR//\\//}/shims"

names=(mise mise.exe mise.com mise.cmd mise.bat mise.ps1)
IFS=';' read -ra extensions <<<"$(printf '%s' "${PATHEXT:-}" | tr '[:upper:]' '[:lower:]')"
for extension in ${extensions[@]+"${extensions[@]}"}; do
  if [[ "$extension" =~ ^\.[a-z0-9]+$ ]]; then
    names+=("mise$extension")
  fi
done

for name in "${names[@]}"; do
  rm -f -- "$shims/$name"
done
