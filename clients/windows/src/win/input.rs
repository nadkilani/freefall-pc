//! Input. Background mode: window messages posted to the bound target only
//! (the target's own window/control at the point, even when another app covers
//! it, or the target's focused window), checked against the target's pid and
//! start time; the pointer never moves.
//! Drive mode: SendInput records tagged with EVENT_TAG in dwExtraInfo,
//! refused while the user holds a modifier (keys the agent holds aside), kept
//! on the target's window in Private mode; what the agent holds is tracked
//! and released (`keys::drive`, `Input::release_all`).

use std::time::Duration;

use freefall_client_core::backend::Input;
use freefall_client_core::plan::{Held, PlannedEvent};
use freefall_client_core::privacy::TargetBinding;
use freefall_client_core::protocol::{Mode, Point};
use windows::Win32::Foundation::{HWND, LPARAM, POINT, RECT, WPARAM};
use windows::Win32::Graphics::Gdi::ScreenToClient;
use windows::Win32::UI::Input::KeyboardAndMouse::{
    GetAsyncKeyState, GetKeyboardLayout, HKL, INPUT, INPUT_0, INPUT_KEYBOARD, INPUT_MOUSE, IsWindowEnabled,
    KEYBD_EVENT_FLAGS, KEYBDINPUT, MAPVK_VK_TO_VSC, MOUSE_EVENT_FLAGS, MOUSEINPUT, MapVirtualKeyW, SendInput,
    VIRTUAL_KEY, VkKeyScanExW,
};
use windows::Win32::UI::WindowsAndMessaging::{
    CS_DBLCLKS, CWP_SKIPDISABLED, CWP_SKIPINVISIBLE, CWP_SKIPTRANSPARENT, ChildWindowFromPointEx, EnumChildWindows,
    GCL_STYLE, GUITHREADINFO, GWL_STYLE, GetClassLongW, GetCursorPos, GetForegroundWindow, GetGUIThreadInfo,
    GetSystemMetrics, GetWindowLongPtrW, GetWindowRect, GetWindowThreadProcessId, IsChild, IsWindow, IsWindowVisible,
    PostMessageW, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN, SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, WindowFromPoint,
};

use windows::core::BOOL;

use super::{monitor, probe};
use crate::background::{self, Msg};
use crate::keys::{self, EXTRA_INFO, Record};
use crate::winlist;

/// Holds what the agent holds down in drive mode, so the modifier guard
/// skips it and `release_all` lets go of it.
#[derive(Default)]
pub struct WinInput {
    /// Drive mode: keys the agent holds, released with SendInput.
    held: Held,
    /// The layout the keys in `held` went down with (public #1561).
    held_layout: keys::HeldLayout<HKL>,
    /// Background mode: keys and buttons posted to a window. SendInput
    /// cannot undo those, so release posts the matching ups.
    posted: background::Posted,
    /// The instance the posted downs went to: an up goes out only to a
    /// window that still belongs to it (a closed window's handle can be
    /// reused by another app).
    posted_to: Option<TargetBinding>,
    /// The window the last Background click went to: typing goes to it when
    /// the app reports no focus.
    last_clicked: Option<(TargetBinding, isize)>,
}

fn err(what: &'static str) -> impl Fn(windows::core::Error) -> String {
    move |e| format!("input: {what}: {e}")
}

/// The window is the bound instance's (same pid, same start time).
/// Resolves Store app frames (`ApplicationFrameWindow` and their frame-host
/// children) through `probe::window_owner_pid` so Private mode recognizes a
/// foreground or clicked Store app without matching other Store apps.
fn owned_by(h: HWND, target: TargetBinding) -> bool {
    !h.0.is_null()
        && probe::window_owner_pid(h) == target.pid
        && probe::start_time(target.pid) == Some(target.start_time)
}

unsafe extern "system" fn collect_child(h: HWND, lparam: LPARAM) -> BOOL {
    // SAFETY: lparam is the &mut Vec<HWND> passed by child_windows below.
    let out = unsafe { &mut *(lparam.0 as *mut Vec<HWND>) };
    out.push(h);
    BOOL(1)
}

