//! What a client may capture and read.
//!
//! Two capture scopes. Full screen is the default: the display the user picked.
//! Private mode binds the session to one app instance (pid plus process start
//! time) and fails closed: frames hold only that process's windows, a frame
//! from anything else or after the process is gone stops capture for good, and
//! no window means no frame (never a fallback to the full display).
//!
//! Accessibility reads are always limited to the bound target: element tables
//! never hold another process's elements, and secure (password) fields and
//! everything under them are never listed. The OS crates normalize roles
//! (UI Automation control types, AT-SPI roles) before calling in here.

use std::rc::Rc;

use crate::protocol::{AxElement, DisplayInfo};

/// One app instance. A pid alone can be reused; the start time pins it.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub struct TargetBinding {
    pub pid: u32,
    /// OS process start time (Windows: creation FILETIME, Linux: /proc start ticks).
    pub start_time: u64,
}

#[derive(Debug, Clone, PartialEq)]
pub enum CaptureScope {
    FullScreen {
        display: u32,
    },
    Private {
        display: u32,
        binding: TargetBinding,
        name: String,
    },
}

impl CaptureScope {
    pub fn binding(&self) -> Option<TargetBinding> {
        match self {
            CaptureScope::Private { binding, .. } => Some(*binding),
            CaptureScope::FullScreen { .. } => None,
        }
    }
    pub fn display(&self) -> u32 {
        match self {
            CaptureScope::FullScreen { display } | CaptureScope::Private { display, .. } => *display,
        }
    }
}

/// A top-level window as the OS lists it, rect in global points.
#[derive(Debug, Clone, PartialEq)]
pub struct WindowInfo {
    pub owner: TargetBinding,
    pub rect: [f64; 4],
    pub on_screen: bool,
}

