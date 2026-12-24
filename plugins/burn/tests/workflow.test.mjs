import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {test} from "node:test";

const SCRIPT = readFileSync(new URL("../scripts/burn-workflow.js", import.meta.url), "utf8");
const AsyncFunction = Object.getPrototypeOf(async () => {}).constructor;

const run = (track, shard, alone = false) => (
{
	track,
	shard,
	invokes: `${track} {level} {paths}`,
	evidence: `EVIDENCE-RULE-${track}`,
	instructions: `INSTRUCTIONS-${track}`,
	alone,
});

const BASE_ARGS =
{
	repo: "/repo",
	base: "abc123",
	date: "2000-01-01",
	runDir: "/repo/.llm/burn/2000-01-01",
	worktreeRoot: "/worktrees",
	ledger: "/plugin/scripts/ledger.py",
	reportTemplate: "/plugin/skills/burn/references/report-template.md",
	testCommand: "just test",
	gitTest: false,
	tier:
	{
		runs: 3,
		effort: "high",
		votes: 1,
	},
	runs: [run("code-review", "src/a"), run("code-review", "src/b"), run("coverage", "src/a")],
	dismissed: [],
};

const finding = (path, symbol) => (
{
	path,
	symbol,
	title: `Fix ${symbol}`,
	details: `details ${symbol}`,
});

const committed = (findings = []) => (
{
	committed: true,
	summary: "fixed things",
	evidence: ["test output"],
	diffStat: "1 file changed",
	changesTests: false,
	findings,
});

const empty = (findings = []) => (
{
	...committed(findings),
	committed: false,
	diffStat: "",
});

const upheld = () => (
{
	refuted: false,
	reason: "sound",
});

const idea = (recommend = "keep") => (
{
	committed: true,
	recommend,
	rationale: `RATIONALE-${recommend}`,
	alternative: "ALTERNATIVE",
	summary: "built the idea",
	evidence: ["idea test output"],
	diffStat: "2 files changed",
	changesTests: false,
});

const passed = () => (
{
	passed: true,
	output: "ok",
	untracked: [],
});

const removed = (branchDeleted = false) => (
{
	worktreeRemoved: true,
	branchDeleted,
});

// Runs the workflow script with stubbed hooks. `responders` maps a label (or
// label prefix ending in ':') to a function returning the agent's result.
async function runWorkflow(args, responders)
{
	const calls = [];
	const phases = [];
	const exportsBox = {};
	const all =
	{
		"track:": () => committed(),
		"idea:": () => idea(),
		"verify:": upheld,
		"gate:": passed,
		"cleanup:": () => removed(),
		line: () => (
		{
			included: ["included-by-agent"],
			left: [],
			passed: true,
		}),
		"rank-and-report": () => (
		{
			ranked: ["ranked-by-agent"],
			reportPath: "/repo/.llm/burn/2000-01-01/REPORT.md",
		}),
		...responders,
	};
	const agent = async (prompt, opts) =>
	{
		calls.push(
			{
				label: opts.label,
				effort: opts.effort,
				prompt,
			},
		);
		const key = Object.keys(all).find((k) => (k.endsWith(":") ? opts.label.startsWith(k) : opts.label === k));
		if (!key) return "ok";
		return all[key](opts.label);
	};
	const parallel = async (thunks) => Promise.all(thunks.map((t) => t().catch(() => null)));
	const body = SCRIPT.replace("export const meta =", "__exports.meta =");
	const fn = new AsyncFunction("agent", "parallel", "phase", "log", "args", "__exports", body);
	const result = await fn(
		agent,
		parallel,
		(t) => phases.push(t),
		() => {},
		args,
		exportsBox,
	);
	return {
		result,
		calls,
		phases,
		meta: exportsBox.meta,
	};
}

const NO_ASK =
	"The user is away until the run ends: ask them nothing, and decide anything you would have asked about yourself.";