/// The target's child windows under `top`, with what background typing
/// needs to pick one (`winlist::background_key_target`).
fn child_windows(top: HWND, target: TargetBinding, clicked: Option<isize>) -> Vec<winlist::ChildWindow> {
    let mut hwnds: Vec<HWND> = Vec::new();
    // SAFETY: the callback pushes into hwnds, which outlives the call.
    let _ = unsafe {
        EnumChildWindows(
            Some(top),
            Some(collect_child),
            LPARAM(&mut hwnds as *mut Vec<HWND> as isize),
        )
    };
    let clicked = clicked.map(probe::hwnd);
    hwnds
        .into_iter()
        .filter(|&c| owned_by(c, target))
        .map(|c| {
            let class = probe::class_name(c);
            let text_class = winlist::is_text_control_class(&class);
            // SAFETY: plain read-only queries on a child window of the target.
            let (visible, enabled, style, rect, under_clicked) = unsafe {
                let mut r = RECT::default();
                let has_rect = GetWindowRect(c, &mut r).is_ok();
                let under = clicked.is_some_and(|ch| ch == c || IsChild(ch, c).as_bool());
                (
                    IsWindowVisible(c).as_bool(),
                    IsWindowEnabled(c).as_bool(),
                    GetWindowLongPtrW(c, GWL_STYLE) as u32,
                    if has_rect { r } else { RECT::default() },
                    under,
                )
            };
            winlist::ChildWindow {
                hwnd: c.0 as isize,
                class,
                visible,
                enabled,
                has_area: rect.right > rect.left && rect.bottom > rect.top,
                password: text_class && (style & winlist::ES_PASSWORD) != 0,
                read_only: text_class && (style & winlist::ES_READONLY) != 0,
                under_clicked,
            }
        })
        .collect()
}

/// The target's control that takes keys: the thread's focus or caret
/// window; when both are null (the app is in the background, so Windows
/// reports no focus), the writable text control the last Background click
/// went to, then the only visible writable text control (Notepad's), then
/// the active or topmost window. Never a password or read-only field. Each
/// candidate must belong to the target.
fn focus_window(
    target: TargetBinding,
    last_clicked: Option<(TargetBinding, isize)>,
) -> Result<winlist::KeyTarget, String> {
    let windows = probe::windows();
    let top = winlist::paint_order(&windows, target)
        .last()
        .map(|(h, _)| probe::hwnd(*h))
        .ok_or("off_target_window")?;
    // A Store app's input thread is its CoreWindow's, not the frame host's.
    let top = probe::hwnd(probe::owner_of(top).1);
    // SAFETY: plain queries on a window of the target.
    unsafe {
        let thread = GetWindowThreadProcessId(top, None);
        let mut gui = GUITHREADINFO {
            cbSize: size_of::<GUITHREADINFO>() as u32,
            ..Default::default()
        };
        let (focus, active) = if GetGUIThreadInfo(thread, &mut gui).is_ok() {
            let own = |h: HWND| if owned_by(h, target) { h.0 as isize } else { 0 };
            ([own(gui.hwndFocus), own(gui.hwndCaret)], own(gui.hwndActive))
        } else {
            ([0; 2], 0)
        };
        let clicked = last_clicked
            .filter(|(b, _)| *b == target)
            .map(|(_, raw)| probe::hwnd(raw))
            .filter(|&h| IsWindow(Some(h)).as_bool() && owned_by(h, target) && (h == top || IsChild(top, h).as_bool()))
            .map(|h| h.0 as isize);
        // The children matter when no control has focus: nothing has it, or
        // only the frame does.
        let frame = |h: isize| h == top.0 as isize || h == active;
        let children = if focus.iter().all(|&h| h == 0 || frame(h)) {
            child_windows(top, target, clicked)
        } else {
            Vec::new()
        };
        let chosen = winlist::background_key_target(&focus, clicked, &children, active, top.0 as isize);
        if !owned_by(probe::hwnd(chosen.hwnd()), target) {
            return Err("off_target_window".into());
        }
        Ok(chosen)
    }
}

