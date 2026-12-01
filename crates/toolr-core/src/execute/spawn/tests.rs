use super::*;
use std::ffi::{OsStr, OsString};
use std::path::PathBuf;

#[test]
fn spawn_with_nonexistent_python_returns_io_error() {
    let bogus = PathBuf::from("/definitely/not/a/real/python-binary-xyz");
    let result = spawn_runner(&bogus, Path::new("/tmp/whatever.json"), Path::new("/tmp"));
    assert!(result.is_err());
}

#[test]
fn spawn_runner_passes_safe_path_flag_before_module() {
    // We can't run a real interpreter here; assert the argv we build.
    let args = runner_args();
    assert_eq!(args, ["-P", "-m", "toolr._runner"]);
}

#[test]
fn runner_command_leaves_a_user_set_io_encoding_alone() {
    let cmd = runner_command(
        Path::new("python"),
        Path::new("spec.json"),
        Path::new("."),
        true,
        None,
    );
    assert!(cmd.get_envs().all(|(k, _)| k != "PYTHONIOENCODING"));
}

fn path_env(cmd: &Command) -> Option<OsString> {
    cmd.get_envs()
        .find(|(k, _)| *k == "PATH")
        .and_then(|(_, v)| v.map(OsString::from))
}

/// An absolute path on every platform (`/venv/bin` has no drive letter on Windows).
fn abs(name: &str) -> PathBuf {
    std::env::temp_dir().join(name)
}

#[test]
fn path_with_prepended_puts_the_dir_first() {
    let (a, b) = (abs("usr-bin"), abs("bin"));
    let existing = std::env::join_paths([&a, &b]).unwrap();
    let got = path_with_prepended(&abs("venv-bin"), Some(&existing)).unwrap();
    let entries: Vec<_> = std::env::split_paths(&got).collect();
    assert_eq!(entries, [abs("venv-bin"), a, b]);
}

#[test]
fn path_with_prepended_gives_the_dir_alone_for_unset_or_empty_path() {
    for existing in [None, Some(OsStr::new(""))] {
        let got = path_with_prepended(&abs("venv-bin"), existing).unwrap();
        let entries: Vec<_> = std::env::split_paths(&got).collect();
        assert_eq!(entries, [abs("venv-bin")]);
    }
}

#[test]
fn path_with_prepended_skips_a_relative_dir() {
    assert!(path_with_prepended(Path::new("venv/bin"), None).is_none());
    assert!(path_with_prepended(Path::new(""), None).is_none());
}

#[test]
fn path_with_prepended_skips_a_dir_holding_the_separator() {
    // `:` separates entries on Unix; Windows can't quote a `"` into one.
    let odd = if cfg!(windows) { "odd\"dir" } else { "odd:dir" };
    assert!(path_with_prepended(&abs(odd), None).is_none());
}

#[test]
fn runner_command_prepends_the_interpreter_dir_to_path() {
    let (venv_bin, usr_bin) = (abs("venv-bin"), abs("usr-bin"));
    let cmd = runner_command(
        &venv_bin.join("python"),
        Path::new("spec.json"),
        Path::new("."),
        true,
        Some(usr_bin.as_os_str()),
    );
    let expected = std::env::join_paths([&venv_bin, &usr_bin]).unwrap();
    assert_eq!(path_env(&cmd).unwrap(), expected);
}

#[test]
fn runner_command_leaves_path_alone_for_a_bare_interpreter_name() {
    let cmd = runner_command(
        Path::new("python"),
        Path::new("spec.json"),
        Path::new("."),
        true,
        Some(abs("usr-bin").as_os_str()),
    );
    assert!(path_env(&cmd).is_none());
}

/// Runs a stand-in interpreter that records `PYTHONIOENCODING` as it sees it.
#[cfg(unix)]
fn io_encoding_seen_by_child(user_value: Option<&str>) -> String {
    use crate::test_env::EnvGuard;
    use std::os::unix::fs::PermissionsExt;

    let mut env = EnvGuard::write();
    match user_value {
        Some(v) => env.set("PYTHONIOENCODING", v),
        None => env.remove("PYTHONIOENCODING"),
    }
    let dir = tempfile::TempDir::new().unwrap();
    let python = dir.path().join("fake-python");
    std::fs::write(
        &python,
        "#!/bin/sh\nprintf '%s' \"${PYTHONIOENCODING-unset}\" > \"$TOOLR_SPEC_FILE.out\"\n",
    )
    .unwrap();
    std::fs::set_permissions(&python, std::fs::Permissions::from_mode(0o755)).unwrap();
    let spec = dir.path().join("spec.json");
    let mut child = spawn_runner(&python, &spec, dir.path()).unwrap();
    assert!(child.wait().unwrap().success());
    std::fs::read_to_string(dir.path().join("spec.json.out")).unwrap()
}

#[cfg(unix)]
#[test]
fn spawned_runner_sees_utf8_stdio_unless_the_user_chose() {
    assert_eq!(io_encoding_seen_by_child(None), "utf-8");
    assert_eq!(io_encoding_seen_by_child(Some("latin-1")), "latin-1");
    assert_eq!(io_encoding_seen_by_child(Some("")), "utf-8");
}

/// Runs a stand-in interpreter that records the `PATH` it was started with.
#[cfg(unix)]
#[test]
fn spawned_runner_sees_its_own_dir_first_on_path() {
    use crate::test_env::EnvGuard;
    use std::os::unix::fs::PermissionsExt;

    let mut env = EnvGuard::write();
    env.set("PATH", "/usr/bin:/bin");
    let dir = tempfile::TempDir::new().unwrap();
    let python = dir.path().join("fake-python");
    std::fs::write(
        &python,
        "#!/bin/sh\nprintf '%s' \"$PATH\" > \"$TOOLR_SPEC_FILE.out\"\n",
    )
    .unwrap();
    std::fs::set_permissions(&python, std::fs::Permissions::from_mode(0o755)).unwrap();
    let spec = dir.path().join("spec.json");
    let mut child = spawn_runner(&python, &spec, dir.path()).unwrap();
    assert!(child.wait().unwrap().success());
    let seen = std::fs::read_to_string(dir.path().join("spec.json.out")).unwrap();
    assert_eq!(seen, format!("{}:/usr/bin:/bin", dir.path().display()));
}
