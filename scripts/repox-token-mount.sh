#!/usr/bin/env bash
# Print the Vault mount that holds the Artifactory reader token for REPOX_URL, as a step output line.
# Each Repox host only accepts its own tokens, so match the exact host and refuse unknown ones rather than
# sending a token to a host it was not issued for.

set -euo pipefail

: "${REPOX_URL:?}"

host="${REPOX_URL#*://}"
host="${host%%/*}"
# A user:password@ prefix would make the text before ':' look like the host (repox.sonar.build:x@evil.example).
if [[ "$host" == *@* ]]; then
  echo "::error title=mise-action-wrapper::repox_url must not contain credentials (user@ or user:password@)." >&2
  exit 1
fi
host="${host%%:*}"
# tr, not ${host,,}: macOS runners ship bash 3.2.
host="$(printf '%s' "$host" | tr '[:upper:]' '[:lower:]')"

case "$host" in
  repox.jfrog.io) mount="artifactory" ;;
  repox.sonar.build) mount="artifactory-edge-prod" ;;
  repox.dev.sonar.build) mount="artifactory-edge-dev" ;;
  *)
    echo "::error title=mise-action-wrapper::repox_url host '${host}' is not a known Repox host (repox.jfrog.io, repox.sonar.build, repox.dev.sonar.build)." >&2
    exit 1
    ;;
esac

echo "mount=${mount}"