/// The window for a plan's key and character messages, chosen once per plan.
/// Text is refused when the app has several writable fields and none has
/// focus or was clicked: the agent must click one first.
fn key_window(
    focus: &mut Option<HWND>,
    target: TargetBinding,
    last_clicked: Option<(TargetBinding, isize)>,
    typing: bool,
) -> Result<HWND, String> {
    if let Some(h) = *focus {
        return Ok(h);
    }
    let chosen = focus_window(target, last_clicked)?;
    if typing && matches!(chosen, winlist::KeyTarget::AmbiguousText(_)) {
        return Err("type_not_delivered: the app has several text fields and none has focus; click one first".into());
    }
    Ok(*focus.insert(probe::hwnd(chosen.hwnd())))
}

/// The target's deepest visible, enabled control at global point `(x, y)`,
/// ignoring any other app's window covering it.
fn target_window_at(target: TargetBinding, x: f64, y: f64) -> Result<(HWND, POINT), String> {
    let windows = probe::windows();
    let top = winlist::window_at(&windows, target, x, y).ok_or("off_target_window")?;
    // A Store app's controls live under its CoreWindow, not the frame host.
    let (pid, root) = probe::owner_of(probe::hwnd(top));
    if pid != target.pid {
        return Err("off_target_window".into());
    }
    let mut h = probe::hwnd(root);
    if !owned_by(h, target) {
        return Err("off_target_window".into());
    }
    let screen = POINT {
        x: x.floor() as i32,
        y: y.floor() as i32,
    };
    let flags = CWP_SKIPINVISIBLE | CWP_SKIPDISABLED | CWP_SKIPTRANSPARENT;
    for _ in 0..32 {
        let mut client = screen;
        // SAFETY: plain coordinate transform and child hit-test on a window owned by target.
        let child = unsafe {
            if !ScreenToClient(h, &mut client).as_bool() {
                break;
            }
            ChildWindowFromPointEx(h, client, flags)
        };
        if child.0.is_null() || child == h {
            break;
        }
        if !owned_by(child, target) {
            return Err("off_target_window".into());
        }
        h = child;
    }
    Ok((h, screen))
}

fn post(h: HWND, msg: u32, wparam: usize, lparam: isize) -> Result<(), String> {
    // SAFETY: PostMessageW copies the values; the window was checked to be the target's.
    unsafe { PostMessageW(Some(h), msg, WPARAM(wparam), LPARAM(lparam)) }.map_err(err("post"))
}

/// Post one remembered Background up back to the window that received the
/// down, if that window is still the target's (a closed window took its
/// down with it).
fn deliver(hwnd: isize, msg: Msg, target: Option<TargetBinding>) -> Result<(), String> {
    let h = HWND(hwnd as *mut _);
    if !target.is_some_and(|t| owned_by(h, t)) {
        return Ok(());
    }
    match msg {
        Msg::Mouse { msg, x, y, wparam } => {
            let mut client = POINT {
                x: x.floor() as i32,
                y: y.floor() as i32,
            };
            // SAFETY: the window was the target's when the button went down.
            unsafe {
                let _ = ScreenToClient(h, &mut client);
            }
            post(h, msg, wparam, background::point_lparam(client.x, client.y))
        }
        Msg::Key { msg, vk } => {
            // SAFETY: a pure mapping call.
            let scan = unsafe { MapVirtualKeyW(vk as u32, MAPVK_VK_TO_VSC) };
            let extended = keys::EXTENDED_VKS.contains(&vk);
            post(h, msg, vk as usize, background::key_lparam(msg, scan, extended))
        }
        Msg::Wheel { .. } | Msg::Char { .. } | Msg::Sleep { .. } => Ok(()),
    }
}

