# bijej

Small Python command for user summary across Dockerfiles, written so the output can be committed and diffed.

bijej - user summary for Dockerfiles, in Python


## Documentation

- [Usage guide](./USAGE.md): commands, flags and exit codes
- [Design notes](./DESIGN.md): scope and the decisions behind the output format
- [FAQ](./FAQ.md): common questions about user summary
- [Changelog](./CHANGELOG.md): what changed in each release
- [Examples](./EXAMPLES.md): sample inputs and the reports they produce
- [Releases](https://github.com/gomyx/bijej/releases) and [wiki](https://github.com/gomyx/bijej/wiki)

## Motivation

It is easy to assume this is solved. It is not: the latest tag is mutable and breaks reproducible builds, while shell-form CMD runs under /bin/sh -c and does not receive signals directly.

The user summary is the part people forget to look at. A Dockerfile with no `USER` instruction produces an image that runs as root, and with several stages it is only the last one that counts. bijej ends every run with one line that says which user each stage ends up as.

## Getting it

```sh
pip install git+https://github.com/gomyx/bijej
```

Single file, standard library only. Works on Python 3.10 or newer. Without installing, run the file from a checkout:

```sh
python3 src/main.py Dockerfile
```

## Running it

```sh
python -m bijej sample.docker
```

bijej reads the file, joins continuation lines that end in a backslash, skips comments and blank lines, and numbers what is left as instructions starting at 1. Every instruction gets one line of output. A multi-stage Dockerfile such as this one:

```dockerfile
ARG VERSION=3.12
FROM python:latest AS build
COPY . /src
ADD app.py /app/
RUN pip install -r requirements.txt
RUN rm -rf /root/.cache
FROM python:${VERSION}-slim
COPY --from=build /src /app
ENV VERSION=${VERSION}
USER app
CMD python /app/app.py
```

produces this report:

```
bijej [pass] instruction #1: arg ok
bijej [note] instruction #2: the latest tag is mutable and breaks reproducible builds
bijej [note] instruction #3: a .dockerignore file controls what reaches the build context; none found
bijej [repair] instruction #4: ADD auto-extracts local tar archives while COPY does not; nothing here needs it
bijej [pass] instruction #5: run ok
bijej [note] instruction #6: each RUN line creates a layer, so cleanup in a later line does not shrink the image
bijej [pass] instruction #7: python:${VERSION}-slim is pinned
bijej [pass] instruction #8: copy ok
bijej [note] instruction #9: build arguments declared before FROM are only visible to FROM lines: VERSION
bijej [pass] instruction #10: user ok
bijej [repair] instruction #11: shell-form CMD runs under /bin/sh -c and does not receive signals directly
bijej [pass] user summary: build runs as root; stage 2 runs as app
```

The labels mean:

| Label | Meaning |
|---|---|
| `pass` | nothing to report |
| `note` | a finding that needs a human decision |
| `repair` | a finding that `--write` can fix |

Both `note` and `repair` count as findings, so the exit status above is 1.

## What it catches

- A .dockerignore file controls what reaches the build context. For a `COPY` of the whole directory (`COPY . ...`), bijej looks for `.dockerignore` next to the Dockerfile and notes when it is missing. Input from standard input is not checked this way.
- ADD auto-extracts local tar archives while COPY does not. An `ADD` whose sources are not archives (`.tar`, `.tgz`, `.tar.gz`, `.tar.bz2`, `.tar.xz`, `.txz`) or URLs is a `repair` to `COPY`.
- Build arguments declared before FROM are only visible to FROM lines. Using one in a later instruction without a new `ARG` is noted.
- Each RUN line creates a layer, so cleanup in a later line does not shrink the image. A `RUN` that starts with `rm -rf`, `apt-get clean` or `apk del` right after another `RUN` is noted.
- The latest tag is mutable. A `FROM` with no tag or `:latest` is noted. Digests, `scratch` and `$VARIABLE` images are not.
- Shell-form `CMD` and `ENTRYPOINT` are a `repair`, since they run under `/bin/sh -c`.
- The final stage running as root, whether through no `USER` at all or `USER root`, is noted in the summary line.

## Flags

| Option | Effect |
|---|---|
| `--limit N` | inspect at most N instructions |
| `--fail-fast` | stop at the first finding |
| `-` | read from stdin |
| `--write` | save a repaired copy as <input>.fixed |
| `--silent` | suppress output; rely on the exit code |

### Limiting and failing fast

`--limit 3` looks at the first three instructions. The user summary still prints, and covers only what was read:

```sh
python3 src/main.py --limit 3 Dockerfile
```

```
bijej [pass] instruction #1: arg ok
bijej [note] instruction #2: the latest tag is mutable and breaks reproducible builds
bijej [note] instruction #3: a .dockerignore file controls what reaches the build context; none found
bijej [note] user summary: build runs as root (final stage runs as root)
```

`--fail-fast` stops right after the first `note` or `repair`:

```sh
python3 src/main.py --fail-fast Dockerfile
```

```
bijej [pass] instruction #1: arg ok
bijej [note] instruction #2: the latest tag is mutable and breaks reproducible builds
bijej [note] user summary: build runs as root (final stage runs as root)
```

### Writing a repaired copy

`--write` saves `Dockerfile.fixed` next to the input. The two `repair` findings are applied and everything else, including comments and blank lines, is copied as it was. The input is never modified.

```dockerfile
ARG VERSION=3.12
FROM python:latest AS build
COPY . /src
COPY app.py /app/
RUN pip install -r requirements.txt
RUN rm -rf /root/.cache
FROM python:${VERSION}-slim
COPY --from=build /src /app
ENV VERSION=${VERSION}
USER app
CMD ["python", "/app/app.py"]
```

The shell-form command is split with shell quoting rules and written as a JSON array. With `-` the repaired text goes to stdout after the report, so pair it with `--silent` to get only the Dockerfile:

```sh
printf 'FROM alpine:3.20\nCMD echo "a b"\n' | python3 src/main.py --write --silent -
```

```
FROM alpine:3.20
CMD ["echo", "a b"]
```

## From code

```python
import sys
sys.path.insert(0, "src")
from main import run, check

code = run(["--write", "sample.docker"])
raise SystemExit(code)
```

`run(argv)` takes the options without the program name and returns the exit code. `check(keyword, args, state)` judges one instruction and returns the label, the note and a replacement line or `None`.

## In CI

Fail a pipeline on any finding and keep the log short:

```sh
python3 src/main.py --silent Dockerfile || python3 src/main.py --fail-fast Dockerfile
```

The first command sets the status without output. When it fails, the second prints only the first problem. Standard input works for generated files:

```sh
printf 'FROM alpine:3.20\nUSER nobody\nCMD ["sh"]\n' | python3 src/main.py -
```

```
bijej [pass] instruction #1: alpine:3.20 is pinned
bijej [pass] instruction #2: user ok
bijej [pass] instruction #3: cmd ok
bijej [pass] user summary: stage 1 runs as nobody
```

Exit codes: 0 clean, 1 findings, 2 unreadable input. Exit code 2 is also used for an unknown option or a `--limit` that is not a positive integer.

## Known gaps

Speed is secondary to correct, repeatable results. bijej does not run Docker or resolve image tags, so it cannot tell whether a pinned tag has been republished. Heredoc syntax in `RUN` and `COPY` is not interpreted.

## Troubleshooting

**`usage: bijej FILE`.** No input was named. Give a path or `-`.

**`cannot read`.** The path is missing, a directory, or not UTF-8 text.

**The summary says `stage 1`.** Stages are named by the word after `AS`; an unnamed stage is numbered.

**`none found` for `.dockerignore`, but I have one.** bijej looks in the directory that contains the Dockerfile, not the current directory.

## Helping out

If it mis-reports something, attach the input; that is all I need.

## Notes on Dockerfiles

The latest tag is mutable and breaks reproducible builds. Shell-form CMD runs under /bin/sh -c and does not receive signals directly. A .dockerignore file controls what reaches the build context. ADD auto-extracts local tar archives while COPY does not. Build arguments declared before FROM are only visible to FROM lines. Each RUN line creates a layer, so cleanup in a later line does not shrink the image.

## Tests

The tests are doctests in `src/main.py`:

```sh
python3 -m doctest src/main.py
```

No output means every example passed.

## Choices made

Ambiguity is reported, never guessed. Strict by default, with flags to loosen. Flags only, no config file.

## History

- v0.1.0: initial tagged release.
