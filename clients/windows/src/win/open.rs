//! `open` on Windows (#18): the Start menu's app list (`shell:AppsFolder`),
//! the known folders and the shell. What a target may be is decided in
//! `freefall_client_core::open` and [`crate::open`]; this file only asks
//! Windows and starts what those rules picked. Adapted from upstream pull
//! request 616.
//!
//! Everything runs on its own thread with its own COM apartment and a time
//! limit, so neither a stuck shell extension nor a slow app holds up the
//! session (and with it Esc twice). Nothing here waits for the opened app.
//! In Drive (`front`) the opened app may take the foreground, as the
//! original's Mac app activates it; in Background it is only started. The
//! session stays bound to the app the person shared, whatever opens.

use std::time::Duration;

use freefall_client_core::open::{KnownFolder, NOT_FOUND, OpenTarget};
use windows::Win32::Foundation::PROPERTYKEY;
use windows::Win32::Storage::EnhancedStorage::{PKEY_Link_Arguments, PKEY_Link_TargetParsingPath};
use windows::Win32::System::Com::{
    COINIT_APARTMENTTHREADED, COINIT_DISABLE_OLE1DDE, CoInitializeEx, CoTaskMemFree, CoUninitialize,
};
use windows::Win32::UI::Shell::{
    BHID_EnumItems, FOLDERID_AppsFolder, FOLDERID_Desktop, FOLDERID_Documents, FOLDERID_Downloads, FOLDERID_Music,
    FOLDERID_Pictures, FOLDERID_Profile, FOLDERID_Videos, IEnumShellItems, IShellItem, IShellItem2, KF_FLAG_DEFAULT,
    SEE_MASK_FLAG_NO_UI, SEE_MASK_NOASYNC, SHELLEXECUTEINFOW, SHGetKnownFolderItem, SHGetKnownFolderPath, SIGDN,
    SIGDN_NORMALDISPLAY, SIGDN_PARENTRELATIVEPARSING, ShellExecuteExW,
};
use windows::Win32::UI::WindowsAndMessaging::{ASFW_ANY, AllowSetForegroundWindow, SW_SHOWNORMAL};
use windows::core::{HSTRING, Interface, PCWSTR, PWSTR};

use crate::open::{self, Entry};

/// How long one open may take before the session hears `open_timeout`.
const LIMIT: Duration = Duration::from_secs(5);

/// Open what the rules allowed. Returns `observed.via`.
pub fn open(target: &OpenTarget, front: bool) -> Result<&'static str, String> {
    let target = target.clone();
    if front {
        // Let the app that opens come to the front. Windows grants it only
        // when this process may set the foreground itself; otherwise the
        // app flashes in the taskbar and the brain sees it is not in front.
        // SAFETY: no pointers; failure only means Windows said no.
        unsafe {
            let _ = AllowSetForegroundWindow(ASFW_ANY);
        }
    }
    on_shell_thread(move |wanted| open_target(&target, wanted))?
}

fn open_target(target: &OpenTarget, wanted: &dyn Fn() -> bool) -> Result<&'static str, String> {
    match target {
        OpenTarget::App { name } => {
            let id = open::pick_app(name, &entries())?;
            shell_open(&format!("shell:AppsFolder\\{id}"), wanted)
        }
        OpenTarget::Known { folder } => folder_open(&known_folder(*folder).ok_or(NOT_FOUND)?, wanted),
        OpenTarget::Folder { path } => folder_open(path, wanted),
        OpenTarget::Link { url } | OpenTarget::Mail { url } => shell_open(url, wanted),
    }
}

/// An existing folder on a local drive, still local once junctions are
/// followed, shown in Explorer.
fn folder_open(path: &str, wanted: &dyn Fn() -> bool) -> Result<&'static str, String> {
    let path = open::local_folder(path)?;
    let p = std::path::Path::new(&path);
    if !p.is_dir() {
        return Err(NOT_FOUND.into());
    }
    let canonical = std::fs::canonicalize(p).map_err(|_| NOT_FOUND.to_string())?;
    if !open::still_local(&canonical.to_string_lossy()) {
        return Err("open_refused: that folder is not on a local drive".into());
    }
    shell_open(&path, wanted)
}

