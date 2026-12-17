//! `open` on Windows (#18), pure: which Start menu entry an app name means,
//! and which folder a target names. The real backend (`win/open.rs`) reads
//! the Start menu's app list and the known folders and opens what these
//! rules pick, through the shell. The OS-neutral rules come first
//! (`freefall_client_core::open::classify`); these add what only Windows
//! knows. Adapted from upstream pull request 616 (reviewed, not merged
//! there), with shells, script hosts and programs in temporary or download
//! folders left out.
//!
//! - Names match the name Start shows exactly (case aside), or failing that
//!   the program's own file name; never by guess. When two different
//!   programs fit, nothing opens.
//! - Only programs, started as their Start entry says (`shell:AppsFolder\ID`):
//!   no arguments ever come from the model. The list also holds web links,
//!   documents and uninstallers; those never open.
//! - A folder opens only when it exists on a local drive; a known folder
//!   redirected to a network share does not open.

use freefall_client_core::open::{NEVER_APPS, NEVER_EXTENSIONS, NOT_FOUND};

use crate::winlist::exe_matches;

/// An entry of the Start menu's app list (`shell:AppsFolder`).
#[derive(Debug, Clone, Default, PartialEq)]
pub struct Entry {
    /// As shown in Start, in the user's language.
    pub name: String,
    /// AppUserModelID: starts the app through `shell:AppsFolder\<id>`.
    pub id: String,
    /// What the shortcut points at; None for Store apps.
    pub target: Option<String>,
    /// The shortcut passes its own arguments (Chrome's, or `cmd.exe /k x.bat`).
    pub args: bool,
}

fn file_name(path: &str) -> &str {
    path.rsplit(['\\', '/']).next().unwrap_or(path)
}

/// Folders a program must never be started from: anything downloaded or
/// unpacked there is not an installed app.
fn untrusted_place(path: &str) -> bool {
    let low = path.to_ascii_lowercase().replace('/', "\\");
    ["\\temp\\", "\\tmp\\", "\\downloads\\", "\\appdata\\local\\temp\\", "\\inetcache\\", "\\$recycle.bin\\"]
        .iter()
        .any(|p| low.contains(p))
        || low.starts_with("\\\\")
}

/// A shell or terminal under a name the exact list does not hold: Windows
/// PowerShell ISE (x86) (`powershell_ise.exe`), Git Bash and Git CMD,
/// Windows Terminal Preview, a WSL distribution (`Ubuntu`, a Store app).
fn shell_like(low: &str) -> bool {
    ["powershell", "pwsh", "bash", "git-cmd", "git cmd", "command prompt", "terminal", "wsl", "ubuntu", "debian",
     "kali-linux", "opensuse"]
        .iter()
        .any(|w| low.contains(w))
}

impl Entry {
    /// The program it runs, for a shortcut to one.
    fn exe(&self) -> Option<&str> {
        self.target
            .as_deref()
            .filter(|t| !t.contains("://") && t.to_ascii_lowercase().ends_with(".exe"))
    }
    /// A program Jump Master may start: not a web link, document, uninstaller,
    /// shell or script host, and not from a temporary or download folder.
    fn may_open(&self) -> bool {
        if self.id.is_empty() || self.id.chars().any(|c| c.is_control() || c == '"') {
            return false;
        }
        let name = self.name.to_lowercase();
        if NEVER_APPS.contains(&name.as_str())
            || name.starts_with("uninstall")
            || name.starts_with("remove ")
            || shell_like(&name)
            || shell_like(&self.id.to_lowercase())
        {
            return false;
        }
        match (self.target.as_deref(), self.exe()) {
            (_, Some(exe)) => {
                let file = file_name(exe).to_ascii_lowercase();
                let stem = file.trim_end_matches(".exe");
                let removes = ["unins", "unwise", "msiexec."].iter().any(|p| file.starts_with(p));
                !removes && !NEVER_APPS.contains(&stem) && !shell_like(stem) && !untrusted_place(exe)
            }
            // A target that is not a program: a document, a script, a link.
            (Some(t), None) => {
                let low = t.to_ascii_lowercase();
                t.starts_with("::{") && !NEVER_EXTENSIONS.iter().any(|e| low.ends_with(e)) && !low.contains("://")
            }
            (None, None) => self.id.contains('!'), // Store apps: Package_hash!App
        }
    }
}

