#!/bin/bash

set -Eeuo pipefail

# Consume stdin (hook protocol sends JSON, but we don't need it)
cat >/dev/null

indicator="${1:-}"

# shellcheck source=plugins/tmux-titles/scripts/resolve-tmux-target.sh
source "$(dirname "${BASH_SOURCE[0]}")/resolve-tmux-target.sh"

tmux set-option -wq -t "$target" @claude_indicator "$indicator"
