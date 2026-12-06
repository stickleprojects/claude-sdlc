#!/usr/bin/env bash
# Install Claude Code for one CI job, inside the job's own temp folder (#136). Never globally:
# a self-hosted runner keeps its home between jobs, so a global install collides with the
# `claude` that claude-code-action leaves in ~/.local/bin, leaks into other repos' jobs and
# keeps whatever version got there first.
#
# Usage: bin="$(.sdlc/scripts/install-claude.sh)"
#        .sdlc/scripts/install-claude.sh --version   print the version it would install, and stop
#   Installs @anthropic-ai/claude-code@$CLAUDE_CODE_VERSION into $RUNNER_TEMP/claude-code
#   and prints the folder holding `claude`. In a workflow it also adds that folder to
#   $GITHUB_PATH, so later steps find it first. In the same step, put it on PATH yourself:
#     PATH="$bin:$PATH" .sdlc/scripts/agent.sh ...
#   npm's output goes to stderr, so stdout is only the folder.
#
# Env:
#   CLAUDE_CODE_VERSION  the version to install (default: the `tool claude ... exact:<version>` line
#                        in .sdlc/runner-requirements.txt, the one copy of the pin: runner images
#                        bake the same version from it, #232)
#   RUNNER_TEMP          where to install (set by GitHub Actions; a new temp folder otherwise)
set -euo pipefail

requirements="$(dirname "${BASH_SOURCE[0]}")/../runner-requirements.txt"
pinned() {
  awk '$1 == "tool" && $2 == "claude" && $4 ~ /^exact:[0-9]+(\.[0-9]+)*$/ { print substr($4, 7) }' \
    "$requirements" 2>/dev/null | head -n 1 || true  # no file: the message below says so
}
version="${CLAUDE_CODE_VERSION:-$(pinned)}"
if [[ -z "$version" ]]; then
  echo "install-claude.sh: no 'tool claude <v> exact:<v>' line in $requirements, and" \
    "CLAUDE_CODE_VERSION isn't set, so there's no version to install" >&2
  exit 1
fi
if [[ "${1:-}" == "--version" ]]; then
  echo "$version"
  exit 0
fi
prefix="${RUNNER_TEMP:-$(mktemp -d)}/claude-code"

npm install --prefix "$prefix" --no-fund --no-audit --no-save \
  "@anthropic-ai/claude-code@$version" >&2
bin="$prefix/node_modules/.bin"
if [[ ! -x "$bin/claude" ]]; then
  echo "install-claude.sh: no claude in $bin after the install" >&2
  exit 1
fi
if [[ -n "${GITHUB_PATH:-}" ]]; then echo "$bin" >> "$GITHUB_PATH"; fi
echo "$bin"
