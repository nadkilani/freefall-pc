//! `open "..."` (#18), OS-neutral: what a target may be, before any OS looks
//! at it. Opening is how an assistant could leave its one approved app, so
//! the rules are narrow and every refusal is a code the planner can recover
//! from (nothing was opened):
//!
//! - an app, by the name Start shows (the OS backend matches it exactly
//!   against its known apps, never a path to a program);
//! - a known folder by name (Downloads, Documents, Desktop, Pictures, Music,
//!   Videos, Home) or a folder path on a drive (`C:\Users\me\Reports`);
//! - an `https://` or `http://` link, for the default browser;
//! - a `mailto:` address, which opens a draft in the mail app (nothing is
//!   sent: sending is a click the brain's gate asks about).
//!
//! Never: another scheme (`file:`, `ms-settings:` and every custom one), a
//! network path (`\\server\share`, which would send the
//! person's Windows credentials to that server), a `\\?\` path, a shell or
//! script host (cmd, PowerShell, wscript, mshta ...), a script or installer
//! by extension, or anything that could carry command-line arguments.
//!
//! A session opens only when started with `--open`, in Background or
//! Drive, and opening never changes which app is shared or acted on.

/// What `open` may name, after [`classify`].
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum OpenTarget {
    /// An app by its shown name, as written (case kept).
    App { name: String },
    /// A known folder.
    Known { folder: KnownFolder },
    /// A folder on a drive, with backslashes: `C:\Users\me\Reports`.
    Folder { path: String },
    /// An https or http link.
    Link { url: String },
    /// A `mailto:` link: a draft in the mail app.
    Mail { url: String },
}

