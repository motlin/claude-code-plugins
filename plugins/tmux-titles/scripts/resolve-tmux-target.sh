#!/bin/bash

# Source this to set $target to the window that holds the agent's pane.
# Ends the calling script successfully when there is no such window.

if [ -z "${TMUX:-}" ] || [ -z "${TMUX_PANE:-}" ]; then
    exit 0
fi

target=$(tmux display-message -p -t "$TMUX_PANE" "#{session_id}:#{window_id}" 2>/dev/null || echo "")
if [ -z "$target" ]; then
    exit 0
fi
