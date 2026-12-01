# Using `ctx`

Every command function receives a [`Context`][toolr.Context] as its
first parameter. It's the only object you need to talk to the
terminal, run subprocesses, prompt the user, or exit cleanly.

## Output

`ctx.print(...)` writes Rich-rendered text to stdout. `ctx.info(...)`
and `ctx.error(...)` write structured log records (respecting
`--debug` / `--quiet`).

```python
--8<-- "docs/writing-commands/files/example.py:20:31"
```

```sh
toolr example hello --name Pedro
```

```text
--8<-- "docs/writing-commands/files/context-hello.txt"
```

(The example here is the `hello` function from the scaffold's
`example.py` — same file that `toolr project init` generates.)

## Running subprocesses

`ctx.run(*cmd, capture_output=True)` is the canonical way to run a
subprocess. `capture_output=True` gives you a result object with
`.stdout` and `.stderr`; default (no capture) streams the subprocess's
output to the user's terminal. There is no `check=` kwarg — a nonzero
exit does not raise. Inspect `result.returncode` yourself. As with
`subprocess`, a child killed by signal N has `returncode` `-N`.
`ctx.exit(result.returncode, ...)` turns that into exit code `128 + N`
(143 for SIGTERM), as a shell would.

```python
--8<-- "docs/writing-commands/files/example.py:34:45"
```

For a command that needs a real terminal — `$EDITOR`, `sops`, a login
prompt — pass `interactive=True` instead. It inherits stdin/stdout/stderr
directly rather than piping them, so the child sees a TTY on all three.
It's incompatible with `capture_output`, `stream_output`,
`no_output_timeout_secs`, and `input` — all of those require piping.

When `timeout_secs` or `no_output_timeout_secs` runs out, `ctx.run` kills
the command and the processes it started, then raises. A process that
detached itself first (a daemon that double-forks, or a subshell's
background job whose subshell has exited) is no longer linked to the
command, so toolr can't find it and leaves it running. Both limits cover
the whole call: if the command exits but something it left running keeps
its output open, `ctx.run` still raises when the limit runs out rather
than reporting success. When a process escapes the kill and still holds
the output open, `ctx.run` waits about half a second for output already
written before it raises, so the call can overrun its limit by that much.
A command that finished in time is not timed out because the place its
output goes, such as a pipe to a slow reader, is still catching up.

## Working directory

Commands run with the working directory set to the **repo root**, no
matter where you invoke `toolr` from — the same convention `make` and
`cargo` follow. `ctx.repo_root` always points there, and `ctx.run(...)`
subprocesses inherit it as their cwd unless you override it.

Reach for `ctx.repo_root` whenever you need an absolute path into the
project. **Prefer it over deriving the root from `__file__`** (for
example `Path(__file__).parents[2]`): that hard-codes the file's depth
in the tree, so it breaks the moment the file moves or the command is
packaged as a plugin. toolr already discovered the root — ask it.

Because of this, a **relative path argument resolves from the repo
root, not from your current directory**. Running `toolr build ./out.txt`
from a subdirectory writes `<repo-root>/out.txt`. Pass an absolute path
when you need a file relative to where you ran the command. toolr prints
a one-line note on stderr if you pass a relative path argument from a
subdirectory, so the behaviour is never silent.

## Prompting and exiting

`ctx.prompt(...)` reads a line from stdin (returns the typed string,
empty if the user just hits enter). `ctx.exit(code, message=None)`
writes the message to stderr and exits with the given code — no
exception traceback.

```python
--8<-- "docs/writing-commands/files/example.py:48:58"
```

## Getting `ctx` in a helper function

A command function always takes `ctx` as its first parameter, but a
helper it calls doesn't have to — it can take `ctx` as a parameter too,
or call [`toolr.current_context()`][toolr.current_context] to fetch the
`Context` of whichever command is currently running, without threading
it through every call in between. See the reference page for when it
raises and how it interacts with threads and `asyncio` tasks.

## The full surface

See [`Context`][toolr.Context] in the API reference for every method
and attribute. Highlights:

- `ctx.print(...)` / `ctx.info(...)` / `ctx.warn(...)` / `ctx.error(...)` / `ctx.debug(...)`
- `ctx.run(*cmd, ...)` — subprocess execution; takes `cwd=`, `env=`, `input=`, `text=`,
  `encoding=`, the timeout options and `interactive=`, and rejects any other keyword
- `ctx.which(name)` — find an executable on `PATH` (wraps `shutil.which`). Commands start with the tools
  venv's `bin/` first on `PATH`, so console scripts from your dependencies resolve, and they shadow system
  tools of the same name (`python`, `pip`). A `ctx.run(env=...)` that omits `PATH` gets neither.
- `ctx.prompt(prompt)` — read a line from stdin
- `ctx.exit(code, message=None)` — early exit with a message
- `ctx.chdir(path)` — context-manager to switch directories
- `ctx.repo_root` — the path toolr discovered as the project root

Next: [Annotations →](annotations.md)
