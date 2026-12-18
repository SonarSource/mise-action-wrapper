#!/usr/bin/env bash
# Installs the newest release allowed by a fuzzy request such as `node = "26"`
# when the restored mise cache only holds an older one. mise resolves a fuzzy
# request to the newest installed match without looking for newer releases, so
# without this a restored cache keeps serving the release that was current when
# the cache was first saved, security fixes included.
#
# Run it from the directory mise runs in, after the verified mise binary is on
# PATH and before `mise install`. Tools whose config file has a mise lock file
# are skipped: the lock decides their version, and installing another release
# would rewrite it. When INSTALL_ARGS names tools, only those are refreshed.
# Never fails the job: on any problem the restored versions are kept.

set -uo pipefail

selected=()
for arg in ${INSTALL_ARGS:-}; do
  [[ "$arg" == -* ]] && continue
  selected+=("${arg%%@*}")
done

is_selected() {
  local tool="$1" name
  [[ ${#selected[@]} -eq 0 ]] && return 0
  for name in "${selected[@]}"; do
    [[ "$name" == "$tool" ]] && return 0
  done
  return 1
}

warn() {
  local message="$1"
  echo "::warning title=mise-action-wrapper::${message}"
}

errors=$(mktemp)
trap 'rm -f "$errors"' EXIT

# Columns: name, requested, current, latest, source. `current` is [MISSING]
# for tools that `mise install` installs anyway.
if ! outdated=$(NO_COLOR=1 mise outdated --local --no-header 2>"$errors"); then
  warn "Could not check restored tools for newer releases, keeping the restored versions: $(tr '\n' ' ' <"$errors")"
  exit 0
fi

while read -r name requested current latest source; do
  [[ -n "$name" && -n "$latest" && "$current" != "[MISSING]" ]] || continue
  is_selected "$name" || continue
  source="${source//\\//}"
  source="${source/#\~/${HOME//\\//}}"
  # A table row names the config file that requests the tool; any other line is not a row.
  [[ -f "$source" ]] || continue
  if [[ "$source" == *.toml && -f "${source%.toml}.lock" ]]; then
    echo "Keeping ${name}@${current}: it is locked in ${source%.toml}.lock"
    continue
  fi
  echo "Restored ${name}@${current} for request ${requested}; installing ${name}@${latest}"
  if ! mise install "${name}@${latest}" </dev/null; then
    warn "Could not install ${name}@${latest}, keeping the restored ${name}@${current}"
  fi
done <<<"$outdated"
