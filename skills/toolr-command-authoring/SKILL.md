---
name: toolr-command-authoring
description: |
  Author toolr commands in a project's own `tools/*.py` files. Use when
  adding, editing, or refactoring a toolr command, group, or context
  hook; when introducing a new `tools/` directory; when wiring
  `@command`, `@command_group`, `@arg`, or `@arg_section` decorators;
  when configuring a command's docstring-driven `--help`; when
  exposing existing argparse scripts or Django management commands
  through toolr (`DispatchCommand`, `[tool.toolr.argparse.*]`); or when
  debugging "command not found" / "manifest stale" errors against
  toolr. Triggers on phrases like "add a toolr command", "extend
  toolr", "wire a new toolr group", "toolr tools/", `@command_group`,
  `ctx.run`, `toolr-manifest.json`. Stays inert in projects that don't
  use toolr and on requests to package commands as a distributable
  plugin (covered by the `toolr-command-packaging` skill).
---

# Authoring toolr commands

You are extending an existing toolr project — a repo that already has
(or will have) a `tools/` directory at the root and a `toolr` binary
on PATH. Your job is to add or change `tools/*.py` files so the user
gets new subcommands under `toolr ...`.

This skill teaches the **shape** of authoring toolr commands. For the
**actual** surface of decorators, `Context` methods, and docstring
conventions, consult the generated references —
[`references/commands.md`](references/commands.md) and
[`references/docstrings.md`](references/docstrings.md) — they are
rebuilt from toolr's own source on every release, so they cannot
drift.

## Workflow

0. **Expect a trust prompt on the first run.** toolr won't import a
   repository's `tools/*.py` or sync its venv until the repository is
   trusted. On a terminal it asks once, then offers to sync a tools
   venv that needs one; elsewhere it refuses and says to run
   `toolr project trust` there, which trusts the repository and syncs
   its venv in one step. Don't set `TOOLR_TRUST_ALL=1` on the user's
   behalf in an interactive session; ask them to trust the repository.
1. **Confirm the project is a toolr project.** Look for `tools/` at
   the repo root with `tools/pyproject.toml`. If it doesn't exist,
   ask the user to run `toolr project init` first — that scaffolds
   everything correctly and you should not duplicate it.
2. **Decide where the command goes.** One file per subcommand is the
   easy default; group multiple commands in the same file when they
   share helpers or a parent group.
3. **Declare (or import) a group** with `command_group(...)`. The
   group is what `toolr <group> <cmd>` selects on. Reuse an existing
   group across files by passing `group="..."` to `@command` rather
   than redeclaring it.
4. **Write the function.** Take `ctx: Context` as the first
   parameter, then your CLI arguments as ordinary Python parameters.
   The **type hint alone** decides how a value is parsed and coerced
   — the default's shape is irrelevant, so `root: str = "~/projects"`
   stays a `str` even though it looks path-like; annotate `root: Path`
   if you want a `pathlib.Path`. Defaults make arguments optional;
   `Annotated[T, arg(...)]` adds clap metadata (`aliases`, `metavar`,
   `help_section`, etc.). For a path argument, pick a `toolr.types`
   path type (`FilePath`, `DirectoryPath`, `NewPath`, `ExecutablePath`,
   `WritableDirectoryPath`, `ResolvedPath`, `AbsolutePath`); `arg()` no
   longer takes `must_*`. See
   [`references/types.md`](references/types.md) for the full
   supported-type table and
   [`references/arguments.md`](references/arguments.md) for how each
   shape (positionals, flags, `list[T]`, `*args`, tuples, `Count`) is
   declared.
5. **Document via Google-style docstring.** The first line is the
   short help (`toolr <group> --help`). The rest is the long help
   (`toolr <group> <cmd> --help`). `Args:` populates per-argument
   help. Every command needs a docstring with a summary line. One with
   no docstring, a blank one, or only an `Args:` section fails the
   manifest build, and raises `ValueError` when its module is imported.
