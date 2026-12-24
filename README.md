# bijej

Lint-style nil check checks for UUIDs and IDs, implemented in TypeScript with zero dependencies.

Nil check checks for UUIDs and IDs (typescript, single file, no dependencies)

## Documentation

- [Usage](./USAGE.md)
- [Design](./DESIGN.md)

## The problem

What goes wrong in practice: UUID version 7 is time-ordered, version 4 is random; and separately, ULIDs use Crockford base32 and sort lexically by time.

## Setup

```sh
npm install github:gomyx/bijej
```

Zero dependencies; requires Node 20 or newer.

## Quick start

```sh
npx bijej sample.uuid
```

From code:

```ts
import { run } from "./index";

process.exitCode = run(["--stop", "sample.uuid"]);
```

Returns 0 if nothing was found, 1 if any check failed, 2 if the input could not be read.

## Command-line options

| Option | Effect |
|---|---|
| `--json` | emit a JSON array of findings |
| `--stop` | halt after the first failing check |
| `--apply` | write fixes to a new file |
| `--first N` | check only the first N identifiers |

## Checks

- Byte order of UUIDs differs in some Microsoft formats.
- Uppercase and lowercase hex forms denote the same UUID.
- The nil UUID (all zeros) often slips through validation.

## Common questions

**Large inputs?**
It reads identifiers incrementally, so memory use stays low.

**Same input, same output?**
Yes, byte for byte.

**Why not a full framework?**
This is meant to be dropped into a script without adding a dependency tree.


## Not supported

Pathological inputs may be slow; correctness wins.

## Reporting issues

Open an issue with the smallest identifier that shows the problem.

## Reference

UUID version 7 is time-ordered, version 4 is random. ULIDs use Crockford base32 and sort lexically by time. Byte order of UUIDs differs in some Microsoft formats. Uppercase and lowercase hex forms denote the same UUID. The nil UUID (all zeros) often slips through validation. Some systems store UUIDs with braces or without hyphens.

## Example run

```
[WARN] bijej identifier=1 UUID version 7 is time-ordered, version 4 is random
[OK] bijej identifier=2 ULIDs use Crockford base32 and sort lexically by time
[WARN] bijej identifier=3 byte order of UUIDs differs in some Microsoft formats
[FIXABLE] bijej identifier=4 uppercase and lowercase hex forms denote the same UUID
[WARN] bijej identifier=5 the nil UUID (all zeros) often slips through validation
[WARN] bijej identifier=6 some systems store UUIDs with braces or without hyphens
```

## How it is tested

Tests run every check against small inputs and compare the result with a golden file. Regressions get a new golden file.

## Principles

Fails closed; options open it up. Unclear input is flagged rather than interpreted. Everything is a command-line option.

## Releases

- No release yet.
