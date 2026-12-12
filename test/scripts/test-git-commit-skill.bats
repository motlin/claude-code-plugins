#!/usr/bin/env bats

setup() {
    PROJECT_ROOT="$(command cd "$BATS_TEST_DIRNAME/../.." && pwd)"
    # shellcheck source=test/lib/doc-text-helpers.sh
    source "$PROJECT_ROOT/test/lib/doc-text-helpers.sh"
    IFS= read -r -d '' SKILL_TEXT <"$PROJECT_ROOT/plugins/git/skills/commit/SKILL.md" || true
}

@test "commit skill repairs commits with a new or fixup commit, never an amend after a hook failure" {
    assert_says "commit SKILL.md" "$SKILL_TEXT" "Never run \`git commit --amend\`"
    assert_says "commit SKILL.md" "$SKILL_TEXT" "git commit --fixup <sha>"
}
