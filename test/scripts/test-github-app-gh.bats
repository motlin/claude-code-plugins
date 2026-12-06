#!/usr/bin/env bats

setup() {
    PROJECT_ROOT="$(command cd "$BATS_TEST_DIRNAME/../.." && pwd)"
    STUBS="$BATS_TEST_TMPDIR/stubs"
    mkdir -p "$STUBS"

    cat >"$STUBS/gh" <<STUB
#!/usr/bin/env bash
printf 'GH_TOKEN=%s args=%s\n' "\${GH_TOKEN-unset}" "\$*" >"$BATS_TEST_TMPDIR/gh-call"
printf 'gh output\n'
STUB
    chmod +x "$STUBS/gh"
}

stub_token_script() {
    mkdir -p "$BATS_TEST_TMPDIR/plugin/scripts"
    cp "$PROJECT_ROOT/plugins/github/scripts/github-app-gh" "$BATS_TEST_TMPDIR/plugin/scripts/"
    printf '#!/usr/bin/env bash\n%s\n' "$1" >"$BATS_TEST_TMPDIR/plugin/scripts/github-app-token"
    chmod +x "$BATS_TEST_TMPDIR/plugin/scripts/github-app-token"
}

@test "github-app-gh runs gh with the app's installation token" {
    stub_token_script 'printf "ghs_example\n"'

    run env PATH="$STUBS:$PATH" GH_TOKEN=user_token "$BATS_TEST_TMPDIR/plugin/scripts/github-app-gh" "example-bot GitHub App" api -X POST repos/o/r/pulls/1/comments/2/replies

    [ "$status" -eq 0 ]
    [ "$output" = "gh output" ]
    [ "$(cat "$BATS_TEST_TMPDIR/gh-call")" = "GH_TOKEN=ghs_example args=api -X POST repos/o/r/pulls/1/comments/2/replies" ]
}

@test "github-app-gh never runs gh when the token cannot be minted" {
    stub_token_script 'echo "authorization timeout" >&2; exit 1'

    run env PATH="$STUBS:$PATH" "$BATS_TEST_TMPDIR/plugin/scripts/github-app-gh" "example-bot GitHub App" api repos/o/r

    [ "$status" -ne 0 ]
    [[ "$output" == *"authorization timeout"* ]]
    [ ! -e "$BATS_TEST_TMPDIR/gh-call" ]
}

@test "github-app-gh never runs gh when the token is empty" {
    stub_token_script 'exit 0'

    run env PATH="$STUBS:$PATH" "$BATS_TEST_TMPDIR/plugin/scripts/github-app-gh" "example-bot GitHub App" api repos/o/r

    [ "$status" -ne 0 ]
    [ ! -e "$BATS_TEST_TMPDIR/gh-call" ]
}

@test "github-app-gh rejects a missing gh command" {
    run "$PROJECT_ROOT/plugins/github/scripts/github-app-gh" "example-bot GitHub App"

    [ "$status" -eq 2 ]
    [[ "$output" == *"Usage: github-app-gh <1password-item> <gh-args>..."* ]]
}
