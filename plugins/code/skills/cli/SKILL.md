---
name: cli
description: 'CLI guidelines. Use whenever using the Bash tool, which is almost always. Also use when you see "command not found: __zoxide_z" errors.'
---

# CLI Guidelines

- `cd` is replaced with `zoxide`. Use `builtin cd` to change directories; the `command` prefix makes zsh run an external no-op `cd` that leaves the shell where it was. No other command needs a prefix; don't write `command git`.
- Avoid changing directories at all. Instead of `cd <dir> && git <subcommand>`, run `git -C <dir> <subcommand>`.
- Prefer long flag names: `git commit --message`, not `git commit -m`.
- When a mise shim says "No version is set", pin the tool in the project's own `mise.toml` with `mise use <tool>@<version>`, even when the caller is a global script. Never pin it globally with `mise use -g` or an edit to `~/.config/mise/config.toml`.
