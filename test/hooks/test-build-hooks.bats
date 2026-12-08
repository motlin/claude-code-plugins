#!/usr/bin/env bats

setup() {
  PROJECT_ROOT="$(command cd "$BATS_TEST_DIRNAME/../.." && pwd)"

  # A plugin root whose battery check always passes, so the hook reaches the
  # git-test lookup on any machine.
  plugin_root="$BATS_TEST_TMPDIR/build-plugin"
  mkdir -p "$plugin_root/scripts"
  cp "$PROJECT_ROOT/plugins/build/scripts/check-test-results.sh" "$plugin_root/scripts/"
  printf '#!/bin/bash\nexit 0\n' >"$plugin_root/scripts/check-battery"
  chmod +x "$plugin_root/scripts/check-battery"

  # A git-test stub that has no result for any commit.
  mock_bin="$BATS_TEST_TMPDIR/bin"
  mkdir -p "$mock_bin"
  printf '#!/bin/bash\necho unknown\n' >"$mock_bin/git-test"
  chmod +x "$mock_bin/git-test"

  repo="$BATS_TEST_TMPDIR/repo"
  git init --quiet "$repo"
  git -C "$repo" -c user.name=Test -c user.email=test@example.com \
    commit --quiet --allow-empty --message "Initial commit."
}

run_stop_hook() {
  run bash -c "cd '$repo' && echo '{}' | env PATH='$mock_bin:$PATH' CLAUDE_PLUGIN_ROOT='$plugin_root' '$plugin_root/scripts/check-test-results.sh' 2>&1"
}

@test "check-test-results.sh warns when HEAD has no git test result" {
  run_stop_hook

  [ "$status" -eq 0 ]
  [ "$output" = " No git test results found for HEAD." ]
}

@test "check-test-results.sh still warns when ciRemoteOnly is false" {
  mkdir -p "$repo/.llm"
  echo '{"ciRemoteOnly": false}' >"$repo/.llm/settings.json"

  run_stop_hook

  [ "$status" -eq 0 ]
  [ "$output" = " No git test results found for HEAD." ]
}

@test "check-test-results.sh stays quiet in remote-only CI mode" {
  mkdir -p "$repo/.llm"
  echo '{"ciRemoteOnly": true}' >"$repo/.llm/settings.json"

  run_stop_hook

  [ "$status" -eq 0 ]
  [ "$output" = "" ]
}

# Every skill that gates on a local `git test run` must defer to the
# ci-remote-only skill, or remote-only repositories get local builds again.
@test "skills that run git test honor remote-only CI mode" {
  run bash -c '
    cd "$1/plugins"
    rg --files-with-matches --glob "*.md" "git test run" | while IFS= read -r file; do
      case "$file" in
        # Burn and upstream-sync gate local-only branches that are never pushed;
        # wip only reports on local branches.
        build/skills/ci-remote-only/* | burn/* | upstream-sync/* | git/skills/wip/*) ;;
        *) grep --quiet --fixed-strings "ci-remote-only" "$file" || echo "$file" ;;
      esac
    done
  ' bash "$PROJECT_ROOT" </dev/null

  [ "$output" = "" ]
}
