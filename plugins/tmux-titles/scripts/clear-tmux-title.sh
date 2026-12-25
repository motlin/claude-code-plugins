#!/bin/bash

set -Eeuo pipefail

# shellcheck source=plugins/tmux-titles/scripts/resolve-tmux-target.sh
source "$(dirname "${BASH_SOURCE[0]}")/resolve-tmux-target.sh"

tmux set-option -wqu -t "$target" @claude_indicator 2>/dev/null
