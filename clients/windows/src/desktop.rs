//! The whole desktop (`--desktop`, `--display N`, no bound app): which
//! windows the element reader reads, pure. `win::ax` reads them with the
//! same UI Automation reader, limits and password rule as one app.
//!
//! - The window in front: the foreground top-level window (a Store app from
//!   its CoreWindow), the windows it belongs to (a dialog's owner), and that
//!   app instance's own windows above it (open menus and popups). Never a
//!   window that is not on the frame, an app on the exclusion list (or one
//!   whose program cannot be read while the list has names), nor this app's
//!   own windows (`--ui-pid`).
//! - The taskbar on the frame's display (Start, search, pinned and running
//!   apps, the tray's visible buttons). A running app's button names its
//!   window, so a button that names an excluded app is not listed.
//! - The windows of excluded apps, which full-screen frames black out:
//!   nothing under them is listed.
//!
//! `client.state` names the app in front (`front_app`) and reads its
//! focused element as for one app, never an excluded app's or this app's.

use freefall_client_core::privacy::AxNode;
use freefall_client_core::protocol::FrontUnread;

use crate::mask;
use crate::winlist::{self, RawWindow};

pub const NO_WINDOW: &str = "no window in front";
pub const OWN_WINDOW: &str = "the app's own window";
pub const EXCLUDED: &str = "an app on the exclusion list";
pub const OFF_FRAME: &str = "not on the frame";
pub const TASKBAR: &str = "the taskbar, read as the taskbar";
pub const NOT_RESPONDING: &str = "not responding";

/// What the brain is told of a window in front that was not read
/// (`ax.elements` `front_unread`), from the reason `win::ax` gives: only
/// that its app is not answering ("uia: not responding", Windows calls it
/// hung or UI Automation ran out of time). Every other reason (no window,
/// an excluded app, this app's own window, an app that exited) says nothing.
pub fn front_unread(why: &str) -> Option<FrontUnread> {
    why.strip_prefix("uia: ")
        .is_some_and(|w| w.starts_with(NOT_RESPONDING))
        .then_some(FrontUnread::NotResponding)
}

/// The taskbars: the primary display's and each other display's.
pub const TASKBAR_CLASSES: [&str; 2] = ["Shell_TrayWnd", "Shell_SecondaryTrayWnd"];
/// Owners followed up from the window in front (a dialog of a dialog).
const OWNER_DEPTH: usize = 8;

/// An app instance (its pid) and its windows to read, bottom first, as
/// (window, UI Automation root).
pub type FrontWindows = (u32, Vec<(isize, isize)>);

#[derive(Debug, Clone, PartialEq)]
pub struct DesktopPlan {
    /// The app instance in front and the windows to read. Err: why nothing
    /// of the window in front is read.
    pub front: Result<FrontWindows, &'static str>,
    /// The taskbars on the frame, as (pid, window).
    pub taskbars: Vec<(u32, isize)>,
    /// Excluded apps' windows in screen pixels, as full-screen frames
    /// black them out (`mask::excluded_rects`).
    pub hidden: Vec<[f64; 4]>,
}

fn overlaps(a: [f64; 4], b: [f64; 4]) -> bool {
    a[0] < b[0] + b[2] && b[0] < a[0] + a[2] && a[1] < b[1] + b[3] && b[1] < a[1] + a[3]
}

/// What to read for a frame that shows `region` (screen pixels). `raws`:
/// every top-level window, topmost first; `front`: the foreground window
/// (0: none); `image`: a process's image path; `owner_of`: a window's owner
/// window (GW_OWNER, 0: none); `ui_pid`: this app's process (0: none).
pub fn plan(
    raws: &[RawWindow],
    front: isize,
    region: [f64; 4],
    image: &dyn Fn(u32) -> Option<String>,
    excluded: &[String],
    ui_pid: u32,
    owner_of: &dyn Fn(isize) -> isize,
) -> DesktopPlan {
    let on_frame = |w: &RawWindow| w.on_screen() && overlaps(w.rect(), region);
    let own = |w: &RawWindow| ui_pid != 0 && (w.pid == ui_pid || winlist::owner(w).0 == ui_pid);
    let taskbars = raws
        .iter()
        .filter(|w| TASKBAR_CLASSES.contains(&w.class.as_str()) && on_frame(w) && !own(w))
        .map(|w| (w.pid, w.hwnd))
        .collect();
    DesktopPlan {
        front: front_windows(raws, front, image, excluded, &on_frame, &own, owner_of),
        taskbars,
        hidden: mask::excluded_rects(raws, image, excluded),
    }
}