/// ShellExecuteExW with the default verb and no parameters: no argument
/// ever comes from the model. Nothing opens once the session gave up
/// waiting (it already reported open_timeout).
fn shell_open(file: &str, wanted: &dyn Fn() -> bool) -> Result<&'static str, String> {
    if !wanted() {
        return Err("open_timeout: Windows took too long to open it".into());
    }
    let file = HSTRING::from(file);
    let mut info = SHELLEXECUTEINFOW {
        cbSize: size_of::<SHELLEXECUTEINFOW>() as u32,
        fMask: SEE_MASK_NOASYNC | SEE_MASK_FLAG_NO_UI,
        lpFile: PCWSTR(file.as_ptr()),
        nShow: SW_SHOWNORMAL.0,
        ..Default::default()
    };
    // SAFETY: cbSize is set and `file` outlives the call.
    unsafe { ShellExecuteExW(&mut info) }.map_err(|_| "open_failed: Windows could not open it".to_string())?;
    Ok("shell")
}

/// The shell wants its own apartment; a stuck call must not hold up Esc twice.
fn on_shell_thread<T: Send + 'static>(
    work: impl FnOnce(&dyn Fn() -> bool) -> T + Send + 'static,
) -> Result<T, String> {
    open::bounded(LIMIT, move |wanted| {
        // SAFETY: this thread's own apartment, left again below when entered.
        let com = unsafe { CoInitializeEx(None, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE) }.is_ok();
        let out = work(wanted);
        if com {
            // SAFETY: pairs with the successful CoInitializeEx above.
            unsafe { CoUninitialize() };
        }
        out
    })
}

/// A string the shell allocated, freed once.
fn take(s: windows::core::Result<PWSTR>) -> Option<String> {
    let s = s.ok()?;
    // SAFETY: a NUL-terminated string the shell allocated, read once and freed once.
    let text = unsafe { s.to_string() }.ok();
    unsafe { CoTaskMemFree(Some(s.0 as *const _)) };
    text.filter(|t| !t.is_empty())
}

fn entry(item: &IShellItem) -> Option<Entry> {
    // SAFETY: reads on a live shell item; every returned string goes to `take`.
    let shown = |form: SIGDN| take(unsafe { item.GetDisplayName(form) });
    let item2: IShellItem2 = item.cast().ok()?;
    // SAFETY: as above.
    let link = |key: &PROPERTYKEY| take(unsafe { item2.GetString(key) });
    Some(Entry {
        name: shown(SIGDN_NORMALDISPLAY)?,
        id: shown(SIGDN_PARENTRELATIVEPARSING)?,
        target: link(&PKEY_Link_TargetParsingPath),
        args: link(&PKEY_Link_Arguments).is_some(),
    })
}

/// The Start menu's app list.
fn entries() -> Vec<Entry> {
    // SAFETY: COM calls on this thread's apartment; the enumerator is owned.
    let items = unsafe {
        SHGetKnownFolderItem::<IShellItem>(&FOLDERID_AppsFolder, KF_FLAG_DEFAULT, None)
            .and_then(|apps| apps.BindToHandler::<_, IEnumShellItems>(None, &BHID_EnumItems))
    };
    let Ok(items) = items else { return Vec::new() };
    let next = || {
        let mut item = [None];
        // SAFETY: one valid out slot for one item.
        unsafe { items.Next(&mut item, None) }.ok()?;
        item[0].take()
    };
    std::iter::from_fn(next).take(4096).filter_map(|i| entry(&i)).collect()
}

fn known_folder(folder: KnownFolder) -> Option<String> {
    let id = match folder {
        KnownFolder::Home => FOLDERID_Profile,
        KnownFolder::Desktop => FOLDERID_Desktop,
        KnownFolder::Documents => FOLDERID_Documents,
        KnownFolder::Downloads => FOLDERID_Downloads,
        KnownFolder::Pictures => FOLDERID_Pictures,
        KnownFolder::Music => FOLDERID_Music,
        KnownFolder::Videos => FOLDERID_Videos,
    };
    // SAFETY: a constant folder id; the returned string goes to `take`.
    take(unsafe { SHGetKnownFolderPath(&id, KF_FLAG_DEFAULT, None) })
}
