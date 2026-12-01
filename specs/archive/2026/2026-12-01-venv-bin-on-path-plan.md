# Put the tools venv `bin/` on `PATH` for dispatched commands

Ticket: [#774](https://github.com/s0undt3ch/ToolR/issues/774).

## Problem

`spawn_runner` (`crates/toolr-core/src/execute/spawn.rs`) runs `<venv python> -P -m toolr._runner` with `PATH`
inherited. A command that calls `shutil.which("ansible-galaxy")`, or `ctx.run("ansible-galaxy", …)`, can't
find console scripts installed in the tools venv. `toolr project venv run` / `venv shell` already prepend
the venv `bin/` (`crates/toolr/src/project.rs`); dispatch doesn't.

## Change

1. `crates/toolr-core/src/execute/spawn.rs`: in `runner_command`, set `PATH` to the interpreter's parent
   directory followed by the inherited `PATH`.
   - New private helper `path_with_prepended(dir, existing) -> Option<OsString>`; `None` when
     `std::env::join_paths` rejects an entry (a path containing the separator). In that case leave `PATH`
     untouched rather than fail the spawn.
   - `existing` comes from `std::env::var_os("PATH")`, passed in by `spawn_runner` like
     `user_set_io_encoding`, so `runner_command` stays pure and testable.
   - Skip when `python.parent()` is `None`, empty (bare `python`) or not absolute: a relative `PATH` entry
     would resolve against the child's cwd (`repo_root`), not the caller's.
   - A `None` or empty existing `PATH` yields the dir alone. `split_paths("")` yields one empty entry, and
     `join_paths` would then append an empty entry, which means the cwd (`repo_root`), so
     `ctx.run("foo")` could run `repo_root/foo`.
   - `resolved.python` is always `venv_dir/bin/python` (`Scripts/python.exe` on Windows) and is never
     canonicalised (`crates/toolr-core/src/venv/resolve.rs:96-100`), so `parent()` is the venv's own `bin/`
     even when the interpreter is a symlink.
2. Don't set `VIRTUAL_ENV` / `TOOLR_VENV`. Out of scope: `PATH` is what the ticket needs, and `VIRTUAL_ENV`
   changes behaviour of `uv`, `pip` and `python -m venv` inside commands.
3. Leave `prepend_to_path` in `project.rs` alone. Folding the two helpers together is a separate cleanup.
4. Docs: one sentence at `docs/writing-commands/context.md:110` (`ctx.which`): commands run with the tools
   venv's `bin/` first on `PATH`. Scope it to the inherited environment: `ctx.run(env=...)` replaces the
   environment (`utils/command.py:127-133`), so a caller-supplied `env` without `PATH` gets neither.
   `skills/` mentions no `PATH`; no skill change. No public-surface change, so no skill-ref regen.
5. Release note via `toolr release-notes add --text "…"`. It must say venv scripts now shadow system tools
   of the same name (`python`, `python3`, `pip`, and `toolr` if the venv has one).

## Tests (`crates/toolr-core/src/execute/spawn/tests.rs`)

- `path_with_prepended`: dir goes first; no existing `PATH` yields just the dir; empty existing yields just
  the dir (no trailing empty entry); entry containing the separator yields `None`; relative dir skipped.
  These cover the `None` and skip branches the 99% patch gate would otherwise flag.
- `runner_command` sets `PATH` to the interpreter dir plus the existing value; leaves it alone for a bare
  interpreter name.
- Unix integration: a stand-in interpreter records `$PATH`; the first entry is its own directory (same
  shape as `io_encoding_seen_by_child`).

## Out of scope

Windows `Scripts/` layout needs no special case: `python.parent()` is `Scripts/` there too.