6. **Try it.** `toolr <group> <cmd> --help` builds the manifest on
   the fly if it's stale (the freshness work landed in 0.20.0); on
   older toolr fall back to `toolr project manifest rebuild`. If the
   command doesn't appear, the manifest builder rejected it — read
   the error.

## What "looks right" looks like

A canonical single-file command:

```python
"""Long-form group description, used as the group's `--help` long text."""

from toolr import Context, arg, command_group

greet = command_group("greet", "Say hello in various ways", docstring=__doc__)


@greet.command
def hello(ctx: Context, who: str = "world", *, loud: bool = False) -> None:
    """Print a greeting.

    Args:
        who: Who to greet. Defaults to ``"world"``.
        loud: Shout instead of speak.
    """
    msg = f"Hello, {who}!"
    if loud:
        msg = msg.upper()
    ctx.info(msg)
```

Add this to `tools/greet.py`, then `toolr greet hello --help` works.

A `bool` parameter is a flag and must default to `False`. A `True` default,
no default, `bool | None`, `*flags: bool` and `list[bool]` are build errors.
For a feature that is on by default, invert the name: write
`no_colour: bool = False` (CLI `--no-colour`) and test `if no_colour:`, or
rename it once (`colour = not no_colour`). For more than two states, use
`Literal[...]` or an `Enum`.

## Common authoring moves

- **Group across files.** Pass `group="ci.build"` to `@command` from
  any file; only one file needs to call `command_group("ci.build",
  ...)`.

- **What toolr can read.** It parses `tools/` without running it:
  decorate top-level `def`s, with `group=` and any name as string
  literals. `@command`, `@toolr.command` and
  `from toolr import command as cmd` all work. Commands must be
  top-level `def`s: put platform checks inside the command body. A
  nested `def` (in a function, a class or any `if`, including
  `if TYPE_CHECKING:`), a `def` with two command decorators, a
  non-literal `group=`/name or a command name defined twice in a group
  fails the build, and `CommandsTester` the same way, even when the
  surrounding code never runs.
  A `command_group(...)` call is supported only as the whole value of a
  module-level `name = command_group(...)`, `name: T = command_group(...)`
  or bare `command_group(...)` statement, with a string-literal name. Any
  other call to toolr's `command_group` fails the same way:

    - part of a tuple or chained target, or a walrus;
    - under `if`, `try`, `with`, a loop or `match`;
    - inside a function, lambda, comprehension or class;
    - nested in another expression, such as a decorator or call argument;
    - a group whose name isn't a string literal.

  `command_group` creates a group when none is registered, so a name-only
  call such as `command_group("ci")` counts too. Only a parameter of the
  enclosing `def` or `lambda` shadows `command_group`.

- **Nested subgroups.** A dotted name (`command_group("docker.image",
  ...)`) attaches under the parent named before the last dot.

- **Help sections.** Build an `ArgSection` at module scope via
  `arg_section("Logging", description="...")`, then attach it via
  `Annotated[bool, arg(help_section=LOGGING)]`. Same `ArgSection`
  object across all members or you'll silently create duplicate
  sections.

