"""bijej: user summary.

Reads a Dockerfile, reports one line per instruction and summarises which
user each build stage ends up running as.

>>> parse("FROM a\\nRUN x \\\\\\n  && y\\n# c\\nUSER app")[1]
(2, 3, 'RUN', 'x && y')
>>> check("FROM", "python:latest", {})[0]
'note'
>>> check("FROM", "python:3.12-slim", {})[0]
'pass'
>>> check("CMD", "python app.py", {})[:2]
('repair', 'shell-form CMD runs under /bin/sh -c and does not receive signals directly')
>>> check("ADD", "app.py /app/", {})[2]
'COPY app.py /app/'
>>> check("ADD", "rootfs.tar.gz /", {})[0]
'pass'
>>> run([])
2
"""
import json
import os
import re
import shlex
import sys

VERSION = "0.3.6"

ARCHIVE = re.compile(r"\.(tar|tgz|tar\.gz|tar\.bz2|tar\.xz|txz)$")


def parse(text):
    """Return [(first_line, last_line, KEYWORD, args)] with continuations joined."""
    out, cur, start = [], "", 0
    for no, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if not cur and (not s or s.startswith("#")):
            continue
        if not cur:
            start = no
        if s.endswith("\\"):
            cur += s[:-1].rstrip() + " "
            continue
        cur += s
        kw, _, args = cur.partition(" ")
        out.append((start, no, kw.upper(), args.strip()))
        cur = ""
    return out


def check(kw, args, state):
    """Return (status, note, replacement_or_None) for one instruction."""
    if kw == "FROM":
        image = args.split()[0]
        if image != "scratch" and "@" not in image and not image.startswith("$"):
            tag = image.rpartition(":")[2] if ":" in image.rpartition("/")[2] else ""
            if tag in ("", "latest"):
                return "note", "the latest tag is mutable and breaks reproducible builds", None
        return "pass", "%s is pinned" % image, None
    if kw in ("CMD", "ENTRYPOINT") and not args.startswith("["):
        fixed = "%s %s" % (kw, json.dumps(shlex.split(args)))
        return "repair", "shell-form %s runs under /bin/sh -c and does not receive signals directly" % kw, fixed
    if kw == "ADD":
        srcs = args.split()[:-1]
        if srcs and not any(ARCHIVE.search(s) or "://" in s or s.startswith("[") for s in srcs):
            return "repair", "ADD auto-extracts local tar archives while COPY does not; nothing here needs it", "COPY " + args
        return "pass", "ADD of an archive or URL", None
    if kw == "COPY" and re.match(r"(--\S+ )*\.\s", args) and not state.get("dockerignore"):
        return "note", "a .dockerignore file controls what reaches the build context; none found", None
    if kw == "RUN" and state.get("prev") == "RUN" and re.match(r"(rm -rf|apt-get clean|apk del)", args):
        return "note", "each RUN line creates a layer, so cleanup in a later line does not shrink the image", None
    return "pass", kw.lower() + " ok", None


def run(argv):
    """Check the inputs named in argv and return an exit code."""
    limit, fail_fast, stdin, write, silent = None, False, False, False, False
    files, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--limit":
            i += 1
            if i >= len(argv) or not argv[i].isdigit() or int(argv[i]) < 1:
                print("bijej: --limit needs a positive integer", file=sys.stderr)
                return 2
            limit = int(argv[i])
        elif a == "--fail-fast":
            fail_fast = True
        elif a == "-":
            stdin = True
        elif a == "--write":
            write = True
        elif a == "--silent":
            silent = True
        elif a.startswith("--"):
            print("bijej: unknown option " + a, file=sys.stderr)
            return 2
        else:
            files.append(a)
        i += 1
    if not files and not stdin:
        print("usage: bijej FILE", file=sys.stderr)
        return 2
    try:
        text = sys.stdin.read() if stdin else open(files[0], encoding="utf-8").read()
    except (OSError, UnicodeDecodeError):
        print("bijej: cannot read " + ("stdin" if stdin else files[0]), file=sys.stderr)
        return 2
    base = os.path.dirname(files[0]) if files else "."
    state = {"dockerignore": stdin or os.path.exists(os.path.join(base, ".dockerignore"))}
    lines = text.splitlines()
    found, stages, arg_before = 0, [], set()
    for n, (a, b, kw, args) in enumerate(parse(text)[:limit], 1):
        status, note, repl = check(kw, args, state)
        if not stages and kw == "ARG":
            arg_before.add(args.split("=")[0].strip())
        if kw == "FROM":
            stages.append([args.split()[-1] if " as " in args.lower() else "stage %d" % (len(stages) + 1), "root"])
        elif kw == "USER" and stages:
            stages[-1][1] = args.split(":")[0]
        elif stages and arg_before and status == "pass":
            hit = [v for v in arg_before if re.search(r"\$\{?%s\b" % re.escape(v), args)]
            if hit and kw != "ARG":
                status, note = "note", "build arguments declared before FROM are only visible to FROM lines: " + hit[0]
        state["prev"] = kw
        if repl is not None:
            lines[a - 1:b] = [repl] + [None] * (b - a)
        if status != "pass":
            found += 1
        if not silent:
            print("bijej [%s] instruction #%d: %s" % (status, n, note))
        if fail_fast and status != "pass":
            break
    summary = "; ".join("%s runs as %s" % tuple(s) for s in stages)
    last_root = bool(stages) and stages[-1][1] in ("root", "0")
    if stages:
        if last_root:
            found += 1
        if not silent:
            print("bijej [%s] user summary: %s%s" % ("note" if last_root else "pass", summary,
                  " (final stage runs as root)" if last_root else ""))
    if write:
        data = "\n".join(l for l in lines if l is not None) + "\n"
        if stdin:
            sys.stdout.write(data)
        else:
            with open(files[0] + ".fixed", "w", encoding="utf-8") as f:
                f.write(data)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