fn front_windows(
    raws: &[RawWindow],
    front: isize,
    image: &dyn Fn(u32) -> Option<String>,
    excluded: &[String],
    on_frame: &dyn Fn(&RawWindow) -> bool,
    own: &dyn Fn(&RawWindow) -> bool,
    owner_of: &dyn Fn(isize) -> isize,
) -> Result<FrontWindows, &'static str> {
    if front == 0 {
        return Err(NO_WINDOW);
    }
    let at = raws.iter().position(|w| w.hwnd == front).ok_or(NO_WINDOW)?;
    let w = &raws[at];
    if TASKBAR_CLASSES.contains(&w.class.as_str()) {
        return Err(TASKBAR);
    }
    if own(w) {
        return Err(OWN_WINDOW);
    }
    let (pid, _) = winlist::owner(w);
    // As full-screen frames mask them: a program that cannot be read could
    // be one of them.
    if !excluded.is_empty() && image(pid).is_none_or(|path| mask::is_excluded(&path, excluded)) {
        return Err(EXCLUDED);
    }
    if !on_frame(w) {
        return Err(OFF_FRAME);
    }
    let same = |o: &RawWindow| winlist::owner(o).0 == pid && on_frame(o) && !winlist::is_shell_window(&o.class);
    // The windows it belongs to, nearest first.
    let mut owners = Vec::new();
    let mut h = owner_of(front);
    while h != 0 && owners.len() < OWNER_DEPTH {
        match raws.iter().find(|o| o.hwnd == h) {
            Some(o) if same(o) && !owners.contains(&o) => owners.push(o),
            _ => break,
        }
        h = owner_of(h);
    }
    let mut windows: Vec<&RawWindow> = owners.into_iter().rev().collect();
    windows.push(w);
    // Its own windows above it, bottom first: open menus and popups.
    windows.extend(raws[..at].iter().rev().filter(|o| same(o)));
    let mut out: Vec<(isize, isize)> = Vec::new();
    for o in windows {
        let entry = (o.hwnd, winlist::owner(o).1);
        if !out.contains(&entry) {
            out.push(entry);
        }
    }
    Ok((pid, out))
}

/// `client.state` `frontmost_bundle` on the whole desktop: the program of
/// the window in front as the brain knows Windows apps, its image name in
/// lowercase without folder or `.exe` ("notepad", "startmenuexperiencehost",
/// "searchhost", "explorer" for the taskbar and the desktop). `window_pid`
/// is the foreground window's own process, `pid` the app it belongs to (a
/// Store app's through its CoreWindow), `class` its window class. None for
/// this app's own window, an excluded app's, or a program that cannot be
/// read. The taskbar and the desktop count as explorer's even when File
/// Explorer is excluded: full-screen frames do not black them out either.
pub fn front_app(
    window_pid: u32,
    pid: u32,
    class: &str,
    image: Option<&str>,
    excluded: &[String],
    ui_pid: u32,
) -> Option<String> {
    if pid == 0 || (ui_pid != 0 && (window_pid == ui_pid || pid == ui_pid)) {
        return None;
    }
    let image = image?;
    if !winlist::is_shell_window(class) && mask::is_excluded(image, excluded) {
        return None;
    }
    let name = winlist::app_name(image).to_ascii_lowercase();
    (!name.is_empty()).then_some(name)
}

/// `text` names an excluded program (`KeePass - 1 running window` names
/// KeePass): its name as a whole word, any case.
pub fn names_excluded(text: &str, excluded: &[String]) -> bool {
    let text = text.to_lowercase();
    excluded.iter().any(|name| {
        let want = winlist::app_name(name).to_lowercase();
        !want.is_empty()
            && text.match_indices(&want).any(|(i, m)| {
                let before = text[..i].chars().next_back();
                let after = text[i + m.len()..].chars().next();
                !before.is_some_and(char::is_alphanumeric) && !after.is_some_and(char::is_alphanumeric)
            })
    })
}

