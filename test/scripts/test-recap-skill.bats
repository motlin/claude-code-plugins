#!/usr/bin/env bats

setup() {
    PROJECT_ROOT="$(command cd "$BATS_TEST_DIRNAME/../.." && pwd)"
    PLUGIN_DIR="$PROJECT_ROOT/plugins/recap"
    # shellcheck source=test/lib/doc-text-helpers.sh
    source "$PROJECT_ROOT/test/lib/doc-text-helpers.sh"
    IFS= read -r -d '' SKILL_TEXT <"$PLUGIN_DIR/skills/recap/SKILL.md" || true
    IFS= read -r -d '' README_TEXT <"$PLUGIN_DIR/README.md" || true
}

# Every link line is either the None fallback or "🔗 [label](url)". A bare URL is
# not reliably autolinked by every response renderer, so it can render as
# unclickable text. A line must open with "[" right after the emoji, so a bare
# URL anywhere before the link fails too.
assert_link_lines_are_markdown() {
    local line bad=()
    while IFS= read -r line; do
        case "$line" in
            "🔗 None" | "🔗 ["*"]("*")") ;;
            "🔗 "*) bad+=("$line") ;;
        esac
    done <<<"$2"
    [ "${#bad[@]}" -eq 0 ] && return 0
    printf '%s link line is not a Markdown link: %s\n' "$1" "${bad[@]}"
    return 1
}

@test "recap docs write every link line as a Markdown link" {
    assert_link_lines_are_markdown "recap SKILL.md" "$SKILL_TEXT"
    assert_link_lines_are_markdown "recap README" "$README_TEXT"
    assert_says "recap SKILL.md" "$SKILL_TEXT" "[short label](URL)"
}

@test "recap SKILL.md keeps the two-line footer contract with its None fallback" {
    assert_has_line_starting "recap SKILL.md" "$SKILL_TEXT" "📌 "
    assert_has_line_starting "recap SKILL.md" "$SKILL_TEXT" "🔗 "
    assert_has_line "recap SKILL.md" "$SKILL_TEXT" "🔗 None"
}