fn background(
    events: &[PlannedEvent],
    target: TargetBinding,
    posted: &mut background::Posted,
    last_clicked: &mut Option<(TargetBinding, isize)>,
) -> Result<&'static str, String> {
    let msgs = background::messages(events)?;
    // Text in this plan: keys go nowhere ambiguous.
    let typing = msgs.iter().any(|m| matches!(m, Msg::Char { .. }));
    let mut focus: Option<HWND> = None;
    let mut first_down = None;
    for m in msgs {
        match m {
            Msg::Mouse { msg, x, y, wparam } => {
                let (h, screen) = target_window_at(target, x, y)?;
                let msg = background::mouse_message(msg, h, &mut first_down, |h| {
                    // SAFETY: read the receiving control's class style. A failed query returns zero.
                    unsafe { GetClassLongW(h, GCL_STYLE) & CS_DBLCLKS.0 != 0 }
                });
                let mut client = screen;
                // SAFETY: valid window and out pointer.
                unsafe {
                    let _ = ScreenToClient(h, &mut client);
                }
                post(h, msg, wparam, background::point_lparam(client.x, client.y))?;
                posted.note_mouse(msg, x, y, h.0 as isize);
                if msg != background::WM_LBUTTONUP && msg != background::WM_RBUTTONUP && msg != background::WM_MBUTTONUP
                {
                    // A click picks the control later typing goes to.
                    *last_clicked = Some((target, h.0 as isize));
                    focus = None;
                }
            }
            Msg::Wheel { msg, x, y, delta } => {
                let (h, screen) = target_window_at(target, x, y)?;
                post(
                    h,
                    msg,
                    ((delta as u16) as usize) << 16,
                    background::point_lparam(screen.x, screen.y),
                )?;
            }
            Msg::Key { msg, vk } => {
                let h = key_window(&mut focus, target, *last_clicked, typing)?;
                // SAFETY: a pure mapping call.
                let scan = unsafe { MapVirtualKeyW(vk as u32, MAPVK_VK_TO_VSC) };
                let extended = keys::EXTENDED_VKS.contains(&vk);
                post(h, msg, vk as usize, background::key_lparam(msg, scan, extended))?;
                posted.note_key(msg, vk, h.0 as isize);
            }
            Msg::Char { unit } => {
                let h = key_window(&mut focus, target, *last_clicked, true)?;
                post(h, background::WM_CHAR, unit as usize, 1)?;
            }
            Msg::Sleep { ms } => std::thread::sleep(Duration::from_millis(ms)),
        }
    }
    Ok("pid-events")
}

fn input(r: &Record) -> Option<INPUT> {
    Some(match *r {
        Record::Mouse { dx, dy, data, flags } => INPUT {
            r#type: INPUT_MOUSE,
            Anonymous: INPUT_0 {
                mi: MOUSEINPUT {
                    dx,
                    dy,
                    mouseData: data as u32,
                    dwFlags: MOUSE_EVENT_FLAGS(flags),
                    time: 0,
                    dwExtraInfo: EXTRA_INFO,
                },
            },
        },
        Record::Key { vk, scan, flags } => INPUT {
            r#type: INPUT_KEYBOARD,
            Anonymous: INPUT_0 {
                ki: KEYBDINPUT {
                    wVk: VIRTUAL_KEY(vk),
                    wScan: scan,
                    dwFlags: KEYBD_EVENT_FLAGS(flags),
                    time: 0,
                    dwExtraInfo: EXTRA_INFO,
                },
            },
        },
        Record::Sleep { .. } => return None,
    })
}

/// One SendInput call; returns how many records Windows accepted.
fn send(records: &[Record]) -> usize {
    let inputs: Vec<INPUT> = records.iter().filter_map(input).collect();
    if inputs.is_empty() {
        return records.len();
    }
    // SAFETY: a slice of fully initialized INPUT records.
    unsafe { SendInput(&inputs, size_of::<INPUT>() as i32) as usize }
}