/// Take out every taskbar node (and what is under it) whose text names an
/// excluded program.
pub fn drop_excluded_names(nodes: &mut Vec<AxNode>, excluded: &[String]) {
    if excluded.is_empty() {
        return;
    }
    nodes.retain(|n| {
        ![&n.title, &n.label, &n.id, &n.value]
            .into_iter()
            .flatten()
            .any(|t| names_excluded(t, excluded))
    });
    for n in nodes.iter_mut() {
        drop_excluded_names(&mut n.children, excluded);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const REGION: [f64; 4] = [0.0, 0.0, 1920.0, 1080.0];

    fn win(hwnd: isize, pid: u32, class: &str, bounds: [i32; 4]) -> RawWindow {
        RawWindow {
            hwnd,
            pid,
            visible: true,
            bounds,
            class: class.into(),
            ..Default::default()
        }
    }

    fn image(pid: u32) -> Option<String> {
        match pid {
            10 => Some(r"C:\Windows\notepad.exe".into()),
            20 => Some(r"C:\Program Files\KeePass\KeePass.exe".into()),
            30 => Some(r"C:\Windows\explorer.exe".into()),
            40 => Some(r"C:\Program Files\Jump Master\JumpMaster.exe".into()),
            50 => Some(r"C:\Windows\ApplicationFrameHost.exe".into()),
            60 => Some(r"C:\Program Files\WindowsApps\Calculator.exe".into()),
            _ => None,
        }
    }

    fn no_owner(_: isize) -> isize {
        0
    }

    fn desk() -> Vec<RawWindow> {
        vec![
            win(1, 30, "Shell_TrayWnd", [0, 1032, 1920, 1080]),
            win(2, 10, "#32768", [300, 120, 500, 400]), // Notepad's open menu
            win(3, 40, "JumpMaster", [1500, 20, 1900, 200]),
            win(4, 10, "Notepad", [100, 100, 1100, 800]), // in front
            win(5, 20, "KeePass", [1200, 300, 1800, 900]),
            win(6, 10, "Notepad", [200, 200, 1200, 900]), // a second Notepad window, behind
            win(7, 30, "Shell_SecondaryTrayWnd", [1920, 1032, 3840, 1080]),
            win(8, 30, "Progman", [0, 0, 1920, 1080]),
        ]
    }

    #[test]
    fn the_window_in_front_its_menus_and_the_taskbar_are_read() {
        let plan = plan(&desk(), 4, REGION, &image, &[], 40, &no_owner);
        // Bottom first: the window, then its menu above it. Not its other
        // window behind (covered by it), nor another display's taskbar.
        assert_eq!(plan.front, Ok((10, vec![(4, 4), (2, 2)])));
        assert_eq!(plan.taskbars, vec![(30, 1)]);
        assert!(plan.hidden.is_empty(), "no exclusion list, nothing hidden");
    }

    #[test]
    fn a_dialog_in_front_brings_the_window_it_belongs_to() {
        let mut raws = desk();
        raws.insert(1, win(9, 10, "#32770", [400, 300, 800, 500]));
        let owner = |h: isize| match h {
            9 => 4,
            4 => 99, // not a top-level window in the list: the walk ends
            _ => 0,
        };
        // The window first, the dialog over it; the menu behind the dialog
        // is not read.
        let plan = plan(&raws, 9, REGION, &image, &[], 0, &owner);
        assert_eq!(plan.front, Ok((10, vec![(4, 4), (9, 9)])));
    }

    #[test]
    fn excluded_own_and_off_frame_windows_give_nothing() {
        let list = ["keepass".to_string()];
        let raws = desk();
        let p = plan(&raws, 5, REGION, &image, &list, 40, &no_owner);
        assert_eq!(p.front, Err(EXCLUDED));
        assert_eq!(
            p.hidden,
            vec![[1200.0, 300.0, 600.0, 600.0]],
            "what the frame blacks out"
        );
        assert_eq!(p.taskbars, vec![(30, 1)], "the taskbar is still read");
        assert_eq!(
            plan(&raws, 3, REGION, &image, &[], 40, &no_owner).front,
            Err(OWN_WINDOW)
        );
        // A program that cannot be read while the list has names: excluded.
        let mut unknown = desk();
        unknown[3].pid = 77;
        assert_eq!(
            plan(&unknown, 4, REGION, &image, &list, 40, &no_owner).front,
            Err(EXCLUDED)
        );
        assert!(plan(&unknown, 4, REGION, &image, &[], 40, &no_owner).front.is_ok());
        // The frame shows the second display: Notepad is not on it.
        let second = [1920.0, 0.0, 1920.0, 1080.0];
        let p = plan(&raws, 4, second, &image, &[], 40, &no_owner);
        assert_eq!(p.front, Err(OFF_FRAME));
        assert_eq!(p.taskbars, vec![(30, 7)], "that display's own taskbar");
        assert_eq!(plan(&raws, 0, REGION, &image, &[], 40, &no_owner).front, Err(NO_WINDOW));
        assert_eq!(
            plan(&raws, 1234, REGION, &image, &[], 40, &no_owner).front,
            Err(NO_WINDOW)
        );
        assert_eq!(plan(&raws, 1, REGION, &image, &[], 40, &no_owner).front, Err(TASKBAR));
        // A minimized or cloaked window in front is not on the frame.
        let mut hidden = desk();
        hidden[3].iconic = true;
        assert_eq!(
            plan(&hidden, 4, REGION, &image, &[], 40, &no_owner).front,
            Err(OFF_FRAME)
        );
    }

    #[test]
    fn a_store_app_is_read_from_its_core_window_and_the_desktop_can_be_in_front() {
        let mut frame = win(11, 50, winlist::FRAME_HOST_CLASS, [300, 300, 700, 800]);
        frame.frame_host = true;
        frame.hosted = vec![(winlist::CORE_WINDOW_CLASS.into(), 60, 12)];
        let mut raws = desk();
        raws.insert(0, frame);
        let p = plan(&raws, 11, REGION, &image, &["notepad".into()], 0, &no_owner);
        assert_eq!(p.front, Ok((60, vec![(11, 12)])));
        // Excluding the app hides it by its own program, not the frame host's.
        let p = plan(&raws, 11, REGION, &image, &["calculator".into()], 0, &no_owner);
        assert_eq!(p.front, Err(EXCLUDED));
        // The desktop (its icons) in front.
        assert_eq!(
            plan(&desk(), 8, REGION, &image, &[], 0, &no_owner).front,
            Ok((30, vec![(8, 8)]))
        );
    }

    #[test]
    fn taskbar_buttons_that_name_an_excluded_app_are_not_listed() {
        let list = vec!["KeePass.exe".to_string(), "1Password".into()];
        assert!(names_excluded("KeePass - 1 running window", &list));
        assert!(names_excluded("keepass", &list));
        assert!(names_excluded("1Password - 2 running windows", &list));
        assert!(!names_excluded("KeePassXC - 1 running window", &list));
        assert!(!names_excluded("Notepad", &list));
        assert!(!names_excluded("KeePass", &[]));
        let button = |t: &str| AxNode {
            role: "button".into(),
            title: Some(t.into()),
            ..Default::default()
        };
        let mut nodes = vec![AxNode {
            role: "group".into(),
            children: vec![
                button("Start"),
                AxNode {
                    children: vec![button("inner")],
                    ..button("KeePass - 1 running window")
                },
                button("Notepad - 1 running window"),
            ],
            ..Default::default()
        }];
        drop_excluded_names(&mut nodes, &list);
        let left: Vec<_> = nodes[0].children.iter().map(|n| n.title.clone().unwrap()).collect();
        assert_eq!(left, ["Start", "Notepad - 1 running window"]);
    }

    #[test]
    fn the_app_in_front_is_named_as_the_brain_knows_it_and_never_an_excluded_one() {
        let list = vec!["KeePass".to_string(), "explorer".into()];
        let name =
            |window_pid, pid, class, ui_pid| front_app(window_pid, pid, class, image(pid).as_deref(), &list, ui_pid);
        assert_eq!(name(10, 10, "Notepad", 40), Some("notepad".into()));
        // A Store app: its own program, not the frame host's.
        assert_eq!(name(50, 60, "ApplicationFrameWindow", 40), Some("calculator".into()));
        assert_eq!(name(20, 20, "KeePass", 40), None, "excluded");
        assert_eq!(name(30, 30, "CabinetWClass", 40), None, "File Explorer, excluded");
        assert_eq!(
            name(30, 30, "Shell_TrayWnd", 40),
            Some("explorer".into()),
            "the taskbar is not"
        );
        assert_eq!(name(40, 40, "JumpMaster", 40), None, "this app's own window");
        assert_eq!(name(99, 99, "Unknown", 40), None, "a program that cannot be read");
        assert_eq!(name(0, 0, "", 40), None);
        let any = |path: &str| front_app(7, 7, "Windows.UI.Core.CoreWindow", Some(path), &[], 0);
        assert_eq!(
            any(r"C:\Windows\SystemApps\StartMenuExperienceHost.exe"),
            Some("startmenuexperiencehost".into())
        );
    }

    #[test]
    fn only_an_app_that_does_not_answer_is_told_to_the_brain() {
        // As win::ax gives them: hung, and out of time.
        for why in [
            "uia: not responding",
            "uia: not responding: no answer from a window after 2010 ms: x",
        ] {
            assert_eq!(front_unread(why), Some(FrontUnread::NotResponding), "{why}");
        }
        // Another failed read, and every reason the plan refuses one.
        for why in [
            "uia: no answer from a window after 12 ms: access denied",
            "the app exited",
            NO_WINDOW,
            OWN_WINDOW,
            EXCLUDED,
            OFF_FRAME,
            TASKBAR,
        ] {
            assert_eq!(front_unread(why), None, "{why}");
        }
    }
}
