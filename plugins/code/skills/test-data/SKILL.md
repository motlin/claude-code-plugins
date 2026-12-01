---
name: test-data
description: Keep test data self-evidently fake, named for its role, and limited to what the test case needs. Use when writing, reviewing, or modifying test code or test input files that contain literal values like timestamps, names, IDs, keys, paths, or URLs.
---

# Test Data Guidelines

Literal values in tests must be recognizable as fabricated. A reader should never wonder whether a value was copied from production.

## Timestamps

Use memorable boundary dates, not specific-looking times:

```text
# Bad: looks recorded from a real system
2023-11-14T22:13:20.000Z

# Good
1999-12-31T00:00:00.000Z
2000-01-01T00:00:00.000Z
```

## Names and identifiers

Use the Alice/Bob/Charlie series or obviously generic names, with `example.com` (reserved by RFC 2606) for email:

```text
# Bad: could be a real person, or the developer's own identity
user: "jsmith"
email: "john.smith@company.com"

# Good
user: "alice"
email: "alice@example.com"
```

## Numeric IDs

Use round numbers or boundary values, not arbitrary numbers that look like real database IDs:

```text
# Bad
id: 8847291

# Good
id: 100
id: 0
id: 2_147_483_647
id: 9_999_999
```

## Paths and URLs

No real usernames, home directories, or system paths:

```text
# Bad
path: "/Users/jsmith/.config/app/settings.json"

# Good
path: "/tmp/test/settings.json"
url: "https://example.com/api/v1/resource"
```

## Values that name their role

When a value exists to be missing, duplicated, invalid, or stale, say so in the value. The expected output should explain itself without the reader opening the test input.

```text
# Bad: reads like one more ordinary row, so the error "no child with key [target 2]" needs the input to interpret
key: "target 2"

# Good
key: "missing target"
```

## Only what the test case needs

Leave out every property the test case does not depend on. An extra property can add an unrelated warning or field to the expected output, and the reader then has to work out whether it matters.

```text
# Bad: `value` plays no part in the test case and adds an "unexpected value" warning to the expected output
{ key: "target 1", value: "value 1" }

# Good
{ key: "target 1" }
```

When an expected output contains a line unrelated to what the test case is named for, remove the test input that causes it. Check every test case with the same shape, not only the one where it was noticed.

## Types that match the test case

Do not reuse an existing class, table, or record type whose name describes something the test case does not depend on. Add a small dedicated type named for the scenario.

```text
# Bad: the test case is about a composite key, and nothing in it is versioned or owned
reference: VersionedOwnedItem

# Good
reference: CompositeKeyTarget
```