const NO_STASH =
	"Never run `git stash`: refs/stash is shared by every worktree of the repository, so another agent's pop would take your changes. To set work aside, make a WIP commit on a branch you own, or write `git diff` to a file in your scratchpad.";
const TAIL = `${NO_ASK}\n\n${NO_STASH}`;

const labels = (calls, prefix) => calls.filter((c) => c.label.startsWith(prefix)).map((c) => c.label);
const prompt = (calls, label) => calls.find((c) => c.label === label).prompt;

test("each run gets its branch, verify votes and a gate; kept worktrees are removed after the report, branches stay", async () =>
{
	const {result, calls, phases, meta} = await runWorkflow(
		{
			...BASE_ARGS,
			tier:
			{
				runs: 3,
				effort: "high",
				votes: 2,
			},
		},
		{
			"track:": (label) =>
				label === "track:code-review-src-a"
					?
						{
							...committed(),
							afterKept: ["delete ~/memory/a.md"],
						}
					: committed(),
		},
	);

	assert.deepEqual(
		calls.filter((c) => c.label.startsWith("after-kept:")).map((c) => [c.label, c.prompt]),
		[
			[
				"after-kept:code-review-src-a",
				"The burn branch burn/2000-01-01/code-review-src-a in /repo passed verification and the test gate. Carry out these steps its track deferred until now, then report which you completed. Do not touch the branch or /repo.\n- delete ~/memory/a.md\n\n" +
					TAIL,
			],
		],
	);

	assert.deepEqual(
		result,
		{
			ranked: ["ranked-by-agent"],
			report: "/repo/.llm/burn/2000-01-01/REPORT.md",
			outcomes: [
				{
					branch: "burn/2000-01-01/code-review-src-a",
					status: "kept",
					tested: true,
				},
				{
					branch: "burn/2000-01-01/code-review-src-b",
					status: "kept",
					tested: true,
				},
				{
					branch: "burn/2000-01-01/coverage-src-a",
					status: "kept",
					tested: true,
				},
			],
			line:
			{
				branch: "burn/2000-01-01/line",
				included: ["included-by-agent"],
				left: [],
				passed: true,
			},
			notLaunched: [],
		},
	);
	const line = prompt(calls, "line");
	assert.match(
		line,
		/worktree add \/worktrees\/repo-burn-2000-01-01-line -b burn\/2000-01-01\/line abc123`[\s\S]*- burn\/2000-01-01\/code-review-src-a\n- burn\/2000-01-01\/code-review-src-b\n- burn\/2000-01-01\/coverage-src-a\n/,
	);
	assert.match(line, /`git bisect start <tip> abc123`[\s\S]*`git bisect run just test`/);
	assert.match(line, /Never edit a commit to make the line pass/);
	assert.match(prompt(calls, "rank-and-report"), /"line": \{\n\s*"branch": "burn\/2000-01-01\/line"/);
	assert.deepEqual(labels(calls, "cleanup:line"), ["cleanup:line"]);
	assert.deepEqual(labels(calls, "verify:code-review-src-a"), [
		"verify:code-review-src-a:1",
		"verify:code-review-src-a:2",
	]);
	assert.match(
		prompt(calls, "track:code-review-src-a"),
		/worktree add \/worktrees\/repo-burn-2000-01-01-code-review-src-a -b burn\/2000-01-01\/code-review-src-a abc123`\. If that command fails, stop: change nothing, create no other worktree, and return committed: false\./,
	);
	assert.match(
		prompt(calls, "track:code-review-src-a"),
		/Before you return, leave `git status` in \/worktrees\/repo-burn-2000-01-01-code-review-src-a clean/,
	);
	assert.equal(
		prompt(calls, "gate:code-review-src-a"),
		"In /worktrees/repo-burn-2000-01-01-code-review-src-a, first run `git status --porcelain` and return every line it prints as untracked, so files left behind in the worktree are told apart from a test failure. Then run `just test` once in the background, because it can outlast the foreground command time limit, and wait for it to exit, however long it takes. Report whether it passed only once it has exited; a run you stopped waiting for is not a result. Do not edit, fix, retry, clean or commit anything.\n\n" +
			TAIL,
	);
	assert.deepEqual(
		calls.filter((c) => c.label.startsWith("cleanup:")).map((c) => [c.label, c.prompt]),
		[
			[
				"cleanup:code-review-src-a",
				"If /worktrees/repo-burn-2000-01-01-code-review-src-a exists, run `git -C /repo worktree remove /worktrees/repo-burn-2000-01-01-code-review-src-a` with no other flags. If git refuses, leave the worktree as it is and return worktreeRemoved: false.\n\nKeep the branch burn/2000-01-01/code-review-src-a and return branchDeleted: false.\n\n" +
					TAIL,
			],
			[
				"cleanup:code-review-src-b",
				"If /worktrees/repo-burn-2000-01-01-code-review-src-b exists, run `git -C /repo worktree remove /worktrees/repo-burn-2000-01-01-code-review-src-b` with no other flags. If git refuses, leave the worktree as it is and return worktreeRemoved: false.\n\nKeep the branch burn/2000-01-01/code-review-src-b and return branchDeleted: false.\n\n" +
					TAIL,
			],
			[
				"cleanup:coverage-src-a",
				"If /worktrees/repo-burn-2000-01-01-coverage-src-a exists, run `git -C /repo worktree remove /worktrees/repo-burn-2000-01-01-coverage-src-a` with no other flags. If git refuses, leave the worktree as it is and return worktreeRemoved: false.\n\nKeep the branch burn/2000-01-01/coverage-src-a and return branchDeleted: false.\n\n" +
					TAIL,
			],
			[
				"cleanup:line",
				"If /worktrees/repo-burn-2000-01-01-line exists, run `git -C /repo worktree remove /worktrees/repo-burn-2000-01-01-line` with no other flags. If git refuses, leave the worktree as it is and return worktreeRemoved: false.\n\nKeep the branch burn/2000-01-01/line and return branchDeleted: false.\n\n" +
					TAIL,
			],
		],
	);
	calls.forEach((c) => assert.equal(c.prompt.slice(-TAIL.length - 2), `\n\n${TAIL}`, c.label));
	assert.deepEqual(
		[...new Set(phases)].filter((p) => !meta.phases.some((m) => m.title === p)),
		[],
	);
});

