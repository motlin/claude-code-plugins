#!/usr/bin/env bats

setup() {
  load '../lib/hook-helpers.sh'
  PROJECT_ROOT="$(command cd "$BATS_TEST_DIRNAME/../.." && pwd)"
}

@test "update-for-tool-hook.sh exits early when TMUX not set" {
  unset TMUX TMUX_PANE || true
  test_json=$(create_test_json "/tmp/test" "Bash")
  run bash -c "echo '$test_json' | '$PROJECT_ROOT/plugins/tmux-titles/scripts/update-for-tool-hook.sh'"
  [ "$status" -eq 0 ]
}

@test "update-for-tool-hook.sh accepts Codex hook fields" {
  mock_bin="$BATS_TEST_TMPDIR/tmux-bin"
  mkdir -p "$mock_bin"
  cat >"$mock_bin/tmux" <<'EOF'
#!/bin/bash
if [ "$1" = "display-message" ]; then
  echo '@test-session:@test-window'
else
  printf '%s\n' "$*" >"$TMUX_TEST_LOG"
fi
EOF
  chmod +x "$mock_bin/tmux"
  test_json=$(create_codex_test_json "/home/user/projects/codex-app" "Bash")
  run env \
    PATH="$mock_bin:$PATH" \
    TMUX="test" \
    TMUX_PANE="%0" \
    TMUX_TEST_LOG="$BATS_TEST_TMPDIR/tmux.log" \
    bash -c "echo '$test_json' | '$PROJECT_ROOT/plugins/tmux-titles/scripts/update-for-tool-hook.sh'"
  [ "$status" -eq 0 ]
  [ "$(cat "$BATS_TEST_TMPDIR/tmux.log")" = \
    'set-option -wq -t @test-session:@test-window @claude_indicator $' ]
}

@test "every script acts on the window that holds the agent's pane" {
  mock_bin="$BATS_TEST_TMPDIR/tmux-bin"
  mkdir -p "$mock_bin"
  cat >"$mock_bin/tmux" <<'EOF'
#!/bin/bash
if [ "$1" = "display-message" ]; then
  echo '@test-session:@test-window'
else
  printf '%s\n' "$*" >>"$TMUX_TEST_LOG"
fi
EOF
  chmod +x "$mock_bin/tmux"
  test_json=$(create_test_json "/test/directory" "Bash" '{"prompt": "/rename test-name"}')
  for script in update-tmux-title.sh rename-tmux-window.sh clear-tmux-title.sh; do
    env \
      PATH="$mock_bin:$PATH" \
      TMUX="test" \
      TMUX_PANE="%0" \
      TMUX_TEST_LOG="$BATS_TEST_TMPDIR/tmux.log" \
      "$PROJECT_ROOT/plugins/tmux-titles/scripts/$script" "✻" <<<"$test_json"
  done
  [ "$(cat "$BATS_TEST_TMPDIR/tmux.log")" = \
    'set-option -wq -t @test-session:@test-window @claude_indicator ✻
rename-window -t @test-session:@test-window test-name
set-option -wqu -t @test-session:@test-window @claude_indicator' ]
}

@test "update-for-tool-hook.sh exits early when TMUX_PANE not set" {
  test_json=$(create_test_json "/tmp/test" "Bash")
  run env -u TMUX_PANE TMUX="test" \
    bash -c "echo '$test_json' | '$PROJECT_ROOT/plugins/tmux-titles/scripts/update-for-tool-hook.sh'"
  [ "$status" -eq 0 ]
}

@test "update-tmux-title.sh exits early when TMUX not set" {
  unset TMUX TMUX_PANE || true
  test_json=$(create_test_json "/tmp/test")
  run bash -c "echo '$test_json' | '$PROJECT_ROOT/plugins/tmux-titles/scripts/update-tmux-title.sh' '✻'"
  [ "$status" -eq 0 ]
}

@test "update-tmux-title.sh exits early when TMUX_PANE not set" {
  test_json=$(create_test_json "/tmp/test")
  run env -u TMUX_PANE TMUX="test" \
    bash -c "echo '$test_json' | '$PROJECT_ROOT/plugins/tmux-titles/scripts/update-tmux-title.sh' '✻'"
  [ "$status" -eq 0 ]
}

@test "update-for-tool-hook.sh recognizes Bash tool icon" {
  test_json=$(create_test_json "/tmp/test" "Bash")
  temp_script=$(mktemp)
  cat > "$temp_script" << 'EOF'
#!/bin/bash
set -Eeuo pipefail
json=$(cat)
tool_name=$(echo "$json" | jq --raw-output '.tool_name')
case "$tool_name" in
  Bash)
    echo "bash_icon"
    ;;
  *)
    echo "other_icon"
    ;;
