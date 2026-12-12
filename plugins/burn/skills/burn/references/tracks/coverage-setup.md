---
name: coverage-setup
applies: lacks-coverage-tool
shard: whole-repo
invokes: "a coverage provider for {paths}, run by its own command and left out of the default test command"
evidence: "The new coverage command's passing output and the report it wrote, the default test command's passing output showing it still runs without coverage, and the line that documents the coverage command."
---

The repository has tests but no coverage provider, so the coverage track has nothing to measure. This run's branch adds one, so the next burn run's coverage track can raise coverage.

Pick the provider that fits the test runner the repository already uses: `@vitest/coverage-v8` for Vitest, with a `just coverage` recipe or a `coverage` package script that runs `vitest run --coverage`; coverage.py for unittest, or pytest-cov for pytest, with a `just coverage` recipe like the `coverage` recipe in this marketplace's own justfile; Go's `-coverprofile`; `cargo tarpaulin`; or JaCoCo in Maven or Gradle. Make it write an LCOV report to `coverage/lcov.info` where the tool can, because `code:test-coverage` finds a `just coverage` recipe that writes it, and add the report directory to `.gitignore`. Commit the dependency and its lockfile change, since the provider now belongs to the repository.

Keep it off by default. The default test command, `git test run` and CI run exactly what they ran before, and coverage runs only when its command is called by name. Configure the provider in the runner's config without enabling it there, for example Vitest's `coverage` block without `enabled: true`.

Document the command where agents look for commands: the repository's `CLAUDE.md` or `AGENTS.md`, or the recipe's doc comment when the `justfile` is where the repository documents its commands. Say what it measures and where it writes the report.

Prove it works: run the coverage command and show that it passes and writes its report, then run the default test command and show that it passes without measuring coverage. Write no new tests here; raising coverage is the coverage track's job. When no provider fits the test runner without a design change, such as a custom runner or tests split across several runners, commit nothing and return a finding with the setup you would build.