test("the tier's run count holds, and the dropped runs are reported", async () =>
{
	const {result, calls} = await runWorkflow(
		{
			...BASE_ARGS,
			tier:
			{
				runs: 2,
				effort: "high",
				votes: 1,
			},
		},
		{},
	);

	assert.deepEqual(labels(calls, "track:"), ["track:code-review-src-a", "track:code-review-src-b"]);
	assert.deepEqual(
		result,
		{
			ranked: ["ranked-by-agent"],
			report: "/repo/.llm/burn/2000-01-01/REPORT.md",
			outcomes: [
				{
					branch: "burn/2000-01-01/code-review-src-a",
					status: "kept",
					tested: true,
				},
				{
					branch: "burn/2000-01-01/code-review-src-b",
					status: "kept",
					tested: true,
				},
			],
			line:
			{
				branch: "burn/2000-01-01/line",
				included: ["included-by-agent"],
				left: [],
				passed: true,
			},
			notLaunched: ["coverage-src-a"],
		},
	);
});

test("a run whose track runs alone starts after every parallel run's gate, and alone runs go one at a time", async () =>
{
	const {result, calls} = await runWorkflow(
		{
			...BASE_ARGS,
			runs: [
				run("build-warnings", ".", true),
				run("code-review", "src/a"),
				run("test-speed", "src/t", true),
				run("coverage", "src/a"),
			],
			tier:
			{
				runs: 4,
				effort: "high",
				votes: 1,
			},
		},
		{},
	);

	const order = calls.map((c) => c.label).filter((l) => /^(track|gate):/.test(l));
	assert.deepEqual(
		new Set(order.slice(0, 4)),
		new Set(["track:code-review-src-a", "track:coverage-src-a", "gate:code-review-src-a", "gate:coverage-src-a"]),
	);
	assert.deepEqual(order.slice(4), [
		"track:build-warnings-repo",
		"gate:build-warnings-repo",
		"track:test-speed-src-t",
		"gate:test-speed-src-t",
	]);
	assert.deepEqual(
		result.outcomes.map((o) => o.branch),
		[
			"burn/2000-01-01/code-review-src-a",
			"burn/2000-01-01/coverage-src-a",
			"burn/2000-01-01/build-warnings-repo",
			"burn/2000-01-01/test-speed-src-t",
		],
	);
});

