# CLAUDE.md

Agent context for this repo. For human-contributor setup see [`CONTRIBUTING.md`](./CONTRIBUTING.md).

This file is canonical for agent behavior in this repo. Rules here override the
agent's default skills and memory when they conflict.

---

## Facts

### Workspace layout

Cargo workspace, four crates, one Python package:

- `crates/toolr-core/` — pure-Rust lib (parser, manifest, freshness, completion engine). No `pyo3`.
  New dependencies are `optional = true` and listed as `dep:<name>` in the `full` feature; toolr-py
  builds without `full` and links only `command` and `docstrings` (see `CONTRIBUTING.md`).
- `crates/toolr/` — the `toolr` binary (clap CLI, dispatch, subprocess control).
- `crates/toolr-py/` — `pyo3` extension + Python source at `crates/toolr-py/python/toolr/`.
  Ships as the `toolr-py` wheel.
- `crates/xtask/` — workspace automation; `cargo xtask <task>`.

Two wheels ship at the same version: `toolr` (binary-only) and `toolr-py` (Python + extension).

### Commands

All tooling is driven by [mise](https://mise.jdx.dev/) — never `brew install` Python/Rust/uv directly.

```sh
mise install                      # pinned tool versions from mise.toml
uv sync --all-extras --dev        # Python deps
prek install --install-hooks      # pre-commit hooks (prek, not pre-commit)

mise run test                     # umbrella: skill-refs drift gate + cargo test --workspace + pytest
cargo test -p toolr-core          # Rust unit
cargo test -p toolr --test '*'    # Rust integration (assert_cmd against the built binary)
uv run pytest                     # Python unit
uv run pytest -m distribution     # slow, opt-in; builds real wheels

cargo run -p toolr -- --help                                   # dogfood the dev binary
cargo run -p toolr -- self build-manifest toolr_example_plugin

prek run --all-files              # run every pre-commit hook
```

### Coverage

Codecov gates every PR (`.codecov.yml`): changed lines need **99% patch coverage**, and each crate's
project coverage can't drop below its base. `tests/`, `crates/*/tests`, `crates/toolr-py/src`,
`crates/toolr-core/src/complete/scripts` and Rust unit tests (`src/**/tests.rs`, `src/**/*_test.rs`) are
ignored.

```sh
# Rust: the CI command, with lcov output for local inspection (several minutes)
cargo llvm-cov --workspace --exclude toolr-py --tests --lcov \
  --output-path target/coverage/lcov.info -- --test-threads=1
# Python
uv run coverage run -m pytest && uv run coverage report
```

For patch coverage, run `cargo xtask patch-coverage --base <base>` against that lcov file. It fails
under 99% and lists the missed changed lines. `<base>` is the PR's base branch, not always `main`
for a stacked PR.

Close a gap with a real test that drives the public API with real inputs, not a mock of internals
that don't need mocking. If the code is awkward to reach, extract a small testable helper. A line
holding only a closing `)?;` that `llvm-cov` reports as 0 hits is a tooling artefact: reformat the
call so the `?` shares a line with real code, don't write a test for it. Never delete or gate code
to dodge the metric.

### Where things live

- Release notes queue: `release-notes/` (one file per note; folded into `CHANGELOG.md` on release).
- **Specs (live):** `specs/<YYYY-MM-DD>-<topic>-design.md` and `<…>-plan.md`.
  Override the brainstorming-skill default of `docs/superpowers/specs/` — this repo uses top-level
  `specs/`. See `specs/README.md`.
- **Specs (archive):** `specs/archive/<year>/`. Move with `git mv` in the implementing PR (see
  *Archive specs as the last implementation step* below).
- Adding a `toolr.types` supported type: the checklist is "Adding a supported type" in
  `CONTRIBUTING.md`. The compiler enforces only the Rust `match` steps.
- Built-in completion entries: `crates/toolr/src/builtin_completions.rs` (derived from `cli::build_command`).
- Rust unit tests: `src/foo.rs` declares `#[cfg(test)] mod tests;` and the tests go in `src/foo/tests.rs`
  (one per module; see "Tests" in `CONTRIBUTING.md`). The `check-tests-layout` hook rejects inline ones.
- Static manifest parser: `crates/toolr-core/src/parser/`.
- Tab-completion freshness: `crates/toolr-core/src/complete/freshness.rs`.
- Reference plugin / example: `examples/plugin-package/`.
- Pre-commit hook commands (project-local): `tools/precommit/` (`toolr pre-commit <command>`).
- Tests for project-local tools live in `tests/tools/`, one directory per module mirroring `tools/`, one
  file per command as a rule of thumb: `tools/release_notes.py`'s `add` →
  `tests/tools/release_notes/test_add.py`, `tools/precommit/foo.py`'s `check-foo` →
  `tests/tools/precommit/foo/test_check_foo.py`. Keep tests out of `tools/`: toolr scans every `*.py`
  there for commands.
- Every directory under `tests/` that holds a `.py` file has an `__init__.py` (no namespace packages), so
  test modules import as `tests.…` and can't shadow real packages such as `tools`.
- Test fixtures, Python or not, live in a `files/` directory next to the tests that use them; `files/`
  trees are data, not packages.
- `toolr pre-commit check-tests-layout` enforces both, and rejects a `test_*.py` directly in `tests/`.
- Skills shipped from this repo:
  `skills/toolr-ci-setup/`, `skills/toolr-command-authoring/`, `skills/toolr-command-packaging/`.

---

## Working rules

### Decisions (when)

- **Scale verification to PR scope.** Doc-only PR → `prek run --all-files` + `mkdocs build --strict`
  covers it. Touched Rust or Python? Run the full umbrella `mise run test`.
- **Monitor long `cargo test --workspace` runs.** They can stall. Poll output every 30–60s rather
  than fire-and-forget.
- **Brainstorming writes the design, then the plan.** `/superpowers:brainstorming` saves to
  `specs/<YYYY-MM-DD>-<topic>-design.md`; `/superpowers:writing-plans` saves to
  `specs/<YYYY-MM-DD>-<topic>-plan.md`. Never `docs/superpowers/specs/`.
- **Deciding a `0.X.0` vs `0.x.Y` release.** `tools/version.py::bump` takes the target version as
  an explicit input — it doesn't compute one from commit history. Before a release, judge the bump
  by reading the `release-notes/` content and `git log <last-tag>..HEAD` (or the merged PRs since)
  together: any `feat(...)` commit, or narrative text describing new/changed behavior rather than a
  pure bug fix, means minor (`0.X.0`); a release containing only `fix(...)`/`docs(...)`/`chore(...)`
  work is a patch (`0.x.Y`). Conventional Commit prefixes alone aren't sufficient — a PR can carry a
  `feat` commit for internal refactoring with no user-visible new capability, and `release-notes/` is
  what actually ships in the notes, so read both. Pre-releases (`X.Y.Z-rc.N`) follow "Pre-releases" in
  [`release-notes/README.md`](release-notes/README.md).

### Actions (how)

- **Bump `RUNNER_SCHEMA_VERSION` and `SCHEMA_VERSION` together** when changing the runner JSON spec
  on either side:
    - `crates/toolr-core/src/execute/spec.rs::RUNNER_SCHEMA_VERSION`
    - `crates/toolr-py/python/toolr/_runner.py::SCHEMA_VERSION`

  Each carries a doc comment listing which changes require a bump. CI fails when they disagree.

- **Queue release notes with `toolr release-notes add --text "…"`** for every user-visible change;
  `--append --text` adds to the branch's existing note. Note-only commits use `docs(release-notes): …`.
  Start breaking notes with `**Breaking:**`. When no note is needed, add a `Release-Notes: skip`
  trailer. Pre-check with `toolr release-notes check --base <parent branch>`. Never recreate
  `UNRELEASED.md`. **Never hand-edit `CHANGELOG.md`** — `git-cliff` regenerates it on release from
  Conventional Commits. Full gate rules: [`release-notes/README.md`](release-notes/README.md).

- **Regenerate doc snippets, don't hand-edit them.** `toolr pre-commit regen-doc-snippets`
  captures `toolr` output into `docs/**/*.txt` from `docs/.fixtures/sample-repo/`.

- **Regenerate skill refs after public-surface changes.** `cargo xtask build-skill-refs --check`
  runs first in `mise run test` and CI. Regen with `cargo xtask build-skill-refs` and commit.
  "Public surface" means every `__all__` the generators walk — currently `toolr.__all__` and
  `toolr.testing.__all__` (`crates/xtask/src/build_skill_refs/authoring.rs`). The check only
  catches drift for `__all__` lists it already knows about: adding a **new** `__all__`-exporting
  module (another `toolr.*` sub-package, a new skill's own reference set) needs a new generator
  registered in `crates/xtask/src/build_skill_refs/mod.rs::run`, or the CLI/testing/whatever
  surface it documents can silently drift with `--check` still green. When adding a name to an
  existing `__all__`, also check by hand whether any skill's prose (not just its generated
  `references/*.md`) mentions that API by name and needs updating — the generator only keeps the
  reference tables current, not the skill's narrative sections.

- **Security fixes bypass the 7-day dependency cooldown.** uv's `exclude-newer` in
  `pyproject.toml` can't tell an advisory fix apart, and Renovate's `uv lock` runs inherit it.
  When a fixed release is under 7 days old, add a per-package entry to `exclude-newer-package`.
  Set the cutoff just past the fixed release's PyPI upload time, so it resolves to exactly that
  release and not anything newer. Then run `uv lock --upgrade-package <pkg>` and drop the entry
  once the release ages out.

- **Stacked PRs use [git-spice](https://abhinav.github.io/git-spice/).** `git-spice branch create`
  and `git-spice branch submit --draft`. Don't `git checkout -b` + `git push` directly.

- **Conventional Commits** (`feat(cli): …`, `fix(parser): …`, `docs(internals): …`).
  `git-cliff` reads these on release.

- **No `--no-verify`** without a stated reason in the commit body. Pre-commit failures are signals.

- **Always run checks through prek** (`prek run <hook-id-or-alias> --all-files`, or
  `prek run --all-files` for the lot), never the tool directly: not `ruff`, `uv run ruff`,
  `cargo fmt`, `cargo clippy`, `uv run mypy` and so on. prek runs the tools mise installs from
  `mise.toml`, with the hook's file selection, flags and feature sets. A direct call picks those
  wrong: `ruff format .` also rewrites Markdown code blocks, and `cargo clippy` skips the lean
  `toolr-core`/`toolr-py` pass. Tests (`cargo test`, `pytest`, `mise run test`) aren't hooks; run
  them directly.

- **Python tests: factory fixtures over bare helpers** for `tmp_path`-based setup. Keep test
  imports top-of-file.

- **Python tests run in random order** (pytest-randomly; replay with
  `uv run pytest --randomly-seed=N`). The root conftest restores the working directory and the
  command-group registry after each test, so tests must not depend on order. A fixture no test requests by name is
  `autouse=True` and `_`-prefixed if it's needed, and deleted if it isn't; one tests request by name
  has no prefix.

- **Regression tests must reproduce the reported shape exactly, not a simplified stand-in.**
  If a fixture built to reproduce a bug report fails and the annotation/config shape looks
  incidental to fix, don't simplify the fixture to make the test pass — that can silently mask a
  second, real bug hiding behind the first (this happened during the #454 fix: weakening a test's
  annotation from `Environment | None` to a non-Optional `Environment` made it pass, but hid an
  unrelated `allowed_values`-goes-empty bug in the `Optional`-wrapping path that the original
  report's exact shape would have caught). When a fixture built from a bug report doesn't pass,
  treat that as a second finding to fix, not friction to remove.

- **Archive specs as the last implementation step.** When the implementing PR is otherwise ready,
  `git mv specs/<…>-design.md specs/archive/<year>/` (and the matching `-plan.md`). The archive
  move is the final commit before opening the PR — same PR as the implementation, not a follow-up.

### Off-limits (what not)

- **No cross-repo sharing infrastructure.** Declined. `toolr doctor` is the only live Option-C candidate.
