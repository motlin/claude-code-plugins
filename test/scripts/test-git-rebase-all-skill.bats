#!/usr/bin/env bats

setup() {
    PROJECT_ROOT="$(command cd "$BATS_TEST_DIRNAME/../.." && pwd)"
    # shellcheck source=test/lib/doc-text-helpers.sh
    source "$PROJECT_ROOT/test/lib/doc-text-helpers.sh"
    IFS= read -r -d '' SKILL_TEXT <"$PROJECT_ROOT/plugins/git/skills/rebase-all/SKILL.md" || true
}

@test "rebase-all skill runs the replay-then-rebase script and asks before delete-merged" {
    # git-all chains delete-merged, which deletes remote branches without asking.
    assert_never_says "rebase-all SKILL.md" "$SKILL_TEXT" "scripts/git-all"

    assert_says "rebase-all SKILL.md" "$SKILL_TEXT" "<plugin-root>/scripts/rebase-all"
    assert_says "rebase-all SKILL.md" "$SKILL_TEXT" "Ask the user before running"
    assert_says "rebase-all SKILL.md" "$SKILL_TEXT" "replay-all"
}

# The rebase scripts default UPSTREAM_REMOTE to upstream, so in a repo with only
# origin they fail at fetch unless the skill passes the override.
@test "git-rebase and rebase-all skills pass UPSTREAM_REMOTE=origin when upstream is missing" {
    IFS= read -r -d '' rebase_text <"$PROJECT_ROOT/plugins/git/skills/git-rebase/SKILL.md" || true
    # shellcheck disable=SC2016
    rule='When the repository has no `upstream` remote, pass `UPSTREAM_REMOTE=origin`, and suggest adding `export UPSTREAM_REMOTE=origin` to the project'\''s `.envrc`.'

    assert_says "rebase-all SKILL.md" "$SKILL_TEXT" "$rule"
    assert_says "git-rebase SKILL.md" "$rebase_text" "$rule"
    assert_never_says "git-rebase SKILL.md" "$rebase_text" "environment overrides"
}