test("an empty, refuted, gate-failed or dead run keeps its branch unless it has no commits, and is never re-run", async () =>
{
	const {result, calls} = await runWorkflow(
		{
			...BASE_ARGS,
			runs: [...BASE_ARGS.runs, run("coverage", "src/b")],
			tier:
			{
				runs: 4,
				effort: "high",
				votes: 1,
			},
		},
		{
			"track:": (label) =>
				label === "track:code-review-src-a"
					?
						{
							...empty(),
							alreadyDone: [
								{
									task: "Add the parser",
									evidence: "commit def456",
								},
								{
									task: "Add the lexer",
									evidence: "src/lexer.js",
								},
							],
						}
					: label === "track:coverage-src-b"
						? null
						:
							{
								...committed(),
								afterKept: ["delete ~/memory/a.md"],
							},
			"already-done:": () => (
			{
				marked: ["Add the parser"],
				left: [
					{
						task: "Add the lexer",
						reason: "only half built",
					},
				],
			}),
			"verify:": (label) =>
				label.startsWith("verify:code-review-src-b")
					?
						{
							refuted: true,
							reason: "wrong",
						}
					: upheld(),
			"gate:": () => (
			{
				passed: false,
				output: "1 failed",
				untracked: ["?? .vitest/json/output.json"],
			}),
			"cleanup:": (label) => removed(label === "cleanup:code-review-src-a" || label === "cleanup:coverage-src-b"),
		},
	);

	assert.deepEqual(
		result,
		{
			ranked: ["ranked-by-agent"],
			report: "/repo/.llm/burn/2000-01-01/REPORT.md",
			outcomes: [
				{
					branch: "burn/2000-01-01/code-review-src-a",
					status: "empty",
					reason: "nothing worth committing",
					branchDeleted: true,
				},
				{
					branch: "burn/2000-01-01/code-review-src-b",
					status: "refuted",
					reason: "wrong",
					branchDeleted: false,
				},
				{
					branch: "burn/2000-01-01/coverage-src-a",
					status: "gate-failed",
					reason: "1 failed; untracked files present: ?? .vitest/json/output.json",
					branchDeleted: false,
				},
				{
					branch: "burn/2000-01-01/coverage-src-b",
					status: "failed",
					reason: "the track agent died",
					branchDeleted: true,
				},
			],
			notLaunched: [],
		},
	);
	assert.deepEqual(labels(calls, "track:"), [
		"track:code-review-src-a",
		"track:code-review-src-b",
		"track:coverage-src-a",
		"track:coverage-src-b",
	]);
	assert.deepEqual(
		calls
			.filter((c) => c.label.startsWith("cleanup:"))
			.map((c) => [c.label, c.prompt])
			.sort(([a], [b]) => a.localeCompare(b)),
		[
			[
				"cleanup:code-review-src-a",
				"If /worktrees/repo-burn-2000-01-01-code-review-src-a exists, run `git -C /repo worktree remove /worktrees/repo-burn-2000-01-01-code-review-src-a` with no other flags. If git refuses, leave the worktree as it is and return worktreeRemoved: false.\n\nThen, if the branch burn/2000-01-01/code-review-src-a exists and `git -C /repo rev-list --count abc123..burn/2000-01-01/code-review-src-a` prints 0, delete it with `git -C /repo branch -d burn/2000-01-01/code-review-src-a`. Otherwise keep it. Never delete a branch that has commits, and return whether you deleted it as branchDeleted.\n\n" +
					TAIL,
			],
			[
				"cleanup:code-review-src-b",
				"If /worktrees/repo-burn-2000-01-01-code-review-src-b exists, run `git -C /repo worktree remove /worktrees/repo-burn-2000-01-01-code-review-src-b` with no other flags. If git refuses, leave the worktree as it is and return worktreeRemoved: false.\n\nThen, if the branch burn/2000-01-01/code-review-src-b exists and `git -C /repo rev-list --count abc123..burn/2000-01-01/code-review-src-b` prints 0, delete it with `git -C /repo branch -d burn/2000-01-01/code-review-src-b`. Otherwise keep it. Never delete a branch that has commits, and return whether you deleted it as branchDeleted.\n\n" +
					TAIL,
			],
			[
				"cleanup:coverage-src-a",
				"If /worktrees/repo-burn-2000-01-01-coverage-src-a exists, run `git -C /repo worktree remove /worktrees/repo-burn-2000-01-01-coverage-src-a` with no other flags. If git refuses, leave the worktree as it is and return worktreeRemoved: false.\n\nThen, if the branch burn/2000-01-01/coverage-src-a exists and `git -C /repo rev-list --count abc123..burn/2000-01-01/coverage-src-a` prints 0, delete it with `git -C /repo branch -d burn/2000-01-01/coverage-src-a`. Otherwise keep it. Never delete a branch that has commits, and return whether you deleted it as branchDeleted.\n\n" +
					TAIL,
			],
			[
				"cleanup:coverage-src-b",
				"If /worktrees/repo-burn-2000-01-01-coverage-src-b exists, run `git -C /repo worktree remove /worktrees/repo-burn-2000-01-01-coverage-src-b` with no other flags. If git refuses, leave the worktree as it is and return worktreeRemoved: false.\n\nThen, if the branch burn/2000-01-01/coverage-src-b exists and `git -C /repo rev-list --count abc123..burn/2000-01-01/coverage-src-b` prints 0, delete it with `git -C /repo branch -d burn/2000-01-01/coverage-src-b`. Otherwise keep it. Never delete a branch that has commits, and return whether you deleted it as branchDeleted.\n\n" +
					TAIL,
			],
		],
	);
	assert.deepEqual(labels(calls, "gate:"), ["gate:coverage-src-a"]);
	assert.deepEqual(labels(calls, "after-kept:"), []);
	assert.deepEqual(labels(calls, "already-done:"), ["already-done:code-review-src-a"]);
	const alreadyDone = prompt(calls, "already-done:code-review-src-a");
	assert.match(
		alreadyDone,
		/- Add the parser\n {2}Evidence: commit def456\n- Add the lexer\n {2}Evidence: src\/lexer\.js\n/,
	);
	assert.match(alreadyDone, /at commit abc123[\s\S]*`task_mark\.py`[\s\S]*\/repo\/\.llm\/todo\.md/);
	assert.match(
		prompt(calls, "rank-and-report"),
		/"alreadyDone": \{\s*"marked": \[\s*"Add the parser"\s*\],\s*"left": \[\s*\{\s*"task": "Add the lexer",\s*"reason": "only half built"/,
	);
});

test("a worktree git refuses to remove stays and is reported as unfinished", async () =>
{
	const {result, calls} = await runWorkflow(
		{
			...BASE_ARGS,
			runs: [run("code-review", "src/a"), run("coverage", "src/a")],
		},
		{
			"track:": (label) => (label === "track:code-review-src-a" ? empty() : committed()),
			"cleanup:": () => (
			{
				worktreeRemoved: false,
				branchDeleted: false,
			}),
		},
	);

	assert.deepEqual(
		result,
		{
			ranked: ["ranked-by-agent"],
			report: "/repo/.llm/burn/2000-01-01/REPORT.md",
			outcomes: [
				{
					branch: "burn/2000-01-01/code-review-src-a",
					status: "empty",
					reason: "nothing worth committing",
					branchDeleted: false,
					unfinishedWorktree: "/worktrees/repo-burn-2000-01-01-code-review-src-a",
				},
				{
					branch: "burn/2000-01-01/coverage-src-a",
					status: "kept",
					tested: true,
					unfinishedWorktree: "/worktrees/repo-burn-2000-01-01-coverage-src-a",
				},
			],
			line:
			{
				branch: "burn/2000-01-01/line",
				included: ["included-by-agent"],
				left: [],
				passed: true,
			},
			notLaunched: [],
		},
	);
	assert.match(
		prompt(calls, "rank-and-report"),
		/"unfinishedWorktree": "\/worktrees\/repo-burn-2000-01-01-code-review-src-a"/,
	);
});

test("a dead verifier counts as refuting", async () =>
{
	const {result} = await runWorkflow(
		{
			...BASE_ARGS,
			runs: [run("code-review", "src/a")],
		},
		{
			"verify:": () => null,
		},
	);

	assert.deepEqual(
		result,
		{
			ranked: ["ranked-by-agent"],
			report: "/repo/.llm/burn/2000-01-01/REPORT.md",
			outcomes: [
				{
					branch: "burn/2000-01-01/code-review-src-a",
					status: "refuted",
					reason: "no verifier upheld it",
					branchDeleted: false,
				},
			],
			notLaunched: [],
		},
	);
});

test("without a test command there is no gate and kept branches are untested", async () =>
{
	const {result, calls} = await runWorkflow(
		{
			...BASE_ARGS,
			runs: [run("code-review", "src/a")],
			testCommand: null,
		},
		{},
	);

	assert.deepEqual(labels(calls, "gate:"), []);
	assert.deepEqual(
		result,
		{
			ranked: ["ranked-by-agent"],
			report: "/repo/.llm/burn/2000-01-01/REPORT.md",
			outcomes: [
				{
					branch: "burn/2000-01-01/code-review-src-a",
					status: "kept",
					tested: false,
				},
			],
			line:
			{
				branch: "burn/2000-01-01/line",
				included: ["included-by-agent"],
				left: [],
				passed: true,
			},
			notLaunched: [],
		},
	);
	assert.match(
		prompt(calls, "line"),
		/There is no test command: build the line, test nothing, and return passed: null\./,
	);
	assert.doesNotMatch(prompt(calls, "line"), /bisect/);
});

test("with git-test configured the gate runs it across the branch's commits", async () =>
{
	const {calls} = await runWorkflow(
		{
			...BASE_ARGS,
			runs: [run("code-review", "src/a")],
			gitTest: true,
		},
		{},
	);

	assert.match(
		prompt(calls, "gate:code-review-src-a"),
		/run `git test run abc123\.\.burn\/2000-01-01\/code-review-src-a` once/,
	);
	assert.match(prompt(calls, "line"), /`git bisect run git test run HEAD\^!`/);
});

test("design questions are built once each as idea branches, deduplicated across runs and without dismissed ones", async () =>
{
	const {result, calls} = await runWorkflow(
		{
			...BASE_ARGS,
			runs: [run("code-review", "src/a"), run("code-review", "src/b")],
			dismissed: [
				{
					track: "code-review",
					path: "src/b/y.js",
					symbol: "gone",
				},
			],
		},
		{
			"track:": (label) =>
				label === "track:code-review-src-a"
					? empty([finding("src/a/x.js", "parse"), finding("src/a/x.js", "parse")])
					: committed([
							finding("src/a/x.js", "parse"),
							finding("src/b/y.js", "gone"),
							finding("src/b/y.js", "kept"),
						]),
		},
	);

	assert.deepEqual(
		calls.filter((c) => c.label.startsWith("idea:")).map((c) => [c.label, c.effort]),
		[
			["idea:fix-parse", "high"],
			["idea:fix-kept", "high"],
		],
	);
	assert.match(
		prompt(calls, "idea:fix-parse"),
		/worktree add \/worktrees\/repo-burn-2000-01-01-idea-fix-parse -b burn\/2000-01-01\/idea-fix-parse abc123`/,
	);
	assert.match(prompt(calls, "idea:fix-parse"), /details parse/);
	assert.match(
		prompt(calls, "idea:fix-parse"),
		/Before you return, leave `git status` in \/worktrees\/repo-burn-2000-01-01-idea-fix-parse clean/,
	);
	assert.deepEqual(
		result,
		{
			ranked: ["ranked-by-agent"],
			report: "/repo/.llm/burn/2000-01-01/REPORT.md",
			outcomes: [
				{
					branch: "burn/2000-01-01/code-review-src-a",
					status: "empty",
					reason: "nothing worth committing",
					branchDeleted: false,
				},
				{
					branch: "burn/2000-01-01/code-review-src-b",
					status: "kept",
					tested: true,
				},
				{
					branch: "burn/2000-01-01/idea-fix-parse",
					status: "kept",
					tested: true,
					recommend: "keep",
				},
				{
					branch: "burn/2000-01-01/idea-fix-kept",
					status: "kept",
					tested: true,
					recommend: "keep",
				},
			],
			line:
			{
				branch: "burn/2000-01-01/line",
				included: ["included-by-agent"],
				left: [],
				passed: true,
			},
			notLaunched: [],
		},
	);
	const report = prompt(calls, "rank-and-report");
	assert.doesNotMatch(report, /"symbol": "gone"/);
	assert.doesNotMatch(report, /merge|todo\.md/);
	assert.match(report, /You must write \/repo\/\.llm\/burn\/2000-01-01\/REPORT\.md/);
});

test("every design question is built, with no cap; a self-dropped idea keeps its branch and skips verify and gate", async () =>
{
	const {result, calls} = await runWorkflow(
		{
			...BASE_ARGS,
			runs: [run("code-review", "src/a")],
			tier:
			{
				runs: 1,
				votes: 1,
				effort: "high",
			},
		},
		{
			"track:": () => committed([finding("src/a.js", "a"), finding("src/b.js", "b"), finding("src/c.js", "c")]),
			"idea:": (label) => (label === "idea:fix-a" ? idea("drop") : idea("keep")),
		},
	);

	assert.deepEqual(labels(calls, "idea:"), ["idea:fix-a", "idea:fix-b", "idea:fix-c"]);
	assert.deepEqual(labels(calls, "verify:idea-"), ["verify:idea-fix-b:1", "verify:idea-fix-c:1"]);
	assert.deepEqual(labels(calls, "gate:idea-"), ["gate:idea-fix-b", "gate:idea-fix-c"]);
	assert.match(prompt(calls, "verify:idea-fix-b:1"), /recommends keeping it/);
	assert.match(prompt(calls, "verify:idea-fix-b:1"), /RATIONALE-keep/);
	assert.deepEqual(
		result,
		{
			ranked: ["ranked-by-agent"],
			report: "/repo/.llm/burn/2000-01-01/REPORT.md",
			outcomes: [
				{
					branch: "burn/2000-01-01/code-review-src-a",
					status: "kept",
					tested: true,
				},
				{
					branch: "burn/2000-01-01/idea-fix-a",
					status: "idea-dropped",
					reason: "RATIONALE-drop",
					branchDeleted: false,
				},
				{
					branch: "burn/2000-01-01/idea-fix-b",
					status: "kept",
					tested: true,
					recommend: "keep",
				},
				{
					branch: "burn/2000-01-01/idea-fix-c",
					status: "kept",
					tested: true,
					recommend: "keep",
				},
			],
			line:
			{
				branch: "burn/2000-01-01/line",
				included: ["included-by-agent"],
				left: [],
				passed: true,
			},
			notLaunched: [],
		},
	);
	assert.equal(
		prompt(calls, "cleanup:idea-fix-a"),
		"If /worktrees/repo-burn-2000-01-01-idea-fix-a exists, run `git -C /repo worktree remove /worktrees/repo-burn-2000-01-01-idea-fix-a` with no other flags. If git refuses, leave the worktree as it is and return worktreeRemoved: false.\n\nKeep the branch burn/2000-01-01/idea-fix-a and return branchDeleted: false.\n\n" +
			TAIL,
	);
});

test("a report agent that does not return the REPORT.md path leaves the report null", async () =>
{
	const {result} = await runWorkflow(
		BASE_ARGS,
		{
			"rank-and-report": () => (
			{
				ranked: ["ranked-by-agent"],
				reportPath: "",
			}),
		},
	);

	assert.deepEqual(
		result,
		{
			ranked: ["ranked-by-agent"],
			report: null,
			outcomes: [
				{
					branch: "burn/2000-01-01/code-review-src-a",
					status: "kept",
					tested: true,
				},
				{
					branch: "burn/2000-01-01/code-review-src-b",
					status: "kept",
					tested: true,
				},
				{
					branch: "burn/2000-01-01/coverage-src-a",
					status: "kept",
					tested: true,
				},
			],
			line:
			{
				branch: "burn/2000-01-01/line",
				included: ["included-by-agent"],
				left: [],
				passed: true,
			},
			notLaunched: [],
		},
	);
});

test("dismissed findings reach only their own track's prompts", async () =>
{
	const {calls} = await runWorkflow(
		{
			...BASE_ARGS,
			dismissed: [
				{
					track: "coverage",
					path: "src/a/x.js",
					symbol: "DISMISSED-SYMBOL",
				},
			],
		},
		{},
	);

	assert.match(prompt(calls, "track:coverage-src-a"), /src\/a\/x\.js DISMISSED-SYMBOL/);
	assert.doesNotMatch(prompt(calls, "track:code-review-src-a"), /DISMISSED-SYMBOL/);
});

test("track prompts carry the track's invocation, instructions and evidence rule", async () =>
{
	const {calls} = await runWorkflow(
		{
			...BASE_ARGS,
			inFlight: [
				{
					branch: "speed-up-tests",
					subjects: ["Copy one template repo per test.", "Run bats in parallel."],
				},
			],
		},
		{
			"track:": (label) =>
				label === "track:coverage-src-a" ? committed([finding("src/a/x.py", "x")]) : committed(),
		},
	);

	const inFlight =
		/Work already done on other branches, waiting to land; never redo it or raise it as a finding:\n- speed-up-tests: Copy one template repo per test\.; Run bats in parallel\./;
	assert.match(prompt(calls, "track:coverage-src-a"), inFlight);
	assert.match(calls.find((c) => c.label.startsWith("idea:")).prompt, inFlight);

	const p = prompt(calls, "track:coverage-src-a");
	assert.match(p, /Invoke: coverage high src\/a, unattended/);
	assert.deepEqual(
		calls.filter((c) => c.label.startsWith("track:")).map((c) => [c.label, c.effort]),
		[
			["track:code-review-src-a", "high"],
			["track:code-review-src-b", "high"],
			["track:coverage-src-a", "high"],
		],
	);
	assert.match(p, /INSTRUCTIONS-coverage/);
	assert.match(p, /Evidence rule: EVIDENCE-RULE-coverage/);
	assert.match(p, /Fix every problem whose fix needs no decision/);
	assert.match(p, /Drop every problem nothing in this repository can fix/);
	assert.match(p, /Return as findings only design questions/);
});

test("coverage is recorded for every run that finished, including empty ones, but not dead ones", async () =>
{
	const {calls} = await runWorkflow(
		BASE_ARGS,
		{
			"track:": (label) =>
				label === "track:code-review-src-a"
					? empty()
					: label === "track:code-review-src-b"
						? null
						: committed(),
		},
	);

	const report = prompt(calls, "rank-and-report");
	assert.match(report, /\[\{"track":"code-review","shard":"src\/a"\},\{"track":"coverage","shard":"src\/a"\}\]/);
});
