#!/usr/bin/env bats

# One subprocess smoke test per markdown-tasks script, proving the command-line
# wiring: argument parsing, exit codes, stdout and the file left behind. The task
# logic itself is covered in process by plugins/markdown-tasks/tests.

setup() {
  PROJECT_ROOT="$(command cd "$BATS_TEST_DIRNAME/../.." && pwd)"
  SCRIPTS_DIR="$PROJECT_ROOT/plugins/markdown-tasks/scripts"
  LLM_DIR="$BATS_TEST_TMPDIR/.llm"
  TODO="$LLM_DIR/todo.md"
  mkdir -p "$LLM_DIR"
  unset CLAUDE_CODE_SESSION_ID
  TODAY="$(date +%Y-%m-%d)"
}

@test "task_mark.py marks the chosen task, prints it, and exits 1 on a refusal" {
  printf -- '- [ ] First task\n- [ ] Second task\n      Second context\n' >"$TODO"

  run python "$SCRIPTS_DIR/task_mark.py" "$TODO" --index 2 --marker='>'
  [ "$status" -eq 0 ]
  [ "$output" = "$(printf -- '- [>] Second task\n      Second context')" ]
  [ "$(cat "$TODO")" = "$(printf -- '- [ ] First task\n- [>] Second task\n      Second context')" ]

  run python "$SCRIPTS_DIR/task_mark.py" "$TODO" --marker='!'
  [ "$status" -eq 1 ]
  [ "$output" = "Error: --reason is required with --marker='!' so the next attempt knows what failed" ]
}

@test "task_get.py prints the selected tasks and exits 1 out of range" {
  printf -- '- [x] Done task\n- [ ] First task\n      First context\n- [ ] Second task\n' >"$TODO"

  run python "$SCRIPTS_DIR/task_get.py" "$TODO" --range 1-2
  [ "$status" -eq 0 ]
  [ "$output" = "$(printf -- '- [ ] First task\n      First context\n\n- [ ] Second task')" ]

  run python "$SCRIPTS_DIR/task_get.py" "$TODO" --index 3
  [ "$status" -eq 1 ]
  [ "$output" = "Error: --index 3 is out of range; 2 incomplete tasks" ]
}

@test "task_add.py appends the task, prints it, and exits 1 without a description" {
  printf -- '- [ ] First task\n' >"$TODO"

  run python "$SCRIPTS_DIR/task_add.py" "$TODO" "$(printf 'Second task\n  Second context')"
  [ "$status" -eq 0 ]
  [ "$output" = "$(printf -- '- [ ] Second task\n  Second context')" ]
  [ "$(cat "$TODO")" = "$(printf -- '- [ ] First task\n\n- [ ] Second task\n  Second context')" ]

  run python "$SCRIPTS_DIR/task_add.py" "$TODO"
  [ "$status" -eq 1 ]
  [ "$output" = "$(printf 'usage: task_add.py [-h] filename description\ntask_add.py: error: the following arguments are required: description')" ]
}

@test "task_unblock.py recovers blocked tasks and exits 1 without the directory" {
  printf -- '- [x] Finished task\n- [!] Blocked task\n' >"$LLM_DIR/2025-11-19-todo.md"

  run python "$SCRIPTS_DIR/task_unblock.py" "$LLM_DIR"
  [ "$status" -eq 0 ]
  [ "$output" = "$(printf -- '%s\n  - [!] Blocked task\nTotal: 1 blocked task recovered into %s' \
    "$LLM_DIR/2025-11-19-todo.md: 1 blocked task" "$TODO")" ]
  [ "$(cat "$TODO")" = "$(printf -- '- [ ] Blocked task\n  Recovered %s' "$TODAY")" ]

  run python "$SCRIPTS_DIR/task_unblock.py" "$BATS_TEST_TMPDIR/missing"
  [ "$status" -eq 1 ]
}

@test "task_archive.py archives the list and exits 1 without an argument" {
  printf -- '- [x] Finished task\n- [!] Blocked task\n' >"$TODO"

  run python "$SCRIPTS_DIR/task_archive.py" "$TODO"
  [ "$status" -eq 0 ]
  [ "$output" = "$(printf -- 'Archived to: %s\nCarried forward: 1 blocked task' "$LLM_DIR/$TODAY-todo.md")" ]
  [ "$(cat "$TODO")" = "- [!] Blocked task" ]
  [ "$(cat "$LLM_DIR/$TODAY-todo.md")" = "- [x] Finished task" ]

  run python "$SCRIPTS_DIR/task_archive.py"
  [ "$status" -eq 1 ]
  [ "$output" = "Usage: task_archive.py <filename>" ]
}
