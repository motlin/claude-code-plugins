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