impl OpenTarget {
    /// `observed.open` in the command result.
    pub fn kind(&self) -> &'static str {
        match self {
            OpenTarget::App { .. } => "app",
            OpenTarget::Known { .. } | OpenTarget::Folder { .. } => "folder",
            OpenTarget::Link { .. } => "link",
            OpenTarget::Mail { .. } => "mail",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum KnownFolder {
    Home,
    Desktop,
    Documents,
    Downloads,
    Pictures,
    Music,
    Videos,
}

/// Refused: the planner is told what does open on this computer.
pub const REFUSED: &str = "open_refused";
/// Not one app, folder or link the rules know.
pub const NOT_FOUND: &str = "open_not_found";

/// Shells, script hosts and system tools that run what they are given.
/// Never opened by name, whatever Start calls them.
pub const NEVER_APPS: &[&str] = &[
    "cmd",
    "command prompt",
    "powershell",
    "windows powershell",
    "powershell ise",
    "windows powershell ise",
    "pwsh",
    "terminal",
    "windows terminal",
    "wt",
    "wsl",
    "bash",
    "wscript",
    "cscript",
    "mshta",
    "rundll32",
    "regsvr32",
    "regedit",
    "registry editor",
    "msiexec",
    "run",
    "conhost",
    "explorer",
    "task scheduler",
    "taskschd",
    "mmc",
    "control",
    "certutil",
    "bitsadmin",
    "installutil",
    "msbuild",
    "python",
    "pythonw",
    "py",
    "node",
    "java",
    "javaw",
];

/// Extensions that run something when opened. A name ending in one is never
/// an app name here.
pub const NEVER_EXTENSIONS: &[&str] = &[
    ".bat", ".cmd", ".com", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".msi", ".msp", ".lnk",
    ".scr", ".hta", ".reg", ".cpl", ".pif", ".jar", ".py", ".pyw", ".appref-ms", ".url", ".inf", ".exe",
];

const MAX_NAME: usize = 64;
const MAX_PATH: usize = 260;
const MAX_URL: usize = 2048;

fn refused(why: &str) -> String {
    format!("{REFUSED}: {why}")
}

fn known(low: &str) -> Option<KnownFolder> {
    let low = low.strip_suffix(" folder").unwrap_or(low).trim();
    let low = low.strip_prefix("my ").or_else(|| low.strip_prefix("the ")).unwrap_or(low);
    Some(match low {
        "home" => KnownFolder::Home,
        "desktop" => KnownFolder::Desktop,
        "documents" => KnownFolder::Documents,
        "downloads" => KnownFolder::Downloads,
        "pictures" => KnownFolder::Pictures,
        "music" => KnownFolder::Music,
        "videos" => KnownFolder::Videos,
        _ => return None,
    })
}

/// `C:\...` or `C:/...`.
fn on_drive(s: &str) -> bool {
    matches!(s.as_bytes(), [d, b':', b'\\' | b'/', ..] if d.is_ascii_alphabetic())
}

/// A scheme as in a URL: letters, then `:`. A drive letter is not one.
fn scheme(s: &str) -> Option<&str> {
    let (head, _) = s.split_once(':')?;
    let mut chars = head.chars();
    let first = chars.next()?;
    (first.is_ascii_alphabetic() && chars.all(|c| c.is_ascii_alphanumeric() || "+.-".contains(c)) && !on_drive(s))
        .then_some(head)
}

/// What `open "target"` asks for, or why it never opens.
pub fn classify(target: &str) -> Result<OpenTarget, String> {
    let t = target.trim();
    if t.is_empty() || t.chars().any(|c| c.is_control()) {
        return Err(NOT_FOUND.into());
    }
    if t.starts_with("\\\\") || t.starts_with("//") {
        return Err(refused("network paths never open"));
    }
    if let Some(s) = scheme(t) {
        if s.eq_ignore_ascii_case("mailto") {
            return mail(t).map(|url| OpenTarget::Mail { url });
        }
        if !s.eq_ignore_ascii_case("https") && !s.eq_ignore_ascii_case("http") {
            return Err(refused("only web links, mail drafts, apps and folders open"));
        }
        return link(t, s.len()).map(|url| OpenTarget::Link { url });
    }
    if on_drive(t) {
        let path = t.replace('/', "\\");
        let rest = &path[2..];
        if path.len() > MAX_PATH
            || rest.contains(':')
            || rest.chars().any(|c| "\"*?<>|".contains(c))
            || path.split('\\').any(|part| part == "..")
        {
            return Err(refused("that is not a plain folder path"));
        }
        if let Some(ext) = NEVER_EXTENSIONS.iter().find(|e| path.to_ascii_lowercase().ends_with(*e)) {
            return Err(refused(&format!("{ext} files never open")));
        }
        return Ok(OpenTarget::Folder { path });
    }
    let low = t.to_lowercase();
    if let Some(folder) = known(&low) {
        return Ok(OpenTarget::Known { folder });
    }
    if t.contains(['\\', '/']) {
        return Err(refused("a folder needs its full path on a drive, such as C:\\Users"));
    }
    if t.chars().count() > MAX_NAME
        || t.starts_with(['-', '.'])
        || !t.chars().all(|c| c.is_alphanumeric() || " .-_+&'()".contains(c))
        || t.split_whitespace().any(|w| w.starts_with('-'))
    {
        return Err(refused("an app is opened by the name Start shows, nothing more"));
    }
    if let Some(ext) = NEVER_EXTENSIONS.iter().find(|e| low.ends_with(*e)) {
        return Err(refused(&format!("{ext} names never open; use the name Start shows")));
    }
    if NEVER_APPS.contains(&low.as_str()) {
        return Err(refused("shells, script hosts and system tools never open"));
    }
    Ok(OpenTarget::App { name: t.to_string() })
}

/// A `mailto:` link with an address or fields, and nothing that could
/// escape the mail app's argument: no spaces, quotes or backslashes (spaces
/// in a subject are written %20).
fn mail(url: &str) -> Result<String, String> {
    let rest = &url["mailto:".len()..];
    if url.len() > MAX_URL
        || rest.is_empty()
        || url.chars().any(|c| c.is_whitespace() || c.is_control() || "\"\\<>^`{|}".contains(c))
    {
        return Err(refused("that mail link has characters a link cannot have"));
    }
    Ok(url.to_string())
}

/// A web link with a host and nothing that could escape the browser's
/// argument: no spaces, quotes, backslashes, user info or empty port.
/// `scheme` is the length of `https` or `http`.
fn link(url: &str, scheme: usize) -> Result<String, String> {
    let bad = |why: &str| Err(refused(why));
    if url.len() > MAX_URL || url.chars().any(|c| c.is_whitespace() || "\"\\<>^`{|}".contains(c)) {
        return bad("that link has characters a link cannot have");
    }
    let rest = &url[scheme + 1..];
    let Some(rest) = rest.strip_prefix("//") else {
        return bad("a web link starts with https:// or http://");
    };
    let authority = rest.split(['/', '?', '#']).next().unwrap_or("");
    if authority.is_empty() || authority.contains('@') || authority.contains('%') || authority.ends_with(':') {
        return bad("that link has no plain host");
    }
    let (host, port) = match authority.rsplit_once(':') {
        Some((h, p)) if !h.ends_with(']') || authority.starts_with('[') => (h, Some(p)),
        _ => (authority, None),
    };
    if host.is_empty()
        || !host.chars().all(|c| c.is_alphanumeric() || ".-[]:".contains(c))
        || port.is_some_and(|p| p.parse::<u16>().map_or(true, |p| p == 0))
    {
        return bad("that link has no plain host");
    }
    Ok(url.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn app(n: &str) -> Result<OpenTarget, String> {
        Ok(OpenTarget::App { name: n.into() })
    }

    #[test]
    fn apps_by_name_known_folders_drive_folders_and_https_links() {
        assert_eq!(classify("Notepad"), app("Notepad"));
        assert_eq!(classify(" Google Chrome "), app("Google Chrome"));
        assert_eq!(classify("Paint 3D"), app("Paint 3D"));
        for (name, folder) in [
            ("Downloads", KnownFolder::Downloads),
            ("the Downloads folder", KnownFolder::Downloads),
            ("my documents", KnownFolder::Documents),
            ("Desktop", KnownFolder::Desktop),
            ("home", KnownFolder::Home),
        ] {
            assert_eq!(classify(name), Ok(OpenTarget::Known { folder }), "{name}");
        }
        assert_eq!(classify("C:/Users/me/Reports"), Ok(OpenTarget::Folder { path: r"C:\Users\me\Reports".into() }));
        for url in ["https://example.com", "https://example.com/a?b=1#c", "https://localhost:3000/"] {
            assert_eq!(classify(url), Ok(OpenTarget::Link { url: url.into() }), "{url}");
        }
        assert_eq!(classify("https://example.com").unwrap().kind(), "link");
        // Plain http and mail drafts open too, as in the original's Mac app.
        assert_eq!(classify("http://example.com/a"), Ok(OpenTarget::Link { url: "http://example.com/a".into() }));
        for url in ["mailto:someone@example.com", "mailto:a@example.com?subject=Hi%20there"] {
            assert_eq!(classify(url), Ok(OpenTarget::Mail { url: url.into() }), "{url}");
        }
        assert_eq!(classify("mailto:a@example.com").unwrap().kind(), "mail");
        assert_eq!(classify("Downloads").unwrap().kind(), "folder");
    }

    #[test]
    fn never_another_scheme_a_share_a_shell_a_script_or_arguments() {
        for t in [
            "file:///C:/Windows/System32/cmd.exe",
            "mailto:",
            "mailto:a@example.com?subject=a b",
            "mailto:a@example.com\"&calc",
            "http://user@example.com",
            "HTTP:example.com",
            "ms-settings:privacy",
            "search-ms:query=x",
            "javascript:alert(1)",
            "steam://run/1",
            "HTTPS:example.com",
            "https://user@example.com",
            "https://example.com:0",
            "https://example.com/a b",
            "https://example.com/\"x",
            r"\\server\share",
            "//server/share",
            r"\\?\C:\x",
            r"C:\x\..\..\Windows",
            r"C:\Users\me\run.bat",
            r"C:\Users\me\Downloads\setup.exe",
            r"C:\Users\me:stream",
            "cmd",
            "Command Prompt",
            "PowerShell",
            "Windows Terminal",
            "wscript",
            "mshta",
            "regedit",
            "explorer",
            "notepad.exe",
            "setup.msi",
            "run.bat",
            "script.ps1",
            "notepad /p secret.txt",
            "notepad --help",
            "-flag",
            "a|b",
            "a&&b;c",
            "Users\\me",
            "x\ny",
        ] {
            assert!(classify(t).is_err(), "{t:?} must never open: {:?}", classify(t));
        }
        assert!(classify("").unwrap_err().starts_with(NOT_FOUND));
        assert!(classify("cmd").unwrap_err().starts_with("open_refused:"));
    }
}
