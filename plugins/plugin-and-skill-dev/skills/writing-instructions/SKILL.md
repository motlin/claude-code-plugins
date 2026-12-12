---
name: writing-instructions
description: >-
    Formatting and privacy rules for SKILL.md, agent, and command files. Load before creating,
    editing, or reviewing one, and pair with the skill that does the work:
    skill-creator:skill-creator, skill-extractor:skill-extractor, or
    claude-md-management:revise-claude-md / claude-md-management:claude-md-improver.
---

# Writing Instructions for Skills, Agents, and Commands

## Use descriptive headers, not numbered steps

Never number steps (`## Step 1:`, `## Step 2:`). LLMs reorder steps during edits, and numbered headers force renumbering on every insert or delete. Name the action instead: `### Run the build`, not `### Step 1: Run the build`.

When steps must be run in sequence, say so, without numbering.

## Write natural imperatives, not parsing steps

LLMs read text; they don't parse it. Write "If the task includes a Branch: line, switch to that branch", not "Parse the task output for a Branch: field".

## Use one term per concept

Pick one name for each thing and each action, and reuse it everywhere in the file. When "the task", "the item", and "the entry" all appear, the reader cannot tell whether they are one thing or three.

## Keep hedges that carry meaning

When tightening a sentence, keep words like "may", "usually", and "if present" that state real uncertainty or scope. Cutting them turns a guess into a rule. Cut only hedges that assert nothing, such as "it is important to note that".

## Scrub personal data

Never put real personal data in an example: names, emails, places, phone numbers, addresses, or verbatim private text.

Rebuild the example with placeholders that keep the shape: `@Alice` and `@Bob` for people, generic or popular names and places, invented text for content.

Before committing, scan the diff for names and content you did not invent.