/// The virtual screen and the foreground thread's keyboard layout.
fn screen_and_layout() -> (keys::VirtualScreen, HKL) {
    // SAFETY: system metrics and the foreground thread's layout are plain reads.
    unsafe {
        let screen = [
            GetSystemMetrics(SM_XVIRTUALSCREEN),
            GetSystemMetrics(SM_YVIRTUALSCREEN),
            GetSystemMetrics(SM_CXVIRTUALSCREEN),
            GetSystemMetrics(SM_CYVIRTUALSCREEN),
        ];
        let thread = GetWindowThreadProcessId(GetForegroundWindow(), None);
        (screen, GetKeyboardLayout(thread))
    }
}

fn layout_fn(layout: HKL) -> impl Fn(char) -> Option<i16> {
    move |c| {
        let mut units = [0u16; 2];
        // SAFETY: VkKeyScanExW is a pure lookup in the layout.
        (c.encode_utf16(&mut units).len() == 1).then(|| unsafe { VkKeyScanExW(units[0], layout) })
    }
}

impl WinInput {
    fn drive(&mut self, events: &[PlannedEvent], target: Option<TargetBinding>) -> Result<&'static str, String> {
        let bound = std::env::var("FREEFALL_PC_GESTURE_HWND").ok()
            .and_then(|v| v.parse::<isize>().ok()).filter(|v| *v != 0).ok_or("missing window consent")?;
        let window = probe::hwnd(bound);
        let target = target.ok_or("no_target_app")?;
        if unsafe { GetForegroundWindow() } != window || !owned_by(window, target)
            || [1, 2, 4].iter().any(|vk| unsafe { GetAsyncKeyState(*vk) } < 0) {
            return Err("foreground window changed or mouse already held".into());
        }
        let target = Some(target);
        // SAFETY: GetAsyncKeyState only reads key state.
        keys::modifier_guard(
            &|vk| unsafe { GetAsyncKeyState(vk as i32) } < 0,
            &keys::held_vks(&self.held),
        )?;
        if let Some(target) = target {
            // Private mode: the pointer and the keys stay on the bound app,
            // as in background mode. Checked before anything is sent.
            let mut cursor = POINT::default();
            // SAFETY: plain reads; results are checked before use.
            let (cursor, front) = unsafe {
                let _ = GetCursorPos(&mut cursor);
                (cursor, GetForegroundWindow())
            };
            let on_target = |x: f64, y: f64| {
                // SAFETY: a plain query; the window is checked against the target.
                use windows::Win32::UI::WindowsAndMessaging::{GetAncestor, GA_ROOT};
                let hit = unsafe { WindowFromPoint(POINT { x: x.floor() as i32, y: y.floor() as i32 }) };
                owned_by(hit, target) && unsafe { GetAncestor(hit, GA_ROOT) } == window
            };
            keys::require_on_target(
                events,
                (cursor.x as f64, cursor.y as f64),
                &on_target,
                owned_by(front, target),
            )?;
        }
        let (screen, front_layout) = screen_and_layout();
        let layout = self.held_layout.for_batch(front_layout);
        // Checked again before each typed character after the first (#939
        // review): Esc, a takeover, a held modifier or another window in
        // front stops the line within one pause.
        let user_input = monitor::user_input_count;
        // SAFETY: GetAsyncKeyState only reads key state.
        let modifiers =
            |held: &Held| keys::modifier_guard(&|vk| unsafe { GetAsyncKeyState(vk as i32) } < 0, &keys::held_vks(held));
        // SAFETY: a plain read.
        let front = || unsafe { GetForegroundWindow() }.0 as isize;
        let on_target = |w: isize| target.is_none_or(|t| owned_by(HWND(w as *mut _), t));
        if unsafe { GetForegroundWindow() } != window || !self.held.is_empty()
            || events.iter().any(|e| matches!(e, PlannedEvent::Sleep {..})) {
            return Err("refusing non-atomic gesture or lost focus".into());
        }
        let mut watch = keys::TypingWatch::new(&user_input, &modifiers, &front, &on_target);
        let driven = keys::drive(
            events,
            screen,
            &layout_fn(layout),
            &mut self.held,
            &mut send,
            &mut |ms| std::thread::sleep(Duration::from_millis(ms)),
            &mut |ms, held| {
                std::thread::sleep(Duration::from_millis(ms));
                watch.check(held)
            },
        );
        self.held_layout.after_batch(&self.held, layout);
        driven?;
        Ok("hid-events")
    }
}

