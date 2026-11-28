#!/usr/bin/env bats

setup() {
    PROJECT_ROOT="$(command cd "$BATS_TEST_DIRNAME/../.." && pwd)"
    STUBS="$BATS_TEST_TMPDIR/stubs"
    mkdir -p "$STUBS"

    openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$BATS_TEST_TMPDIR/private_key.pem" 2>/dev/null
    openssl pkey -in "$BATS_TEST_TMPDIR/private_key.pem" -pubout -out "$BATS_TEST_TMPDIR/public_key.pem"

    cat >"$STUBS/op" <<EOF
#!/usr/bin/env bash
case "\$*" in
    "item get example-bot GitHub App --format json")
        printf '{"id":"item123","vault":{"id":"vault456","name":"Example Vault"}}\n' ;;
    "item get item123 --vault vault456 --fields label=app_id") printf '12345\n' ;;
    "item get item123 --vault vault456 --fields label=installation_id") printf '67890\n' ;;
    "read op://vault456/item123/private_key") cat "$BATS_TEST_TMPDIR/private_key.pem" ;;
    *) printf 'unexpected op call: %s\n' "\$*" >&2; exit 1 ;;
esac
EOF

    cat >"$STUBS/curl" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$@" >"$BATS_TEST_TMPDIR/curl-args"
printf '{"token":"ghs_example","expires_at":"2026-01-01T00:00:00Z"}\n'
EOF
    chmod +x "$STUBS/op" "$STUBS/curl"
}

base64url_decode() {
    local value="$1"
    value="$(printf '%s' "$value" | tr '_-' '/+')"
    while [ $((${#value} % 4)) -ne 0 ]; do value="$value="; done
    printf '%s' "$value" | openssl base64 -d -A
}

@test "github-app-token prints an installation token requested with a JWT signed by the app key" {
    run env PATH="$STUBS:$PATH" "$PROJECT_ROOT/plugins/github/scripts/github-app-token" "example-bot GitHub App"

    [ "$status" -eq 0 ]
    [ "$output" = "ghs_example" ]

    mapfile -t curl_args <"$BATS_TEST_TMPDIR/curl-args"
    [ "${curl_args[-1]}" = "https://api.github.com/app/installations/67890/access_tokens" ]

    local authorization jwt header payload signature
    authorization="$(printf '%s\n' "${curl_args[@]}" | grep '^Authorization: Bearer ')"
    jwt="${authorization#Authorization: Bearer }"
    IFS=. read -r header payload signature <<<"$jwt"

    [ "$(base64url_decode "$header")" = '{"alg":"RS256","typ":"JWT"}' ]
    [[ "$(base64url_decode "$payload")" == *'"iss":"12345"'* ]]

    base64url_decode "$signature" >"$BATS_TEST_TMPDIR/signature"
    printf '%s.%s' "$header" "$payload" |
        openssl dgst -sha256 -verify "$BATS_TEST_TMPDIR/public_key.pem" -signature "$BATS_TEST_TMPDIR/signature"
}

@test "github-app-token rejects a missing item argument" {
    run "$PROJECT_ROOT/plugins/github/scripts/github-app-token"

    [ "$status" -eq 2 ]
    [[ "$output" == *"Usage: github-app-token <1password-item>"* ]]
}