/// The AppUserModelID of the one app `name` means, or why none opens.
pub fn pick_app(name: &str, entries: &[Entry]) -> Result<String, String> {
    let low = name.trim().to_lowercase();
    let apps: Vec<&Entry> = entries.iter().filter(|e| e.may_open()).collect();
    let shown: Vec<&Entry> = apps.iter().copied().filter(|e| e.name.to_lowercase() == low).collect();
    if !shown.is_empty() {
        return only(&shown);
    }
    // The program's own name: `chrome` is Google Chrome. Plain shortcuts
    // first, so `code` is the editor and not a prompt that runs it.
    for args in [false, true] {
        let programs: Vec<&Entry> = apps
            .iter()
            .copied()
            .filter(|e| e.args == args && e.exe().is_some_and(|t| exe_matches(t, name)))
            .collect();
        if !programs.is_empty() {
            return only(&programs);
        }
    }
    Err(NOT_FOUND.into())
}

/// The one app all candidates agree on: shortcuts to the same program agree.
fn only(found: &[&Entry]) -> Result<String, String> {
    let first = found[0];
    let same = |e: &&Entry| match (e.exe(), first.exe()) {
        (Some(a), Some(b)) => a.eq_ignore_ascii_case(b),
        _ => e.id == first.id,
    };
    if found.iter().all(same) {
        Ok(first.id.clone())
    } else {
        Err("open_refused: more than one app has that name; use the full name Start shows".into())
    }
}

/// Run `work` on a thread of its own and wait at most `limit` for it: a
/// stuck shell call must not hold up the session (and Esc twice). Once the
/// session has given up, the work must not open anything after all: `work`
/// asks its argument right before it opens, which answers false from the
/// moment the wait ended.
pub fn bounded<T: Send + 'static>(
    limit: std::time::Duration,
    work: impl FnOnce(&dyn Fn() -> bool) -> T + Send + 'static,
) -> Result<T, String> {
    use std::sync::Arc;
    use std::sync::atomic::{AtomicBool, Ordering};
    let given_up = Arc::new(AtomicBool::new(false));
    let gone = Arc::clone(&given_up);
    let (tx, rx) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let _ = tx.send(work(&|| !gone.load(Ordering::SeqCst)));
    });
    let out = rx.recv_timeout(limit);
    given_up.store(true, Ordering::SeqCst);
    out.map_err(|_| "open_timeout: Windows took too long to open it".to_string())
}

/// A folder may open only on a local drive: a known folder redirected to a
/// share (`\\server\home\Documents`) would send the person's credentials.
pub fn local_folder(path: &str) -> Result<String, String> {
    let p = path.trim();
    if matches!(p.as_bytes(), [d, b':', b'\\', ..] if d.is_ascii_alphabetic()) && !p[2..].contains([':', '"']) {
        Ok(p.to_string())
    } else {
        Err("open_refused: that folder is not on a local drive".into())
    }
}

