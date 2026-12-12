#!/usr/bin/env bats

# Pins the load-bearing phrases of the git plugin's skills. One test per skill,
# each failing with every missing or forbidden phrase listed at once.

setup() {
    PROJECT_ROOT="$(command cd "$BATS_TEST_DIRNAME/../.." && pwd)"
    SKILLS="$PROJECT_ROOT/plugins/git/skills"
    # shellcheck source=test/lib/doc-text-helpers.sh
    source "$PROJECT_ROOT/test/lib/doc-text-helpers.sh"
}

# assert_before <label> <text> <first> <second> passes when both phrases appear and
# <first> occurs before <second>.
assert_before() {
    assert_says_all "$1" "$2" "$3" "$4" || return 1
    local before_first="${2%%"$3"*}" before_second="${2%%"$4"*}"
    ((${#before_first} < ${#before_second})) && return 0
    echo "$1 does not say \"$3\" before: $4"
    return 1
}

@test "git-cleanup skill text" {
    local text readme failed=0
    IFS= read -r -d '' text <"$SKILLS/git-cleanup/SKILL.md" || true
    IFS= read -r -d '' readme <"$PROJECT_ROOT/plugins/git/README.md" || true

    assert_says "git README.md" "$readme" "\`/git:git-cleanup\`" || failed=1

    # "Never switch branches": a checkout during a stopped rebase carries the
    # rebase onto the new branch, and the next --continue commits there.
    assert_says_all "git-cleanup SKILL.md" "$text" \
        "name: git-cleanup" \
        "git:rebase-all" \
        "export UPSTREAM_REMOTE=origin" \
        ".git/info/exclude" \
        "Delete duplicate twins and local merged branches without asking" \
        "Remote branches are different: ask before deleting any." \
        "OFFLINE=true <plugin-root>/scripts/delete-merged" \
        "Never switch branches while a rebase is stopped" \
        "git:clean-worktrees" \
        "never \`--force\`" || failed=1

    # rebase-all skips branches checked out in other worktrees, so removing the
    # worktrees first lets their branches be rebased.
    assert_before "git-cleanup SKILL.md" "$text" "git:clean-worktrees" "Rebase with the \`git:rebase-all\` skill" || failed=1

    [ "$failed" -eq 0 ]
}

@test "commit skill text" {
    local text
    IFS= read -r -d '' text <"$SKILLS/commit/SKILL.md" || true

    assert_says_all "commit SKILL.md" "$text" \
        "Never run \`git commit --amend\`" \
        "git commit --fixup <sha>"
}

@test "rebase and rebase-all skill text" {
    local text rebase_text rule failed=0
    IFS= read -r -d '' text <"$SKILLS/rebase-all/SKILL.md" || true
    IFS= read -r -d '' rebase_text <"$SKILLS/git-rebase/SKILL.md" || true

    # The rebase scripts default UPSTREAM_REMOTE to upstream, so in a repo with
    # only origin they fail at fetch unless the skill passes the override.
    # shellcheck disable=SC2016
    rule='When the repository has no `upstream` remote, pass `UPSTREAM_REMOTE=origin`, and suggest adding `export UPSTREAM_REMOTE=origin` to the project'\''s `.envrc`.'

    assert_says_all "rebase-all SKILL.md" "$text" \
        "<plugin-root>/scripts/rebase-all" \
        "Ask the user before running" \
        "replay-all" \
        "$rule" || failed=1
    assert_says "git-rebase SKILL.md" "$rebase_text" "$rule" || failed=1

    # git-all chains delete-merged, which deletes remote branches without asking.
    assert_never_says "rebase-all SKILL.md" "$text" "scripts/git-all" || failed=1
    assert_never_says "git-rebase SKILL.md" "$rebase_text" "environment overrides" || failed=1

    [ "$failed" -eq 0 ]
}
