//! Spawn the Python runner subprocess.

use std::ffi::{OsStr, OsString};
use std::io;
use std::path::Path;
use std::process::{Child, Command, Stdio};

/// The fixed argv (after the interpreter) for the runner.
///
/// `-P` enables safe-path mode (drops the implicit CWD `sys.path` entry); it is
/// a flag, so it is NOT inherited by child processes the command spawns.
fn runner_args() -> [&'static str; 3] {
    ["-P", "-m", "toolr._runner"]
}

/// Spawn `<python> -P -m toolr._runner` with:
///
/// - working directory set to `repo_root`, so the command runs from the
///   project root regardless of where the user invoked toolr (the
///   make/cargo convention). Child processes the command spawns inherit
///   this cwd. The runner itself no longer chdirs.
/// - `TOOLR_SPEC_FILE` set to `spec_path`.
/// - `PYTHONIOENCODING=utf-8`, unless the user set a non-empty value: on
///   Windows CPython before 3.15 would otherwise encode piped stdio with the
///   ANSI code page, which fails on characters such as `…`. Unlike UTF-8
///   mode it leaves `open()`'s default encoding alone. Child Python
///   processes inherit it.
/// - `PATH` starts with the interpreter's directory (the tools venv's `bin/`), so the
///   command and the processes it spawns find the venv's console scripts. Left as inherited
///   when that directory isn't absolute or can't be joined into a `PATH`.
/// - stdin/stdout/stderr inherited untouched (so Rich's TTY detection,
///   tools that read stdin, etc., all work).
pub fn spawn_runner(python: &Path, spec_path: &Path, repo_root: &Path) -> io::Result<Child> {
    runner_command(
        python,
        spec_path,
        repo_root,
        std::env::var_os("PYTHONIOENCODING").is_some_and(|v| !v.is_empty()),
        std::env::var_os("PATH").as_deref(),
    )
    .spawn()
}

fn runner_command(
    python: &Path,
    spec_path: &Path,
    repo_root: &Path,
    user_set_io_encoding: bool,
    inherited_path: Option<&OsStr>,
) -> Command {
    // nosemgrep: rust.actix.command-injection.rust-actix-command-injection.rust-actix-command-injection
    let mut cmd = Command::new(python);
    cmd.args(runner_args())
        .current_dir(repo_root)
        .env("TOOLR_SPEC_FILE", spec_path)
        .stdin(Stdio::inherit())
        .stdout(Stdio::inherit())
        .stderr(Stdio::inherit());
    if !user_set_io_encoding {
        cmd.env("PYTHONIOENCODING", "utf-8");
    }
    if let Some(path) = python
        .parent()
        .and_then(|dir| path_with_prepended(dir, inherited_path))
    {
        cmd.env("PATH", path);
    }
    cmd
}

/// `dir` followed by the entries of `existing`. `None` for a relative `dir` (it would resolve
/// against the child's cwd) or when `join_paths` rejects an entry. An empty `existing` counts as
/// unset: split, it gives one empty entry, which means the cwd.
fn path_with_prepended(dir: &Path, existing: Option<&OsStr>) -> Option<OsString> {
    if !dir.is_absolute() {
        return None;
    }
    let mut paths = vec![dir.to_path_buf()];
    if let Some(existing) = existing.filter(|e| !e.is_empty()) {
        paths.extend(std::env::split_paths(existing));
    }
    std::env::join_paths(paths).ok()
}

#[cfg(test)]
mod tests;