/// The `canonicalize` result of a folder still on a local drive: a junction
/// to a share resolves to `\\?\UNC\...` and is refused.
pub fn still_local(canonical: &str) -> bool {
    let rest = canonical.strip_prefix(r"\\?\").unwrap_or(canonical);
    local_folder(rest).is_ok()
}

#[cfg(test)]
mod tests {
    use super::*;

    const CHROME: &str = r"C:\Program Files\Google\Chrome\Application\chrome.exe";

    fn start() -> Vec<Entry> {
        let e = |name: &str, id: &str, target: &str, args| Entry {
            name: name.into(),
            id: id.into(),
            target: (!target.is_empty()).then(|| target.into()),
            args,
        };
        vec![
            e("Notepad", "Np", r"C:\Windows\system32\notepad.exe", false),
            e("Google Chrome", "Chrome", CHROME, true),
            e("Editor", "Ed", r"C:\a\editor.exe", false),
            e("Editor", "Ed2", r"c:\A\EDITOR.EXE", false),
            e("Calculator", "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App", "", false),
            e("File Explorer", "Microsoft.Windows.Explorer", "::{52205FD8-5DFB-447D-801A-D0B52F2E83E1}", false),
            e("Command Prompt", "Cmd", r"C:\Windows\system32\cmd.exe", false),
            e("VS Prompt", "Vs", r"C:\Windows\system32\cmd.exe", true),
            e("Windows PowerShell", "Ps", r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe", false),
            e("Build Tools", "Bt", r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe", true),
            e("Updates", "U1", r"C:\a\update.exe", false),
            e("Updates", "U2", r"C:\b\update.exe", false),
            e("Website", "http://example.com/setup.exe", "http://example.com/setup.exe", false),
            e("Manual", "M", r"C:\a\manual.pdf", false),
            e("Script", "S", r"C:\a\run.bat", false),
            e("Game", "G", "steam://rungameid/440", false),
            e("Uninstall Suite", "Un", r"C:\a\suite.exe", false),
            e("Cleaner", "Cl", r"C:\b\unins000.exe", false),
            e("Suite Setup", "Rm", r"C:\Windows\System32\msiexec.exe", true),
            e("Helper", "H", r"C:\Users\me\Downloads\helper.exe", false),
            e("Tmp Tool", "T", r"C:\Users\me\AppData\Local\Temp\x\tool.exe", false),
            e("Share Tool", "St", r"\\server\apps\tool.exe", false),
            e("Windows PowerShell ISE (x86)", "Ise", r"C:\Windows\SysWOW64\WindowsPowerShell\v1.0\PowerShell_ISE.exe", false),
            e("Git Bash", "Gb", r"C:\Program Files\Git\git-bash.exe", false),
            e("Git CMD", "Gc", r"C:\Program Files\Git\git-cmd.exe", false),
            e("Terminal Preview", "Microsoft.WindowsTerminalPreview_8wekyb3d8bbwe!App", "", false),
            e("Ubuntu", "CanonicalGroupLimited.Ubuntu_79rhkp1fndgsc!ubuntu", "", false),
        ]
    }

    #[test]
    fn finds_apps_by_shown_name_then_by_program() {
        assert_eq!(pick_app("calculator", &start()).unwrap(), "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App");
        assert_eq!(pick_app("Notepad", &start()).unwrap(), "Np");
        assert_eq!(pick_app("notepad", &start()).unwrap(), "Np");
        for name in ["Google Chrome", "chrome"] {
            assert_eq!(pick_app(name, &start()).unwrap(), "Chrome", "{name}");
        }
        assert_eq!(pick_app("Editor", &start()).unwrap(), "Ed", "two shortcuts, one program");
        assert_eq!(pick_app("File Explorer", &start()).unwrap(), "Microsoft.Windows.Explorer");
    }

    #[test]
    fn never_a_shell_a_script_a_download_a_link_or_a_guess() {
        for name in [
            "Command Prompt", "cmd", "VS Prompt", "Windows PowerShell", "powershell", "Build Tools",
            "Website", "Manual", "Script", "Game", "Uninstall Suite", "Cleaner", "unins000", "Suite Setup",
            "msiexec", "Helper", "helper", "Tmp Tool", "Share Tool", "chrom", "",
            "Windows PowerShell ISE (x86)", "powershell_ise", "Git Bash", "git-bash", "Git CMD", "git-cmd",
            "Terminal Preview", "Ubuntu",
        ] {
            assert!(pick_app(name, &start()).is_err(), "{name:?} must not open");
        }
        assert!(pick_app("Updates", &start()).unwrap_err().contains("more than one"));
    }

    #[test]
    fn an_open_the_session_gave_up_on_never_happens_later() {
        use std::sync::{Arc, Mutex};
        use std::time::Duration;
        let opened = Arc::new(Mutex::new(false));
        let o = Arc::clone(&opened);
        let r = bounded(Duration::from_millis(20), move |wanted| {
            std::thread::sleep(Duration::from_millis(100)); // a slow Start list
            if wanted() {
                *o.lock().unwrap() = true;
            }
        });
        assert!(r.unwrap_err().starts_with("open_timeout:"));
        std::thread::sleep(Duration::from_millis(200));
        assert!(!*opened.lock().unwrap(), "opened after the session reported open_timeout");
        assert_eq!(bounded(Duration::from_secs(5), |wanted| wanted()), Ok(true));
    }

    #[test]
    fn folders_open_only_on_a_local_drive() {
        assert_eq!(local_folder(r"C:\Users\me\Downloads").unwrap(), r"C:\Users\me\Downloads");
        for p in [r"\\server\home\Documents", r"\\?\C:\x", "C:", r"C:\x:y", "Documents"] {
            assert!(local_folder(p).is_err(), "{p}");
        }
        assert!(still_local(r"\\?\C:\Users\me\Reports"));
        assert!(!still_local(r"\\?\UNC\server\share\x"));
    }
}