- **Calling subprocesses.** Use `ctx.run(...)`; it inherits stderr
  for TTY-aware tools and propagates timeouts. It does not raise on a
  nonzero exit — check `result.returncode`. A signal-killed child has
  `returncode` `-N`, and `ctx.exit(result.returncode)` exits `128 + N`.
  Full signature (timeouts, `capture_output`, streaming) in
  [`references/commands.md#run`](references/commands.md#run).

- **Referencing the repo root.** Use `ctx.repo_root` (a
  [`pathlib.Path`](references/commands.md#context)). It is toolr's
  discovered project root — do **not**
  recompute it from `__file__` (`Path(__file__).parents[N]` and
  friends). That guess breaks the moment the file moves or the command
  is packaged as a plugin, and toolr already knows the answer.

- **Importing sibling `tools/` code.** `tools/` is a PEP 420
  implicit namespace package — no `__init__.py`, and none is wanted.
  toolr puts the repo root on `sys.path` and imports command modules
  under the `tools` package, so both forms resolve from any command
  file: absolute (`import tools.helpers`, `from tools import helpers`)
  or relative (`from . import helpers`, `from .helpers import render`).
  Either is fine — share helpers this way rather than with `sys.path`
  hacks.

- **Wrapping existing argparse tools.** Don't rewrite a pile of
  argparse scripts or Django management commands as toolr commands.
  Write one dispatcher command that takes a keyword-only
  `DispatchCommand` parameter (`from toolr.sources import DispatchCommand`). Then add a `[tool.toolr.argparse.<block>]`
  table in `tools/pyproject.toml` that scans the files and attaches them
  under it. Each file becomes one command, named after its stem. See
  [`references/external-sources.md`](references/external-sources.md).

## Getting `ctx` inside a helper function

An `@command`-decorated function always takes `ctx: Context` as its required
first argument — that boundary doesn't change. A helper function it calls,
though, is a different story: it has two valid ways to get at the `Context`,
and picking between them is a per-helper choice, not a migration.

- **Take `ctx` as a parameter.** The existing, still-supported pattern —
  the caller passes its `ctx` down explicitly.
- **Call `toolr.current_context()`.** Reads the `Context` of whichever
  toolr command is currently executing, without threading a `ctx` parameter
  through every call in between. Useful for helpers buried several layers
  deep, or shared code that isn't always called from a command.

`toolr.current_context()` raises `NoCurrentContextError` if nothing is
currently running a toolr command. It also does **not** propagate into a
manually started `threading.Thread` or a `ThreadPoolExecutor` worker — a
helper that needs `ctx` inside one of those must still be passed it
explicitly. It *does* propagate into `asyncio.create_task` children.

Call `current_context()` inside a function body, not at module scope.
`toolr.testing.CommandsTester`'s discovery import (and any bare `pytest`
collection of a `tools/*.py` module outside a running toolr command) imports
the module without a context set, so a module-level call raises
`NoCurrentContextError` even though the same call works fine once toolr
actually dispatches the command.

To test a helper that calls `current_context()`, wrap the call in
`toolr.testing.set_current_context(ctx)`:

```python
ctx = make_context(repo_root)
with toolr.testing.set_current_context(ctx):
    my_helper()
```

See [`references/commands.md#current_context`](references/commands.md#current_context)
and [`references/testing.md#set_current_context`](references/testing.md#set_current_context).

## Runtime working directory

Commands run with the working directory set to the **repo root**,
regardless of where you invoke `toolr` from (the `make`/`cargo`
convention). `ctx.repo_root` always points there. Two consequences:

- **Relative path arguments resolve from the repo root, not your
  current directory.** `toolr build ./out.txt` run from `tools/`
  writes `<repo-root>/out.txt`, not `<repo-root>/tools/out.txt`. Pass
  an absolute path when you need a file relative to where you ran the
  command. toolr prints a one-line note on stderr if you pass a
  relative path argument from a subdirectory, so the surprise is
  visible.
- **`ctx.run(...)` subprocesses inherit the repo root as their cwd**
  unless you override it, so paths in the commands you spawn are also
  repo-root-relative by default.

## Static-only discovery contract

toolr discovers commands **only by static analysis** of `tools/*.py` —
it never imports or executes your modules to build the manifest. Declare
`command_group(...)` at module top level and apply `@command` /
`@group.command` to module-level functions. A decorated `def` behind
an `if` or inside a factory fails the build, whether or not that code
runs, and so does a group declared that way (`a, b = command_group(...),
command_group(...)`, a walrus, a call under an `if`; see "What toolr can
read"); put platform checks inside the command body. Commands registered
imperatively, such as `group.command(...)` called in a `for` loop, are
**not** discovered and will not appear in `--help`, completion, or
dispatch. If a command is missing, make its registration a top-level,
statically-visible declaration.

## Anti-patterns

- **Don't register commands dynamically.** A loop like
  `for name in names: group.command(...)` or a factory that builds
  commands at import time produces nothing — the static parser can't see
  it. Declare each command at module level (see the static-only contract
  above).
- **Don't bypass the decorator surface.** Defining a function and
  then calling `register(...)` directly skips the manifest builder.
  Always `@command` or `@<group>.command`.
- **Don't reach into `toolr._*` internals.** Those modules are
  implementation detail; the public surface is exactly the names in
  `from toolr import (...)`, which `references/commands.md` lists.
- **Don't pass `description=` and `docstring=` to the same
  `command_group(...)`.** It raises. Pick one — `docstring=__doc__`
  is the canonical form when the module's docstring is the long
  description.
- **Don't write your own `argparse` subparser.** toolr owns the
  parser; you describe shape via decorators and type hints.
- **Don't recompute the repo root from `__file__`.** No
  `REPO_ROOT = Path(__file__).parents[1]`. Use `ctx.repo_root`.
- **Don't add an `__init__.py` to `tools/`.** It's a namespace
  package on purpose; a package init file is unnecessary and shadows
  the implicit-namespace behaviour. Import siblings by their full
  `tools.<module>` path.

## References

- [`references/types.md`](references/types.md) — the supported
  parameter-type table and the path types, generated from
  toolr's own type catalogue.
- [`references/arguments.md`](references/arguments.md) — how each
  parameter shape (positionals, `T | None`, flags, `Literal`/enums,
  `list[T]`, `*args`, path types, module-level aliases, tuples,
  `Count`) becomes a CLI argument, extracted from the docs.
- [`references/external-sources.md`](references/external-sources.md) —
  grafting existing argparse scripts or Django management commands
  under a `DispatchCommand` dispatcher: the config table, the payload
  fields, and worked Django and plain-argparse examples, extracted from
  the docs.
- [`references/commands.md`](references/commands.md) — every name
  exposed by `import toolr`. Signatures, defaults, annotations, and
  docstrings, regenerated from `toolr.__all__` on every release.
  Treat it as the source of truth for the decorator API.
- [`references/docstrings.md`](references/docstrings.md) — exactly
  which Google-style section headers toolr's docstring parser
  recognises and how each is rendered. Generated from the same
  `KNOWN_SECTION_HEADERS` table the parser reads at runtime.
- [`references/testing.md`](references/testing.md) — every name
  exposed by `import toolr.testing`. Signatures and docstrings for
  `CommandsTester`, `ContextForTesting`, `RunMock`, `make_command_result`,
  and `make_context`, regenerated from `toolr.testing.__all__` on every
  release. Treat it as the source of truth for the testing API — the
  section below is a summary, not the full contract.
- [`references/testing-examples.md`](references/testing-examples.md) — worked
  examples covering `RunMock`/`make_context` (mocking `ctx.run`) and
  `prompt_input=` (mocking `ctx.prompt`), copied verbatim from real tests
  under `tests/skill_examples/` that run in CI. Never hand-edited — if one
  looks wrong, the source test is wrong (fix it and regenerate, don't patch
  the reference).

## Local feedback loop

- `toolr <group> --help` — list commands in the group; if yours is
  missing, the manifest builder rejected it.
- `toolr <group> <cmd> --help` — full per-command help.
- `toolr project manifest rebuild` — unconditionally regenerate the
  manifest, bypassing freshness detection.
- On a manifest error, the message points at the offending line in
  `tools/*.py`. Fix the source; the manifest auto-rebuilds on the
  next dispatch.

## Running your commands' tests

toolr reads every `*.py` under `tools/` for commands, so keep test files
out of it. Put your tests in the project's own tests tree, under
**`tests/tools/`**, mirroring the source layout:
`tools/mypackage/ledger.py` → `tests/tools/mypackage/test_ledger.py`. For a
single file with multiple commands, use one subdirectory per module with one
test file per command — `tools/db.py`'s `add`/`remove` commands →
`tests/tools/db/test_add.py` / `tests/tools/db/test_remove.py` — rather than
piling every command's tests into one `tests/tools/test_db.py`. Give `tests/`
and every directory below it an `__init__.py`, or pytest imports
`tests/tools/` as a second `tools` package. Keep fixture data, such as a
sample `tools/` tree, in a `files/` directory next to the tests that use
it, without an `__init__.py`. Run them in the managed venv with:

```sh
toolr project venv run -- pytest tests/tools/
```

This syncs the venv if stale, then runs `pytest` from it. No need to hand-build
the `"$(toolr project venv path)/bin/python" -m pytest …` invocation.

`import tools.*` resolving under pytest is handled automatically —
`toolr-py` (a dependency of every scaffolded `tools/pyproject.toml`) ships a
pytest plugin that appends the repo root to `sys.path` the moment pytest
starts. Nothing to configure.

`toolr.testing` provides the layers below for testing `@command`-decorated
functions themselves. Full signatures and docstrings live in
[`references/testing.md`](references/testing.md); this is a summary.

- **`CommandsTester`** — tests command *discovery* (that your
  `@command_group`/`@command` decorators registered what you expect), without
  spawning the real CLI.
- **`make_context`** — builds a real, usable `ContextForTesting` (a `Context`
  subclass) so you can call a decorated function directly and assert on what
  it did with `ctx.run`/`ctx.info`/`ctx.exit`, without going through the CLI
  at all. The returned context adds `stdout`/`stderr` properties (`ctx.info`
  and the other log lines go to `stderr`, not `stdout`; the per-method split
  is in [`references/testing.md`](references/testing.md)), and a `.replace(**changes)` method for building a modified copy mid-test
  (e.g. `ctx.replace(_run_impl=other_mock)`). Besides `run=` (below), it takes
  `chdir=` (override for `ctx.chdir`'s underlying `os.chdir`) and
  `prompt_input=` (canned answer(s) for `ctx.prompt` — a `str` raises
  `EOFError` once exhausted instead of hanging a test that over-reads it;
  **does not cover `ctx.prompt(..., password=True)`**, which always reads
  from the real TTY/stdin — patch `getpass.getpass` directly for that case).
- **`RunMock`** — the canonical double for `ctx.run`, passed to `make_context`
  as the `run=` override. Wraps a plain `unittest.mock.Mock` (not
  `MagicMock`), forwarding a fixed subset of `Mock`'s API
  (`assert_called_with`, `assert_called_once`, etc.) so misuse fails loudly
  rather than silently auto-mocking. Configure `.mock.return_value` or
  `.mock.side_effect` with a `CommandResult` built by `make_command_result`.
  `.mock.return_value` hands back the *same* result on every call and its
  `stdout`/`stderr` streams are read-once — fine for a single `ctx.run` call,
  but a command that calls `ctx.run` more than once needs `.mock.side_effect`
  instead (a callable returning a fresh `make_command_result(...)` per call,
  or a list of pre-built results).
- **`make_command_result`** — factory for genuine `CommandResult` objects,
  to configure a `RunMock` with.
- **`ConsoleVerbosity`** — the type `make_context(verbosity=...)` takes. The
  default, `NORMAL`, drops `ctx.debug`; pass `VERBOSE` to assert on it.
- **`DEFAULT_TEST_CONSOLE_WIDTH`** — the `width=` `make_context` gives its
  captured consoles by default (1000 columns). Deliberately absurd: a
  realistic width wraps any longish line, forcing every assertion on
  `ctx.stdout`/`ctx.stderr` to account for rich's wrapping. Pass a narrower
  `width=` explicitly only when the test is about wrapping itself.

See [`references/testing-examples.md`](references/testing-examples.md) for
worked examples wiring `RunMock` + `make_context` together, and mocking a
`ctx.prompt` confirmation with `prompt_input=`.

## Packaging is a different problem

If the user wants to **ship** an existing set of toolr commands as a
distributable Python plugin (so other projects can `pip install` and
get the commands), that is the `toolr-command-packaging` skill's job.
This skill does not cover wheel-building, manifest embedding, or PyPI
publishing — invoke the packaging skill for that work.

## CI is a different problem

If the user wants to **run** these commands in GitHub Actions
(a caller workflow that installs toolr, sets up the venv, and
runs `toolr <group> <cmd>`), that is the `toolr-ci-setup` skill's
job. This skill does not cover the `s0undt3ch/ToolR` action, pinning
policy, or CI cache shapes — invoke the CI-setup skill for that work.