impl Input for WinInput {
    fn name(&self) -> &'static str {
        "win32"
    }

    fn pointer(&self) -> Option<Point> {
        let mut p = POINT::default();
        // SAFETY: a valid out pointer. Per-monitor DPI aware: physical pixels.
        unsafe { GetCursorPos(&mut p) }.ok()?;
        Some(Point {
            x: p.x as f64,
            y: p.y as f64,
        })
    }

    fn post(
        &mut self,
        events: &[PlannedEvent],
        mode: Mode,
        target: Option<TargetBinding>,
    ) -> Result<&'static str, String> {
        match mode {
            Mode::Background => {
                let target = target.ok_or("no_target_app")?;
                if self.posted_to != Some(target) {
                    // Downs posted to another instance cannot be let go of by
                    // this one; they were its own (see release_posted).
                    self.posted = background::Posted::default();
                    self.posted_to = Some(target);
                }
                background(events, target, &mut self.posted, &mut self.last_clicked)
            }
            Mode::Drive => self.drive(events, target),
            Mode::DryRun | Mode::Guide => Err("bad_command: nothing is posted in this mode".into()),
        }
    }

    fn held(&self) -> Vec<String> {
        let mut names = self.held.names();
        names.extend(self.posted.names());
        names
    }

    fn release_all(&mut self) -> Result<Vec<String>, String> {
        self.release_both(keys::release_records)
    }

    fn let_go(&mut self) -> Result<Vec<String>, String> {
        self.release_both(keys::let_go_records)
    }
    fn open(&mut self, target: &freefall_client_core::open::OpenTarget) -> Result<&'static str, String> {
        super::open::open(target)
    }
}

type Records = fn(&Held, keys::VirtualScreen, &dyn Fn(char) -> Option<i16>) -> Vec<keys::Record>;

impl WinInput {
    /// Background's posted downs, then drive mode's held keys: both are tried
    /// even when the first fails.
    fn release_both(&mut self, records_for: Records) -> Result<Vec<String>, String> {
        let posted = self.release_posted();
        let driven = self.release_with(records_for);
        let mut names = posted?;
        names.extend(driven?);
        Ok(names)
    }

    /// Post the ups for Background holds. The record is cleared either way,
    /// matching drive mode: a blocked release must not be posted again.
    fn release_posted(&mut self) -> Result<Vec<String>, String> {
        if self.posted.is_empty() {
            return Ok(Vec::new());
        }
        let ups = self.posted.release();
        let mut names = Vec::new();
        let mut failed = None;
        for (msg, hwnd) in ups {
            names.push(match &msg {
                Msg::Key { vk, .. } => format!("vk {vk:#x}"),
                Msg::Mouse { .. } => "mouse".to_string(),
                _ => "input".to_string(),
            });
            if let Err(err) = deliver(hwnd, msg, self.posted_to) {
                failed = Some(err);
            }
        }
        match failed {
            Some(err) => Err(err),
            None => Ok(names),
        }
    }

    fn release_with(&mut self, records_for: Records) -> Result<Vec<String>, String> {
        if self.held.is_empty() {
            return Ok(Vec::new());
        }
        let names = self.held.names();
        let (screen, front_layout) = screen_and_layout();
        let layout = self.held_layout.for_release(front_layout);
        let records = records_for(&self.held, screen, &layout_fn(layout));
        // Forget them either way: retrying a blocked release would only repeat.
        self.held.clear();
        if send(&records) < records.len() {
            return Err(format!("input: Windows blocked releasing {}", names.join(", ")));
        }
        Ok(names)
    }
}
