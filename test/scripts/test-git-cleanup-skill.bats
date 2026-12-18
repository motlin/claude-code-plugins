#!/usr/bin/env bats

setup() {
    PROJECT_ROOT="$(command cd "$BATS_TEST_DIRNAME/../.." && pwd)"
    SKILL="$PROJECT_ROOT/plugins/git/skills/git-cleanup/SKILL.md"
    IFS= read -r -d '' SKILL_TEXT <"$SKILL" || true
}

assert_skill_says() {
    [[ "$SKILL_TEXT" == *"$1"* ]] && return 0
    echo "git-cleanup SKILL.md does not say: $1"
    return 1
}

@test "git-cleanup skill is named git-cleanup and listed in the git plugin README" {
    assert_skill_says "name: git-cleanup"

    IFS= read -r -d '' readme <"$PROJECT_ROOT/plugins/git/README.md" || true
    [[ "$readme" == *"\`/git:git-cleanup\`"* ]]
}

@test "git-cleanup skill removes worktrees, then rebases through rebase-all, and keeps its safety rules" {
    assert_skill_says 'export UPSTREAM_REMOTE=origin'
    assert_skill_says ".git/info/exclude"

    # Local merged branches go without asking; remote branches need a yes.
    assert_skill_says "Delete duplicate twins and local merged branches without asking"
    assert_skill_says "Remote branches are different: ask before deleting any."
    assert_skill_says "OFFLINE=true <plugin-root>/scripts/delete-merged"

    # A checkout during a stopped rebase carries the rebase onto the new branch,
    # and the next --continue commits there.
    assert_skill_says "Never switch branches while a rebase is stopped"

    assert_skill_says "never \`--force\`"

    # rebase-all skips branches checked out in other worktrees, so the skill
    # removes worktrees through clean-worktrees on a line above the rebase.
    rebase_phrase="Rebase with the \`git:rebase-all\` skill"
    assert_skill_says "$rebase_phrase"

    # Every line above the one that starts the rebase.
    before_rebase="${SKILL_TEXT%%"$rebase_phrase"*}"
    before_rebase="${before_rebase%$'\n'*}"
    [[ "$before_rebase" == *"git:clean-worktrees"* ]]
}
