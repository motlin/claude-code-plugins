#!/bin/bash

set -Eeuo pipefail

# Cut every git process the suites start off from the user's global and system
# config. A global config can register commit hooks that run on every test
# commit, start an fsmonitor daemon per test repository, and set defaults such
# as init.defaultBranch or diff.renames that change what git reports. Tests
# that commit set their own identity.
export GIT_CONFIG_GLOBAL=/dev/null
export GIT_CONFIG_NOSYSTEM=1

script_dir="$(command cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# `mise exec` rather than a bare `bats`: mise-action puts only the shims
# directory on PATH, and npm-backend tools have no shim there, so a bare `bats`
# resolves under local shell activation but not in GitHub Actions.
#
# One bats run over both directories, so every file shares one job pool. Most of
# the suite's wall time is spent waiting on spawned processes, so it runs one job
# per CPU, across files and within them. Bats needs a parallel binary for that;
# rush is pinned in .mise/config.toml because GNU parallel has no mise backend.
mise exec -- bats \
    --jobs "$(getconf _NPROCESSORS_ONLN)" \
    --parallel-binary-name rush \
    "$script_dir/hooks"/*.bats \
    "$script_dir/scripts"/*.bats
mise exec -- python3 -m unittest discover -s "$script_dir/../plugins/code/tests"
mise exec -- python3 -m unittest discover -s "$script_dir/../plugins/inline-review/tests"
mise exec -- python3 -m unittest discover -s "$script_dir/../plugins/markdown-tasks/tests"

# The walkthrough suite needs the renderer runtime (Pygments and Astro), which
# setup.py installs at the repository-relative path test_build.py reads.
walkthrough_runtime="$script_dir/../.llm/code-walkthrough"
mise exec -- python3 "$script_dir/../plugins/code-walkthrough/scripts/setup.py" --runtime "$walkthrough_runtime"
"$walkthrough_runtime/.venv/bin/python" -m unittest discover -s "$script_dir/../plugins/code-walkthrough/tests"
