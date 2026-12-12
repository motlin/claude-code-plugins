#!/usr/bin/env bats

setup() {
    PROJECT_ROOT="$(command cd "$BATS_TEST_DIRNAME/../.." && pwd)"
    PLUGIN_DIR="$PROJECT_ROOT/plugins/orchestration"
    # shellcheck source=test/lib/doc-text-helpers.sh
    source "$PROJECT_ROOT/test/lib/doc-text-helpers.sh"
}

@test "memory-placement skill is registered, discoverable, and sends skill-owned lessons to the plugin source" {
    IFS= read -r -d '' skill <"$PLUGIN_DIR/skills/memory-placement/SKILL.md" || true
    assert_has_line "memory-placement SKILL.md" "$skill" "name: memory-placement"
    assert_says "memory-placement SKILL.md" "$skill" "edit its source in the plugin's git repository"

    # Claude Code loads only the skills plugin.json lists explicitly.
    run jq --exit-status '.skills | index("./skills/memory-placement")' "$PLUGIN_DIR/.claude-plugin/plugin.json"
    [ "$status" -eq 0 ]

    # The orchestration skill loads on startup, so its table is how the memory
    # skill gets discovered before a memory write.
    IFS= read -r -d '' orchestration <"$PLUGIN_DIR/skills/orchestration/SKILL.md" || true
    assert_says "orchestration SKILL.md" "$orchestration" "orchestration:memory-placement"

    IFS= read -r -d '' readme <"$PLUGIN_DIR/README.md" || true
    assert_says "orchestration README" "$readme" "orchestration:memory-placement"
}
