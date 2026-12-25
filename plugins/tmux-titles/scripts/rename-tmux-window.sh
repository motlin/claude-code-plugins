#!/bin/bash

set -Eeuo pipefail

json=$(cat)

# shellcheck source=plugins/tmux-titles/scripts/resolve-tmux-target.sh
source "$(dirname "${BASH_SOURCE[0]}")/resolve-tmux-target.sh"

prompt=$(echo "$json" | jq --raw-output '.prompt')

if [[ "$prompt" != /rename\ * ]]; then
    exit 0
fi

name="${prompt#/rename }"

if [ -z "$name" ]; then
    exit 0
fi

tmux rename-window -t "$target" "$name" 2>/dev/null || true
