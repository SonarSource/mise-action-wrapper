#!/usr/bin/env bash
# Removes mise executables from the shims directory of the restored mise data
# directory, so later steps resolve mise to the verified binary. Never runs mise.

set -euo pipefail

: "${MISE_DATA_DIR:?}"

shims="${MISE_DATA_DIR//\\//}/shims"

for name in mise mise.exe mise.cmd mise.bat mise.ps1; do
  rm -f -- "$shims/$name"
done