esac
EOF
  chmod +x "$temp_script"
  run bash -c "echo '$test_json' | '$temp_script'"
  rm "$temp_script"
  [[ "$output" =~ "bash_icon" ]]
}

@test "update-for-tool-hook.sh recognizes Edit tool icon" {
  test_json=$(create_test_json "/tmp/test" "Edit")
  temp_script=$(mktemp)
  cat > "$temp_script" << 'EOF'
#!/bin/bash
set -Eeuo pipefail
json=$(cat)
tool_name=$(echo "$json" | jq --raw-output '.tool_name')
case "$tool_name" in
  Create|Edit|Write|MultiEdit)
    echo "edit_icon"
    ;;
  *)
    echo "other_icon"
    ;;
esac
EOF
  chmod +x "$temp_script"
  run bash -c "echo '$test_json' | '$temp_script'"
  rm "$temp_script"
  [[ "$output" =~ "edit_icon" ]]
}

@test "update-for-tool-hook.sh recognizes Read tool icon" {
  test_json=$(create_test_json "/tmp/test" "Read")
  temp_script=$(mktemp)
  cat > "$temp_script" << 'EOF'
#!/bin/bash
set -Eeuo pipefail
json=$(cat)
tool_name=$(echo "$json" | jq --raw-output '.tool_name')
case "$tool_name" in
  Read)
    echo "read_icon"
    ;;
  *)
    echo "other_icon"
    ;;
esac
EOF
  chmod +x "$temp_script"
  run bash -c "echo '$test_json' | '$temp_script'"
  rm "$temp_script"
  [[ "$output" =~ "read_icon" ]]
}

@test "hook script extracts cwd from JSON" {
  test_json=$(create_test_json "/home/user/projects/my-app")
  temp_script=$(mktemp)
  cat > "$temp_script" << 'EOF'
#!/bin/bash
set -Eeuo pipefail
json=$(cat)
cwd=$(echo "$json" | jq --raw-output '.cwd')
echo "cwd:$cwd"
EOF
  chmod +x "$temp_script"
  run bash -c "echo '$test_json' | '$temp_script'"
  rm "$temp_script"
  [[ "$output" =~ "cwd:/home/user/projects/my-app" ]]
}

@test "rename-tmux-window.sh exits early when TMUX not set" {
  unset TMUX TMUX_PANE || true
  test_json=$(create_test_json "/tmp/test" "TestTool" '{"prompt": "/rename my-project"}')
  run bash -c "echo '$test_json' | '$PROJECT_ROOT/plugins/tmux-titles/scripts/rename-tmux-window.sh'"
  [ "$status" -eq 0 ]
}

@test "rename-tmux-window.sh exits early when TMUX_PANE not set" {
  test_json=$(create_test_json "/tmp/test" "TestTool" '{"prompt": "/rename my-project"}')
  run env -u TMUX_PANE TMUX="test" \
    bash -c "echo '$test_json' | '$PROJECT_ROOT/plugins/tmux-titles/scripts/rename-tmux-window.sh'"
  [ "$status" -eq 0 ]
}

