#!/bin/bash

set -Eeuo pipefail

# Assertions over the text of a SKILL.md or README, run with shell builtins so a
# test checks many phrases without forking a process per phrase. Read the file
# once with `IFS= read -r -d '' TEXT <file || true` and pass "$TEXT".

# assert_says <label> <text> <phrase> passes when the phrase appears anywhere.
assert_says() {
    [[ "$2" == *"$3"* ]] && return 0
    echo "$1 does not say: $3"
    return 1
}

# assert_never_says <label> <text> <phrase> passes when the phrase is absent.
assert_never_says() {
    [[ "$2" != *"$3"* ]] && return 0
    echo "$1 says: $3"
    return 1
}

# assert_has_line <label> <text> <line> passes when a whole line equals <line>.
assert_has_line() {
    [[ $'\n'"$2"$'\n' == *$'\n'"$3"$'\n'* ]] && return 0
    echo "$1 has no line: $3"
    return 1
}

# assert_has_line_starting <label> <text> <prefix> passes when a line starts with <prefix>.
assert_has_line_starting() {
    [[ $'\n'"$2" == *$'\n'"$3"* ]] && return 0
    echo "$1 has no line starting with: $3"
    return 1
}