#[derive(Debug, Clone, PartialEq)]
pub struct CapturePlan {
    /// Area captured, `[x, y, w, h]` in global points.
    pub region: [f64; 4],
    /// Private mode: everything outside these rects (global points) is blacked out.
    pub keep: Option<Vec<[f64; 4]>>,
    /// Private mode: number of the target's windows in the frame.
    pub windows: Option<u32>,
    /// Password fields (global points) to black out before the frame is
    /// encoded. The session fills it from `Accessibility::secure_fields`;
    /// the backend pads each one and paints it opaque.
    pub mask: Vec<[f64; 4]>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Refusal {
    /// Private mode and the target has no on-screen window: capture nothing.
    NoTargetWindow,
}

pub const CROP_PADDING_PT: f64 = 8.0;

fn intersect(a: [f64; 4], b: [f64; 4]) -> Option<[f64; 4]> {
    let x1 = a[0].max(b[0]);
    let y1 = a[1].max(b[1]);
    let x2 = (a[0] + a[2]).min(b[0] + b[2]);
    let y2 = (a[1] + a[3]).min(b[1] + b[3]);
    (x2 > x1 && y2 > y1).then_some([x1, y1, x2 - x1, y2 - y1])
}

/// Windows lists windows topmost first. For the first visible window of
/// this app instance, pick the display showing the largest part of it.
/// On equal areas keep the earlier display (primary first).
pub(crate) fn private_display(binding: TargetBinding, displays: &[DisplayInfo], windows: &[WindowInfo]) -> Option<u32> {
    for window in windows.iter().filter(|w| w.owner == binding && w.on_screen) {
        let mut best = None;
        let mut area = 0.0;
        for d in displays {
            let [x, y] = d.origin;
            if let Some([_, _, w, h]) = intersect(window.rect, [x, y, d.width_pt, d.height_pt])
                && w * h > area
            {
                area = w * h;
                best = Some(d.id);
            }
        }
        if best.is_some() {
            return best;
        }
    }
    None
}

/// Decide what one frame may show.
pub fn plan_capture(
    scope: &CaptureScope,
    display_bounds: [f64; 4],
    windows: &[WindowInfo],
) -> Result<CapturePlan, Refusal> {
    let binding = match scope {
        CaptureScope::FullScreen { .. } => {
            return Ok(CapturePlan {
                region: display_bounds,
                keep: None,
                windows: None,
                mask: Vec::new(),
            });
        }
        CaptureScope::Private { binding, .. } => *binding,
    };
    let mine: Vec<[f64; 4]> = windows
        .iter()
        .filter(|w| w.owner == binding && w.on_screen && w.rect[2] > 0.0 && w.rect[3] > 0.0)
        .filter_map(|w| intersect(w.rect, display_bounds))
        .collect();
    if mine.is_empty() {
        return Err(Refusal::NoTargetWindow);
    }
    let (mut x1, mut y1, mut x2, mut y2) = (f64::MAX, f64::MAX, f64::MIN, f64::MIN);
    for r in &mine {
        x1 = x1.min(r[0]);
        y1 = y1.min(r[1]);
        x2 = x2.max(r[0] + r[2]);
        y2 = y2.max(r[1] + r[3]);
    }
    let p = CROP_PADDING_PT;
    let region = intersect([x1 - p, y1 - p, x2 - x1 + 2.0 * p, y2 - y1 + 2.0 * p], display_bounds)
        .ok_or(Refusal::NoTargetWindow)?;
    Ok(CapturePlan {
        region,
        windows: Some(mine.len() as u32),
        keep: Some(mine),
        mask: Vec::new(),
    })
}

/// Answers whether a pid is still the same process.
pub trait ProcessProbe {
    fn start_time(&self, pid: u32) -> Option<u64>;
    /// The app instance whose window is in front. None when the backend
    /// cannot tell.
    fn frontmost(&self) -> Option<TargetBinding> {
        None
    }
    /// The window in front, as an opaque number that changes when another
    /// window comes to the front (alt+tab between two windows of one app
    /// too). Cheap: asked about ten times a second on the whole desktop.
    /// None when the backend cannot tell.
    fn front_window(&self) -> Option<u64> {
        None
    }
}

/// Checks every frame before it is sent. In Private mode the first frame from
/// another process, or any frame after the target exited or its pid was
/// reused, latches the guard: capture stops for the rest of the session.
#[derive(Debug, Clone)]
pub struct FrameGuard {
    binding: Option<TargetBinding>,
    tripped: Option<String>,
}

impl FrameGuard {
    pub fn new(scope: &CaptureScope) -> Self {
        FrameGuard {
            binding: scope.binding(),
            tripped: None,
        }
    }
    pub fn tripped(&self) -> Option<&str> {
        self.tripped.as_deref()
    }
    /// `owner` is the process the capture backend says the frame came from.
    pub fn allow(&mut self, owner: Option<TargetBinding>, probe: &dyn ProcessProbe) -> bool {
        if self.tripped.is_some() {
            return false;
        }
        let Some(binding) = self.binding else { return true };
        let why = if owner != Some(binding) {
            Some("frame not from the bound target")
        } else if probe.start_time(binding.pid) != Some(binding.start_time) {
            Some("target exited or its pid was reused")
        } else {
            None
        };
        if let Some(why) = why {
            self.tripped = Some(why.to_string());
            return false;
        }
        true
    }
}

/// One accessibility node as an OS backend reads it, rect in frame pixels.
#[derive(Debug, Clone, PartialEq, Default)]
pub struct AxNode {
    /// Normalized role: button, field, link, tab, menuitem, cell, row, checkbox,
    /// radio, combobox, slider, text, image, group, window, ...
    pub role: String,
    pub title: Option<String>,
    pub label: Option<String>,
    pub placeholder: Option<String>,
    pub id: Option<String>,
    pub value: Option<String>,
    pub enabled: bool,
    /// Password or other protected text: never listed, nor anything under it.
    pub secure: bool,
    pub owner: Option<TargetBinding>,
    pub rect: [i64; 4],
    /// Set on an open menu or dialog ("menu", "dialog"), which sits on top of
    /// the app: everything under it is in that layer, unless a nearer node
    /// names its own.
    pub layer: Option<String>,
    /// A dialog, sheet or alert (a UI Automation dialog, modal window or
    /// Win32 dialog box; an AT-SPI dialog or alert). Its title and text
    /// become the `dialog` of every element under it, as on macOS: the gate
    /// reads an OK button under "Delete Report 12? This cannot be undone."
    /// as a delete.
    pub dialog: bool,
    pub children: Vec<AxNode>,
}

/// Longest `dialog` text, in characters (as on macOS).
pub const DIALOG_LIMIT: usize = 200;
/// Nodes read under a dialog for its text.
const DIALOG_NODES: usize = 80;

/// A dialog's title (its name, else its description), then the text nodes
/// under it, whitespace collapsed, repeats dropped, on one line and capped
/// at DIALOG_LIMIT characters. A bounded walk that never reads under a
/// secure field nor into another process's nodes, and never a field's value.
pub fn dialog_text(d: &AxNode, binding: TargetBinding) -> String {
    let own = d
        .title
        .as_deref()
        .filter(|t| !t.trim().is_empty())
        .or(d.label.as_deref());
    let mut parts: Vec<&str> = own.into_iter().collect();
    let mut stack: Vec<&AxNode> = d.children.iter().rev().collect();
    let mut seen = 0;
    while let Some(n) = stack.pop() {
        if seen >= DIALOG_NODES {
            break;
        }
        seen += 1;
        if n.secure || n.owner != Some(binding) {
            continue; // and nothing under it
        }
        if n.role == "text"
            && let Some(t) = n.title.as_deref()
        {
            parts.push(t);
        }
        stack.extend(n.children.iter().rev());
    }
    let mut out: Vec<String> = Vec::new();
    for p in parts {
        let p = p.split_whitespace().collect::<Vec<_>>().join(" ");
        if !p.is_empty() && !out.contains(&p) {
            out.push(p);
        }
    }
    out.join(" ").chars().take(DIALOG_LIMIT).collect()
}

pub const MAX_ELEMENTS: usize = 150;
const CONTROLS: [&str; 13] = [
    "button", "field", "link", "tab", "menuitem", "cell", "row", "checkbox", "radio", "combobox", "slider", "document",
    "terminal",
];
const CONTENT: [&str; 2] = ["text", "image"];

/// Build the numbered element table of the bound target. What sits in an
/// open menu or dialog (`AxNode::layer`) comes first: it is on top, and the
/// cap must never cut it for controls behind it. Then, within each, enabled
/// controls, then disabled ones, then text and images, each in reading
/// order; at most 150 (`truncated` when more). Nodes of other processes,
/// secure fields and their subtrees are dropped. A node needs positive
/// dimensions and a centre inside the frame to be listed, but its children
/// can qualify independently.
pub fn element_table(roots: &[AxNode], binding: TargetBinding, frame: [u32; 2]) -> (Vec<AxElement>, bool) {
    let mut found = Vec::new();
    for r in roots {
        walk(r, None, None, binding, frame, &[], &mut found);
    }
    number(found, MAX_ELEMENTS)
}

/// Most elements an `ax.result` lists as scrolled out of view.
pub const MAX_OUT_OF_VIEW: usize = 60;
/// What may be listed out of view: rows, links, buttons and fields, and the
/// other controls a click acts on. Never a document or text.
const OUT_OF_VIEW_ROLES: [&str; 10] = [
    "button", "field", "link", "row", "cell", "checkbox", "radio", "tab", "menuitem", "combobox",
];

/// The `out_of_view` of an `ax.result`: what the backend noted scrolled out
/// of view, in its order (nearest to the view first), with the rules of
/// [`element_table`]: only `binding`'s nodes, never a secure field (the
/// backend never notes anything under one). Only named controls with a
/// size, never numbered and never a value: they are listed for a click by
/// name, which scrolls them into view first. At most [`MAX_OUT_OF_VIEW`].
pub fn out_of_view_table(found: &[crate::backend::OutOfView], binding: TargetBinding) -> Vec<AxElement> {
    found
        .iter()
        .filter(|o| o.node.rect[2] > 0 && o.node.rect[3] > 0 && listable(&o.node, binding))
        .take(MAX_OUT_OF_VIEW)
        .map(|o| unlisted(&o.node, Some(o.side)))
        .collect()
}

/// A named control of `binding` a click may scroll to: never a secure
/// field, never another process's.
fn listable(n: &AxNode, binding: TargetBinding) -> bool {
    let named = |s: &Option<String>| s.as_deref().is_some_and(|t| !t.trim().is_empty());
    !n.secure
        && n.owner == Some(binding)
        && OUT_OF_VIEW_ROLES.contains(&n.role.as_str())
        && (named(&n.title) || named(&n.label))
}

/// A node as an unnumbered element with no value.
fn unlisted(n: &AxNode, side: Option<&str>) -> AxElement {
    AxElement {
        n: None,
        role: n.role.clone(),
        title: n.title.clone(),
        label: n.label.clone(),
        placeholder: n.placeholder.clone(),
        id: n.id.clone(),
        value: None,
        enabled: (!n.enabled).then_some(false),
        layer: None,
        dialog: None,
        side: side.map(str::to_string),
        x: n.rect[0],
        y: n.rect[1],
        w: n.rect[2],
        h: n.rect[3],
    }
}

/// Most item names an `ax.result` gives for `find_item`, and the longest
/// name given: a longer one is left out, never cut, so a name the brain
/// asks for again is always the item's whole name.
pub const MAX_ITEM_NAMES: usize = 2000;
pub const MAX_ITEM_NAME_CHARS: usize = 200;

/// The item an `ax.query` `find_item` found in a list, as the element a
/// reveal scrolls to, with the rules of [`out_of_view_table`]: only
/// `binding`'s, never a secure field, only a named control. Its rectangle
/// may still be empty or off the frame: the reveal reads it again.
pub fn found_item(n: &AxNode, binding: TargetBinding) -> Option<AxElement> {
    listable(n, binding).then(|| unlisted(n, None))
}

/// The `item_names` of an `ax.result`: names the backend walked in the
/// app's own lists (it reads no password item and no other process's),
/// trimmed, each once, in list order, none longer than
/// [`MAX_ITEM_NAME_CHARS`], at most [`MAX_ITEM_NAMES`].
pub fn item_names(walked: Vec<String>) -> Vec<String> {
    let mut seen = std::collections::HashSet::new();
    walked
        .into_iter()
        .map(|n| n.trim().to_string())
        .filter(|n| !n.is_empty() && n.chars().count() <= MAX_ITEM_NAME_CHARS && !n.chars().any(char::is_control))
        .filter(|n| seen.insert(n.clone()))
        .take(MAX_ITEM_NAMES)
        .collect()
}

/// Rows the taskbar may take of a whole-desktop table, so a busy window
/// never pushes "open X from the taskbar" off it, nor the taskbar the window.
pub const TASKBAR_ROWS: usize = 40;

/// The whole desktop's table: the window in front and the taskbar, each
/// part read only for its own app instance (`DesktopRoot::owner`), with the
/// same rules as [`element_table`]. An element whose centre is in a
/// `hidden` rect (frame pixels: an excluded app's window, blacked out of the
/// frame) is not listed either. The parts that are not the window in front
/// take at most [`TASKBAR_ROWS`]; the window in front the rest. Also
/// returns how many rows the window in front gave.
pub fn desktop_table(
    roots: &[crate::backend::DesktopRoot],
    hidden: &[[i64; 4]],
    frame: [u32; 2],
) -> (Vec<AxElement>, bool, usize) {
    let (mut front, mut other) = (Vec::new(), Vec::new());
    for r in roots {
        let out = if r.front { &mut front } else { &mut other };
        for n in &r.nodes {
            walk(n, None, None, r.owner, frame, hidden, out);
        }
    }
    sort(&mut other);
    let mut truncated = other.len() > TASKBAR_ROWS;
    other.truncate(TASKBAR_ROWS);
    sort(&mut front);
    let room = MAX_ELEMENTS - other.len();
    truncated |= front.len() > room;
    front.truncate(room);
    let front_rows = front.len();
    front.extend(other);
    let (table, more) = number(front, MAX_ELEMENTS);
    (table, truncated || more, front_rows)
}

/// One listed node: its group (0 enabled control, 1 disabled, 2 content),
/// the open layer it sits in, the node and the dialog text around it.
type Found<'a> = (u8, Option<&'a str>, &'a AxNode, Option<Rc<str>>);

fn sort(found: &mut [Found<'_>]) {
    found.sort_by_key(|(g, layer, n, _)| (layer.is_none(), *g, n.rect[1], n.rect[0]));
}

/// `dialog`: the text of the innermost dialog `n` sits in. A dialog with
/// no text keeps the one around it: the field is never dropped.
fn walk<'a>(
    n: &'a AxNode,
    layer: Option<&'a str>,
    dialog: Option<&Rc<str>>,
    binding: TargetBinding,
    frame: [u32; 2],
    hidden: &[[i64; 4]],
    out: &mut Vec<Found<'a>>,
) {
    if n.secure || n.owner != Some(binding) {
        return; // the whole subtree
    }
    let layer = n.layer.as_deref().or(layer);
    let [x, y, w, h] = n.rect;
    let (cx, cy) = (x + w / 2, y + h / 2);
    let inside = w > 0 && h > 0 && cx >= 0 && cy >= 0 && cx < frame[0] as i64 && cy < frame[1] as i64;
    let covered = hidden
        .iter()
        .any(|r| cx >= r[0] && cy >= r[1] && cx < r[0] + r[2] && cy < r[1] + r[3]);
    let group = if CONTROLS.contains(&n.role.as_str()) {
        Some(if n.enabled { 0 } else { 1 })
    } else if CONTENT.contains(&n.role.as_str()) {
        Some(2)
    } else {
        None
    };
    if let (Some(g), true, false) = (group, inside, covered) {
        out.push((g, layer, n, dialog.cloned()));
    }
    let own: Option<Rc<str>> = n
        .dialog
        .then(|| dialog_text(n, binding))
        .filter(|t| !t.is_empty())
        .map(Rc::from);
    let inner = own.as_ref().or(dialog);
    for c in &n.children {
        walk(c, layer, inner, binding, frame, hidden, out);
    }
}

/// Number the rows in order, at most `cap` (`truncated` when more).
fn number(mut found: Vec<Found<'_>>, cap: usize) -> (Vec<AxElement>, bool) {
    sort(&mut found);
    let truncated = found.len() > cap;
    let table = found
        .into_iter()
        .take(cap)
        .enumerate()
        .map(|(i, (_, layer, n, dialog))| AxElement {
            n: Some(i as u32 + 1),
            role: n.role.clone(),
            title: n.title.clone(),
            label: n.label.clone(),
            placeholder: n.placeholder.clone(),
            id: n.id.clone(),
            value: n.value.clone(),
            enabled: (!n.enabled).then_some(false),
            layer: layer.map(str::to_string),
            dialog: dialog.map(|d| d.to_string()),
            side: None,
            x: n.rect[0],
            y: n.rect[1],
            w: n.rect[2],
            h: n.rect[3],
        })
        .collect();
    (table, truncated)
}

/// `client.state.frontmost_app`: the target's name when it is frontmost, else
/// None. Another app's name never leaves the client.
pub fn frontmost_for_wire(frontmost: Option<TargetBinding>, scope: &CaptureScope) -> Option<String> {
    match scope {
        CaptureScope::Private { binding, name, .. } if frontmost == Some(*binding) => Some(name.clone()),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const APP: TargetBinding = TargetBinding {
        pid: 42,
        start_time: 1000,
    };
    const OTHER: TargetBinding = TargetBinding { pid: 7, start_time: 5 };
    const REUSED: TargetBinding = TargetBinding {
        pid: 42,
        start_time: 2000,
    };

    fn private() -> CaptureScope {
        CaptureScope::Private {
            display: 1,
            binding: APP,
            name: "FixtureApp".into(),
        }
    }

    struct Probe(Option<u64>);
    impl ProcessProbe for Probe {
        fn start_time(&self, _pid: u32) -> Option<u64> {
            self.0
        }
    }

    #[test]
    fn full_screen_is_the_default_scope_and_captures_the_display() {
        let plan = plan_capture(
            &CaptureScope::FullScreen { display: 1 },
            [0.0, 0.0, 1920.0, 1080.0],
            &[],
        )
        .unwrap();
        assert_eq!(
            plan,
            CapturePlan {
                region: [0.0, 0.0, 1920.0, 1080.0],
                keep: None,
                windows: None,
                mask: Vec::new(),
            }
        );
    }

    #[test]
    fn private_display_follows_the_top_window_of_the_bound_instance() {
        let display = |id, origin| DisplayInfo {
            id,
            origin,
            width_pt: 1280.0,
            height_pt: 800.0,
            scale: 1.0,
        };
        let displays = [display(1, [0.0, 0.0]), display(7, [-1280.0, -200.0])];
        let win = |owner, rect, on_screen| WindowInfo { owner, rect, on_screen };
        let primary = [50.0, 50.0, 800.0, 500.0];
        let windows = [
            win(OTHER, primary, true),
            win(REUSED, primary, true),
            win(APP, primary, false),
            win(APP, [10.0, -150.0, 100.0, 50.0], true), // gap between displays
            win(APP, [-320.0, 50.0, 400.0, 200.0], true),
            win(APP, primary, true),
        ];
        assert_eq!(private_display(APP, &displays, &windows), Some(7));
        assert_eq!(private_display(APP, &displays, &windows[..4]), None);
        let tie = win(APP, [-100.0, 10.0, 200.0, 50.0], true);
        assert_eq!(private_display(APP, &displays, &[tie]), Some(1));
    }

    #[test]
    fn private_mode_crops_to_the_target_and_fails_closed() {
        let win = |owner, rect, on_screen| WindowInfo { owner, rect, on_screen };
        let windows = [
            win(APP, [100.0, 100.0, 400.0, 300.0], true),
            win(APP, [600.0, 120.0, 100.0, 100.0], true),
            win(OTHER, [0.0, 0.0, 1920.0, 1080.0], true),
            win(REUSED, [50.0, 50.0, 10.0, 10.0], true),
            win(APP, [900.0, 900.0, 50.0, 50.0], false),
        ];
        let plan = plan_capture(&private(), [0.0, 0.0, 1920.0, 1080.0], &windows).unwrap();
        assert_eq!(plan.region, [92.0, 92.0, 616.0, 316.0]);
        assert_eq!(plan.windows, Some(2));
        assert_eq!(plan.keep.unwrap().len(), 2);
        // Only other apps' windows, or the target minimized: nothing at all.
        assert_eq!(
            plan_capture(&private(), [0.0, 0.0, 1920.0, 1080.0], &windows[2..]),
            Err(Refusal::NoTargetWindow)
        );
    }

    #[test]
    fn frame_guard_latches_on_a_foreign_frame_or_pid_reuse() {
        let alive = Probe(Some(1000));
        let mut g = FrameGuard::new(&private());
        assert!(g.allow(Some(APP), &alive));
        assert!(!g.allow(Some(OTHER), &alive));
        assert!(!g.allow(Some(APP), &alive), "stays stopped for good");
        let mut g = FrameGuard::new(&private());
        assert!(!g.allow(Some(APP), &Probe(Some(2000))), "pid reused");
        let mut g = FrameGuard::new(&private());
        assert!(!g.allow(None, &alive), "unknown owner");
        let mut g = FrameGuard::new(&CaptureScope::FullScreen { display: 1 });
        assert!(g.allow(None, &Probe(None)));
    }

    fn node(role: &str, title: &str, owner: TargetBinding, rect: [i64; 4]) -> AxNode {
        AxNode {
            role: role.into(),
            title: Some(title.into()),
            enabled: true,
            owner: Some(owner),
            rect,
            ..Default::default()
        }
    }

    #[test]
    fn element_table_holds_only_the_target_and_skips_secure_fields() {
        let mut login = node("group", "login", APP, [0, 0, 400, 300]);
        let mut password = node("field", "Password", APP, [10, 50, 200, 20]);
        password.secure = true;
        password.children.push(node("text", "inner", APP, [12, 52, 10, 10]));
        let mut disabled = node("button", "Later", APP, [10, 10, 50, 20]);
        disabled.enabled = false;
        login.children = vec![
            node("text", "Welcome", APP, [10, 0, 80, 10]),
            password,
            node("button", "Sign in", APP, [100, 100, 60, 20]),
            disabled,
            node("field", "User", APP, [10, 20, 200, 20]),
            node("button", "Other app", OTHER, [10, 200, 60, 20]),
            node("button", "Offscreen", APP, [5000, 5000, 10, 10]),
        ];
        let (table, truncated) = element_table(&[login], APP, [400, 300]);
        let names: Vec<_> = table
            .iter()
            .map(|e| (e.n.unwrap(), e.title.clone().unwrap(), e.enabled))
            .collect();
        assert_eq!(
            names,
            vec![
                (1, "User".to_string(), None),
                (2, "Sign in".to_string(), None),
                (3, "Later".to_string(), Some(false)),
                (4, "Welcome".to_string(), None),
            ]
        );
        assert!(!truncated);
        let many: Vec<AxNode> = (0..200).map(|i| node("button", "b", APP, [i, 0, 1, 1])).collect();
        let (table, truncated) = element_table(&many, APP, [400, 300]);
        assert_eq!((table.len(), truncated), (MAX_ELEMENTS, true));
    }

    #[test]
    fn elements_in_a_dialog_carry_its_title_and_text() {
        // From the original project's 0.3.0 release: an OK button under
        // "Delete report? ... cannot be undone." reads as a delete to the gate.
        let mut win = node("window", "Reports", APP, [0, 0, 400, 300]);
        let mut dialog = node("group", "Delete report", APP, [50, 50, 300, 200]);
        dialog.dialog = true;
        let mut pw = node("field", "Password", APP, [60, 100, 100, 20]);
        pw.secure = true;
        pw.children.push(node("text", "hunter2", APP, [60, 100, 10, 10]));
        let mut typed = node("field", "Name", APP, [60, 130, 100, 20]);
        typed.value = Some("Report 12 draft".into());
        dialog.children = vec![
            node("text", "Delete  \"Report 12\"?", APP, [60, 60, 200, 20]),
            node("text", "This cannot\nbe undone.", APP, [60, 80, 200, 20]),
            node("text", "Delete report", APP, [60, 90, 200, 5]), // the title again: once
            pw,
            typed,
            node("text", "Other app", OTHER, [60, 120, 50, 10]),
            node("button", "OK", APP, [60, 150, 50, 20]),
        ];
        win.children = vec![node("button", "New", APP, [10, 10, 50, 20]), dialog];
        let (table, _) = element_table(&[win], APP, [400, 300]);
        let ok = table.iter().find(|e| e.title.as_deref() == Some("OK")).unwrap();
        let text = "Delete report Delete \"Report 12\"? This cannot be undone.";
        assert_eq!(ok.dialog.as_deref(), Some(text), "no password, field value or other app");
        let new = table.iter().find(|e| e.title.as_deref() == Some("New")).unwrap();
        assert_eq!(new.dialog, None, "outside the dialog");
        assert!(
            serde_json::to_value(new).unwrap().get("dialog").is_none(),
            "omitted outside"
        );
        assert_eq!(serde_json::to_value(ok).unwrap()["dialog"], text);
    }

    #[test]
    fn dialog_text_is_capped_and_an_empty_inner_dialog_keeps_the_outer_one() {
        let mut outer = node("window", "Erase disk?", APP, [0, 0, 400, 300]);
        outer.dialog = true;
        let mut inner = node("group", "", APP, [0, 0, 400, 300]);
        inner.title = None;
        inner.dialog = true;
        inner.children = vec![node("button", "Erase", APP, [10, 10, 50, 20])];
        outer.children = vec![inner];
        let (table, _) = element_table(&[outer], APP, [400, 300]);
        assert_eq!(table[0].dialog.as_deref(), Some("Erase disk?"));
        let mut long = node("window", &"x".repeat(500), APP, [0, 0, 400, 300]);
        long.dialog = true;
        assert_eq!(dialog_text(&long, APP).chars().count(), DIALOG_LIMIT);
        // A dialog of another process names nothing (and is never walked).
        let mut foreign = node("window", "Delete all?", OTHER, [0, 0, 400, 300]);
        foreign.dialog = true;
        foreign.children = vec![node("button", "OK", APP, [10, 10, 50, 20])];
        assert!(element_table(&[foreign], APP, [400, 300]).0.is_empty());
    }

    fn layer(role: &str, layer: &str, rect: [i64; 4], children: Vec<AxNode>) -> AxNode {
        AxNode {
            layer: Some(layer.into()),
            children,
            ..node(role, layer, APP, rect)
        }
    }

    #[test]
    fn an_open_dialog_or_menu_is_listed_first_and_marked() {
        // A toolbar "Save" behind a modal "Save changes?" dialog: the
        // dialog's own buttons come first, marked, in the usual order.
        let mut later = node("button", "Later", APP, [260, 300, 80, 20]);
        later.enabled = false;
        let dialog = layer(
            "window",
            "dialog",
            [100, 200, 300, 150],
            vec![
                node("text", "Save changes?", APP, [110, 210, 200, 20]),
                node("button", "Don't Save", APP, [180, 300, 80, 20]),
                node("button", "Save", APP, [100, 300, 80, 20]),
                later,
            ],
        );
        let window = node("window", "Report", APP, [0, 0, 1000, 800]);
        let window = AxNode {
            children: vec![
                node("button", "Save", APP, [10, 10, 60, 20]),
                node("text", "Report", APP, [10, 40, 60, 20]),
            ],
            ..window
        };
        let (table, truncated) = element_table(&[dialog, window], APP, [1000, 800]);
        let rows: Vec<_> = table
            .iter()
            .map(|e| (e.n.unwrap(), e.title.clone().unwrap(), e.layer.as_deref(), e.y))
            .collect();
        assert_eq!(
            rows,
            vec![
                (1, "Save".into(), Some("dialog"), 300),
                (2, "Don't Save".into(), Some("dialog"), 300),
                (3, "Later".into(), Some("dialog"), 300),
                (4, "Save changes?".into(), Some("dialog"), 210),
                (5, "Save".into(), None, 10),
                (6, "Report".into(), None, 40),
            ]
        );
        assert!(!truncated);

        // Without the dialog nothing is marked and the order is as before.
        let window = AxNode {
            children: vec![node("button", "Save", APP, [10, 10, 60, 20])],
            ..node("window", "Report", APP, [0, 0, 1000, 800])
        };
        let (table, _) = element_table(&[window], APP, [1000, 800]);
        assert_eq!((table.len(), table[0].layer.as_deref()), (1, None));
    }

    #[test]
    fn the_cap_never_cuts_an_open_dialog_for_controls_behind_it() {
        let mut behind: Vec<AxNode> = (0..200)
            .map(|i| node("cell", "c", APP, [i % 10 * 40, i / 10 * 20, 30, 10]))
            .collect();
        behind.push(layer(
            "window",
            "dialog",
            [400, 500, 200, 100],
            vec![
                node("button", "OK", APP, [420, 560, 60, 20]),
                node("button", "Cancel", APP, [500, 560, 60, 20]),
            ],
        ));
        let (table, truncated) = element_table(&behind, APP, [1000, 800]);
        assert_eq!((table.len(), truncated), (MAX_ELEMENTS, true));
        let first: Vec<_> = table[..2]
            .iter()
            .map(|e| (e.title.as_deref(), e.layer.as_deref()))
            .collect();
        assert_eq!(
            first,
            vec![(Some("OK"), Some("dialog")), (Some("Cancel"), Some("dialog"))]
        );
        assert!(table[2..].iter().all(|e| e.layer.is_none()));
    }

    #[test]
    fn the_nearest_open_container_names_the_layer() {
        // A menu opened from a dialog: its items are in the menu; the
        // dialog's other controls stay in the dialog. Another app's node
        // and a secure field are still left out, with everything under them.
        let mut secure = node("field", "Password", APP, [10, 90, 100, 20]);
        secure.secure = true;
        secure.children.push(node("button", "Reveal", APP, [90, 90, 20, 20]));
        let menu = layer(
            "group",
            "menu",
            [200, 50, 120, 60],
            vec![node("menuitem", "Copy", APP, [200, 55, 120, 20])],
        );
        let foreign = layer(
            "group",
            "menu",
            [0, 0, 50, 50],
            vec![node("menuitem", "Theirs", OTHER, [0, 0, 50, 20])],
        );
        let dialog = layer(
            "window",
            "dialog",
            [0, 0, 400, 300],
            vec![node("button", "Close", APP, [10, 10, 60, 20]), menu, secure, foreign],
        );
        let (table, _) = element_table(&[dialog], APP, [400, 300]);
        let rows: Vec<_> = table
            .iter()
            .map(|e| (e.title.clone().unwrap(), e.layer.clone().unwrap()))
            .collect();
        assert_eq!(
            rows,
            vec![("Close".into(), "dialog".into()), ("Copy".into(), "menu".into())]
        );
    }

    #[test]
    fn empty_controls_do_not_count_toward_the_element_limit() {
        let mut roots = vec![node("button", "Empty", APP, [0; 4]); MAX_ELEMENTS];
        roots.push(node("button", "Save", APP, [20, 20, 80, 30]));

        let (table, truncated) = element_table(&roots, APP, [400, 300]);
        assert!(!truncated);
        assert_eq!(table.len(), 1);
        assert_eq!(table[0].n, Some(1));
        assert_eq!(table[0].title.as_deref(), Some("Save"));
    }

    #[test]
    fn non_positive_bounds_skip_the_node_but_keep_visible_children() {
        for (w, h) in [(0, 10), (10, 0), (-1, 10), (10, -1)] {
            let mut parent = node("row", "Empty", APP, [10, 10, w, h]);
            parent.children.push(node("button", "Child", APP, [20, 20, 1, 1]));

            let (table, _) = element_table(&[parent], APP, [400, 300]);
            assert_eq!(table.len(), 1);
            assert_eq!(table[0].title.as_deref(), Some("Child"));
        }
    }

    #[test]
    fn the_desktop_table_reads_each_part_for_its_own_app_and_keeps_room_for_the_taskbar() {
        use crate::backend::DesktopRoot;
        const SHELL: TargetBinding = TargetBinding { pid: 9, start_time: 9 };
        let mut window = node("window", "Report", APP, [0, 0, 1000, 700]);
        let mut pw = node("field", "Password", APP, [10, 90, 100, 20]);
        pw.secure = true;
        pw.children.push(node("text", "hunter2", APP, [10, 90, 20, 20]));
        window.children = vec![
            node("button", "Save", APP, [10, 10, 60, 20]),
            node("button", "Taskbar button in the app's tree", SHELL, [10, 40, 60, 20]),
            pw,
            node("button", "Under a blacked-out window", APP, [500, 500, 60, 20]),
        ];
        let bar = AxNode {
            children: vec![
                node("button", "Start", SHELL, [400, 760, 40, 40]),
                node("button", "The app's own node in the taskbar", APP, [460, 760, 40, 40]),
            ],
            ..node("group", "Taskbar", SHELL, [0, 752, 1000, 48])
        };
        let roots = [
            DesktopRoot {
                owner: APP,
                nodes: vec![window],
                front: true,
            },
            DesktopRoot {
                owner: SHELL,
                nodes: vec![bar],
                front: false,
            },
        ];
        let hidden = [[480, 480, 100, 100]];
        let (table, truncated, front) = desktop_table(&roots, &hidden, [1000, 800]);
        let names: Vec<_> = table.iter().map(|e| (e.n.unwrap(), e.title.clone().unwrap())).collect();
        assert_eq!(names, vec![(1, "Save".to_string()), (2, "Start".to_string())]);
        assert_eq!((truncated, front), (false, 1));

        // A busy window and a full taskbar: the taskbar keeps its rows.
        let busy: Vec<AxNode> = (0..300)
            .map(|i| node("cell", "c", APP, [i % 20 * 40, i / 20 * 20, 30, 10]))
            .collect();
        let pinned: Vec<AxNode> = (0..60)
            .map(|i| node("button", "app", SHELL, [i * 15, 770, 14, 20]))
            .collect();
        let roots = [
            DesktopRoot {
                owner: APP,
                nodes: busy,
                front: true,
            },
            DesktopRoot {
                owner: SHELL,
                nodes: pinned,
                front: false,
            },
        ];
        let (table, truncated, front) = desktop_table(&roots, &[], [1000, 800]);
        assert_eq!(
            (table.len(), truncated, front),
            (MAX_ELEMENTS, true, MAX_ELEMENTS - TASKBAR_ROWS)
        );
        assert_eq!(table.iter().filter(|e| e.role == "button").count(), TASKBAR_ROWS);
        // Numbered once, in order.
        assert!(table.iter().enumerate().all(|(i, e)| e.n == Some(i as u32 + 1)));
        // Nothing read: an empty table.
        assert_eq!(desktop_table(&[], &[], [1000, 800]), (Vec::new(), false, 0));
    }

    #[test]
    fn other_apps_names_never_reach_the_wire() {
        assert_eq!(frontmost_for_wire(Some(APP), &private()), Some("FixtureApp".into()));
        assert_eq!(frontmost_for_wire(Some(OTHER), &private()), None);
        assert_eq!(
            frontmost_for_wire(Some(OTHER), &CaptureScope::FullScreen { display: 1 }),
            None
        );
    }
}