@test "rename-tmux-window.sh exits early for non-rename prompt" {
  test_json=$(create_test_json "/tmp/test" "TestTool" '{"prompt": "fix the bug"}')
  run env TMUX="test" TMUX_PANE="%0" \
    bash -c "echo '$test_json' | '$PROJECT_ROOT/plugins/tmux-titles/scripts/rename-tmux-window.sh'"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "rename-tmux-window.sh extracts name from prompt" {
  test_json=$(create_test_json "/tmp/test" "TestTool" '{"prompt": "/rename my-project"}')
  temp_script=$(mktemp)
  cat > "$temp_script" << 'EOF'
#!/bin/bash
set -Eeuo pipefail
json=$(cat)
prompt=$(echo "$json" | jq --raw-output '.prompt')
name=$(echo "$prompt" | sed 's|^/rename ||')
echo "name:$name"
EOF
  chmod +x "$temp_script"
  run bash -c "echo '$test_json' | '$temp_script'"
  rm "$temp_script"
  [[ "$output" =~ "name:my-project" ]]
}

@test "tmux escape code format is correct" {
  test_json=$(create_test_json "/home/user/projects/my-app")
  temp_script=$(mktemp)
  cat > "$temp_script" << 'EOF'
#!/bin/bash
set -Eeuo pipefail
indicator="${1:-}"
json=$(cat)
cwd=$(echo "$json" | jq --raw-output '.cwd')
dir_name=$(basename "$cwd")
printf '\033k%s %s\033\\' "$indicator" "$dir_name"
EOF
  chmod +x "$temp_script"
  run bash -c "echo '$test_json' | '$temp_script' '✓'"
  rm "$temp_script"
  [[ "$output" =~ "✓ my-app" ]]
}

@test "require-no-herdr.sh stays quiet outside herdr" {
  test_json=$(create_test_json "/tmp/test")
  run env -u HERDR_ENV bash -c "echo '$test_json' | '$PROJECT_ROOT/plugins/tmux-titles/scripts/require-no-herdr.sh'"
  [ "$status" -eq 0 ]
  [ -z "$output" ]
}

@test "require-no-herdr.sh reports a blocking error inside herdr" {
  test_json=$(create_test_json "/tmp/test")
  run env HERDR_ENV=1 \
    bash -c "echo '$test_json' | '$PROJECT_ROOT/plugins/tmux-titles/scripts/require-no-herdr.sh'"
  [ "$status" -eq 2 ]
  [[ "$output" == *"tmux-titles"* ]]
  [[ "$output" == *"CLAUDE_CODE_DISABLE_TERMINAL_TITLE"* ]]
}

@test "SessionStart fires the herdr guard before any title hook inside herdr" {
  hooks_json="$PROJECT_ROOT/plugins/tmux-titles/hooks/hooks.json"
  hook_command=$(jq --raw-output '.hooks.SessionStart[0].hooks[0].command' "$hooks_json")
  [ "$hook_command" = "\"\${CLAUDE_PLUGIN_ROOT}/scripts/require-no-herdr.sh\"" ]

  test_json=$(create_test_json "/tmp/test")
  run env CLAUDE_PLUGIN_ROOT="$PROJECT_ROOT/plugins/tmux-titles" HERDR_ENV=1 \
    bash -c "echo '$test_json' | $hook_command"
  [ "$status" -eq 2 ]
  expected_output=$(cat <<'EOF'
tmux-titles is running inside herdr, where it breaks agent status reporting.

The plugin sets CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1 and writes its own terminal
title. herdr reads that title to tell a working Claude agent from an idle one --
a braille spinner means working, U+2733 means idle -- so every pane reports idle
and the sidebar stays green while Claude works.

Disable tmux-titles, or run Claude outside herdr.
EOF
)
  [ "$output" = "$expected_output" ]
}
