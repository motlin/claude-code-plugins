formatted_shell_scripts := "plugins/*/scripts/*.sh test/*.sh test/lib/*.sh install-local.sh"
shellcheck_scripts := `plugins/build/scripts/list-shell-files`

codex_marketplace := "motlin-claude-code-plugins"

# `just --list --unsorted`
[group('default')]
default:
    @just --list --unsorted

# Install pinned tools
[group('setup')]
install:
    mise install

# ✓ Run automated tests for plugin hooks
test: install
    ./test/run-tests.sh

# Measure plugins/code and plugins/markdown-tasks unittest coverage into coverage/lcov.info, the report coverage_baseline.py reads
coverage: install
    coverage erase
    coverage run --branch --source=plugins/code/scripts -m unittest discover -s plugins/code/tests
    coverage run --append --branch --source=plugins/markdown-tasks/scripts -m unittest discover -s plugins/markdown-tasks/tests
    coverage lcov -o coverage/lcov.info

# Run shellcheck, markdownlint, and yamllint
lint: install
    shellcheck --external-sources {{ shellcheck_scripts }}
    markdownlint-cli2
    yamllint --strict .

# Check shell script formatting with shfmt
format: install
    pre-commit run just-fmt --all-files
    shfmt -d -i 4 -ci {{ formatted_shell_scripts }}
    oxfmt-next-line --check

# Run configured pre-commit hooks on every tracked file
pre-commit: install
    pre-commit run --all-files

# Run all pre-commit checks
[arg("quick", long, value="true", help="Skip tests")]
verify quick="": format lint pre-commit
    {{ if quick != "true" { "just test" } else { "true" } }}
    @echo "All pre-commit checks passed!"

# Deprecated alias for `verify`
[arg("quick", long, value="true", help="Skip tests")]
precommit quick="": (verify quick)

# Refresh one Codex plugin from the local marketplace and clear its cached copy
[arg("PLUGIN", long="plugin", help="Plugin name")]
codex-reinstall PLUGIN:
    codex plugin remove "{{ PLUGIN }}@{{ codex_marketplace }}"
    codex plugin add "{{ PLUGIN }}@{{ codex_marketplace }}"

# 🚀 Create a new release with version bump, commit, tag, and push
[arg("VERSION", long="version", help="Release version")]
release VERSION:
    @if [[ "{{ VERSION }}" =~ ^v ]]; then echo "Error: version should not start with 'v' (use '0.18.2' not 'v0.18.2')"; exit 1; fi
    @if ! [[ "{{ VERSION }}" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; then echo "Error: invalid version format '{{ VERSION }}' (expected X.Y.Z)"; exit 1; fi
    sed -i '' 's/"version": "[^"]*"/"version": "{{ VERSION }}"/' .claude-plugin/marketplace.json
    find plugins -path '*/.claude-plugin/plugin.json' -exec sed -i '' 's/"version": "[^"]*"/"version": "{{ VERSION }}"/' {} \;
    find plugins -path '*/.codex-plugin/plugin.json' -exec sed -i '' 's/"version": "[^"]*"/"version": "{{ VERSION }}"/' {} \;
    git add .claude-plugin/marketplace.json plugins/*/.claude-plugin/plugin.json plugins/*/.codex-plugin/plugin.json
    git commit --message "Bump version to {{ VERSION }}."
    git tag v{{ VERSION }}
    git push && git push --tags
