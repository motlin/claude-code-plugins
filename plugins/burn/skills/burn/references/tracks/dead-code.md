---
name: dead-code
applies: not has-dead-code-linter
shard: whole-repo
invokes: "the ecosystem's dead-code linter over {paths}, or code:dead-code {paths} unattended"
evidence: "A linter commit shows the linter passing inside the test command, with its config and the linter line for each removal. A sweep removal cites the detector line reporting it, or dead_code.py refs output with the verdict unreferenced."
---

This track runs only where no dead-code linter gates the repository. A linter in the build keeps dead code out for good, where a sweep is clean only until the next commit, so turn one on when the ecosystem has a reliable one, and sweep only when it does not.

Reliable linters are knip for JavaScript and TypeScript, vulture for Python, `deadcode -test` for Go, and for Rust the compiler's `dead_code` lint denied through `cargo clippy -- -D warnings`, with cargo-machete or cargo udeps for unused dependencies. Add the linter the way the repository adds its other tools, pinned. Configure its entry points, workspaces and framework plugins until it stops reporting live code, record genuine exceptions in its own allowlist, never as suppression comments or a lower strictness, and wire it into the test command so a new unused symbol fails the build. Make it pass by removing what it reports that `code:dead-code` would rate high tier, citing the linter line for each. Commit the configuration and wiring apart from the removals, and run the whole test command before each commit.

When the linter cannot pass without removals that need a decision, such as code only tests use, exported API or framework entry points, still commit the high-tier removals, leave the linter out, and return one design question: the linter config and test-command wiring you would commit, with the candidates it reports.

When the ecosystem has no reliable linter, such as Java, Kotlin or shell, run `code:dead-code` over the whole repository instead, unattended. Commit only high-tier removals that pass the build, type check and tests, one commit per category as the skill describes. Paste each removal's detector line or `refs` output as the evidence. A batch the skill reverted stays reverted: report it, do not try again. Return medium and low candidates as findings, with the removal you would make and the tests that exercise only that code. Drop detectors worth adding: they belong in the dead-code skill, not this repository.
