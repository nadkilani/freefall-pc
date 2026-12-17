//! Password fields blacked out of frames, frames held when they cannot be
//! (#17), and capture following the shared app to another display (#31).
//! A whole session against a scripted brain in memory, with the fake OS
//! backends: nothing on this machine is captured or touched.

use std::time::Duration;

use freefall_client_core::fakes::{self, FakeHandles};
use freefall_client_core::media;
use freefall_client_core::plan::PlannedEvent;
use freefall_client_core::privacy::{CaptureScope, TargetBinding, WindowInfo};
use freefall_client_core::protocol::*;
use freefall_client_core::transport::{Incoming, MemTransport, Transport, mem_pair};
use freefall_client_core::{Client, ClientConfig};
use serde_json::{Value, json};

const APP: TargetBinding = TargetBinding {
    pid: 4242,
    start_time: 1,
};
const T: Duration = Duration::from_millis(200);
/// The fake app's window: [100, 100, 800, 500] on display 1 (1280x800).
const FIELD: [f64; 4] = [140.0, 160.0, 200.0, 24.0];

struct Brain(MemTransport);

impl Brain {
    fn say(&mut self, kind: &str, data: Value) {
        let env = json!({"type": kind, "id": "evt_b", "session": "s_1", "ts": 1.0, "data": data});
        self.0.send_text(env.to_string()).unwrap();
    }
    fn next(&mut self) -> (String, Value) {
        match self.0.recv(T).unwrap().expect("client sent nothing") {
            Incoming::Text(t) => {
                let v: Value = serde_json::from_str(&t).unwrap();
                (v["type"].as_str().unwrap().to_string(), v["data"].clone())
            }
            Incoming::Binary(b) => {
                let (kind, ts, seq, _) = media::decode(&b).unwrap();
                ("media".into(), json!({"kind": kind as u8, "ts": ts, "seq": seq}))
            }
            Incoming::Closed => panic!("closed"),
        }
    }
    fn expect(&mut self, kind: &str) -> Value {
        let (k, d) = self.next();
        assert_eq!(k, kind, "{d}");
        d
    }
    fn idle(&mut self) -> bool {
        self.0.recv(Duration::from_millis(20)).unwrap().is_none()
    }
    /// Read a frame: its media, its metadata and (Private mode) its table.
    fn frame(&mut self, private: bool) -> Value {
        self.expect("media");
        let meta = self.expect(ev::FRAME_META);
        if private {
            self.expect(ev::AX_ELEMENTS);
        }
        meta
    }
}

fn session(client: &str, mode: Mode, private: bool) -> (Client<MemTransport>, Brain, FakeHandles) {
    let (client_end, brain_end) = mem_pair();
    let (backends, handles) = fakes::backends(private.then_some(APP));
    let mut cfg = ClientConfig::new(client);
    cfg.mode = mode;
    if private {
        cfg.scope = CaptureScope::Private {
            display: 1,
            binding: APP,
            name: "FixtureApp".into(),
        };
    }
    let mut brain = Brain(brain_end);
    brain.say("session.created", json!({"session": "s_1", "brain": "freefall/0.2"}));
    let mut c = Client::new(cfg, client_end, backends);
    c.start(Duration::from_secs(1)).unwrap();
    brain.expect("session.create");
    (c, brain, handles)
}

fn command(brain: &mut Brain, c: &mut Client<MemTransport>, cmds: Value) -> Vec<Value> {
    brain.say("computer.commands", json!({ "cmds": cmds }));
    c.pump(T).unwrap();
    brain.expect("computer.command.results")["results"]
        .as_array()
        .unwrap()
        .clone()
}

fn click(seq: u32, mode: &str) -> Value {
    json!([{"cmd_id": format!("c{seq}"), "line": "click 10 10", "frame_seq": seq, "mode": mode}])
}

#[test]
fn password_fields_reach_the_grab_as_the_mask_on_the_full_screen() {
    let (mut c, mut brain, h) = session("freefall-test/0.1", Mode::DryRun, false);
    *h.secure.borrow_mut() = vec![FIELD];
    assert!(c.capture_once().unwrap());
    brain.frame(false);
    assert_eq!(*h.masks.borrow(), vec![vec![FIELD]]);
    assert_eq!(*h.secure_reads.borrow(), vec![None, None], "read before and after the grab, no target");
}

#[test]
fn private_frames_mask_the_targets_fields_inside_the_region_only() {
    let (mut c, mut brain, h) = session("freefall-test/0.1", Mode::DryRun, true);
    // One field in the app's window, one partly over its edge, one far outside the region.
    let edge = [80.0, 300.0, 40.0, 20.0];
    *h.secure.borrow_mut() = vec![FIELD, edge, [1200.0, 700.0, 50.0, 20.0]];
    assert!(c.capture_once().unwrap());
    brain.frame(true);
    assert_eq!(*h.masks.borrow(), vec![vec![FIELD, edge]]);
    assert_eq!(h.secure_reads.borrow()[0], Some(APP), "only the bound app is asked");
}

#[test]
fn no_frame_is_sent_while_a_password_field_cannot_be_checked() {
    let (mut c, mut brain, h) = session("freefall-test/0.1", Mode::DryRun, false);
    *h.secure_fail.borrow_mut() = Some("the focused element may be a password field and could not be checked".into());
    assert!(!c.capture_once().unwrap());
    assert!(!c.capture_once().unwrap());
    assert!(brain.idle(), "nothing sent");
    assert_eq!(*h.grabs.borrow(), 0, "nothing captured");
    assert_eq!(
        c.frames_held(),
        Some("frame held: the focused element may be a password field and could not be checked")
    );
    let held: Vec<_> = c.log.iter().filter(|l| l.starts_with("frame held: ")).collect();
    assert_eq!(held.len(), 1, "said once, not every tick");
    // Checked again: frames resume.
    *h.secure_fail.borrow_mut() = None;
    assert!(c.capture_once().unwrap());
    brain.frame(false);
    assert_eq!(c.frames_held(), None);
    assert!(c.log.iter().any(|l| l == "frames flow again"));
}

#[test]
fn a_field_the_backend_cannot_place_holds_the_frame() {
    let (mut c, mut brain, h) = session("freefall-test/0.1", Mode::DryRun, false);
    for bad in [[0.0, 0.0, 0.0, 20.0], [f64::NAN, 1.0, 5.0, 5.0]] {
        *h.secure.borrow_mut() = vec![FIELD, bad];
        assert!(!c.capture_once().unwrap());
        assert!(brain.idle());
    }
    assert_eq!(*h.grabs.borrow(), 0);
    assert_eq!(c.frames_held(), Some("frame held: a password field has no usable bounds"));
}

#[test]
fn a_hold_that_lasts_goes_to_the_brain_and_ends_before_the_next_frame() {
    let (mut c, mut brain, h) = session("freefall-test/0.1", Mode::DryRun, false);
    *h.pointer.borrow_mut() = Some(Point { x: 5.0, y: 5.0 });
    c.hold_report_after = 0.0;
    *h.secure_fail.borrow_mut() = Some("frame held: the focused element may be a password field and could not be checked".into());
    assert!(!c.capture_once().unwrap());
    let state = brain.expect(ev::CLIENT_STATE);
    assert_eq!(
        state["frames_held"],
        "frame held: the focused element may be a password field and could not be checked"
    );
    assert!(state["frames_held_since"].as_f64().is_some());
    // Held again: nothing new to say.
    assert!(!c.capture_once().unwrap());
    assert!(brain.idle());
    // It clears before the frame that ends it, as the brain expects.
    *h.secure_fail.borrow_mut() = None;
    assert!(c.capture_once().unwrap());
    let cleared = brain.expect(ev::CLIENT_STATE);
    assert!(cleared.get("frames_held").is_none(), "{cleared}");
    brain.frame(false);
}

#[test]
fn a_short_hold_is_not_reported() {
    let (mut c, mut brain, h) = session("freefall-test/0.1", Mode::DryRun, false);
    *h.pointer.borrow_mut() = Some(Point { x: 5.0, y: 5.0 });
    *h.secure_fail.borrow_mut() = Some("could not be checked".into());
    assert!(!c.capture_once().unwrap());
    assert!(brain.idle(), "the default is to wait 2 s before telling anyone");
    *h.secure_fail.borrow_mut() = None;
    assert!(c.capture_once().unwrap());
    brain.frame(false);
}

#[test]
fn a_field_that_moves_during_the_grab_drops_the_frame() {
    let (mut c, mut brain, h) = session("freefall-test/0.1", Mode::DryRun, false);
    let moved = [FIELD[0] + 30.0, FIELD[1], FIELD[2], FIELD[3]];
    h.secure_next.borrow_mut().extend([Ok(vec![FIELD]), Ok(vec![moved])]);
    assert!(!c.capture_once().unwrap());
    assert!(brain.idle(), "dropped, never sent");
    assert!(c.log.iter().any(|l| l.starts_with("frame dropped")), "{:?}", c.log);
    // A focused field that cannot be checked after the grab drops it too.
    h.secure_next
        .borrow_mut()
        .extend([Ok(vec![FIELD]), Err("could not be checked".to_string())]);
    assert!(!c.capture_once().unwrap());
    assert!(brain.idle());
    // Still in place: sent.
    *h.secure.borrow_mut() = vec![FIELD];
    assert!(c.capture_once().unwrap());
    brain.frame(false);
}

#[test]
fn a_window_that_moves_during_the_grab_drops_the_frame() {
    let (mut c, mut brain, h) = session("freefall-test/0.1", Mode::DryRun, true);
    *h.secure.borrow_mut() = vec![FIELD];
    *h.move_during_grab.borrow_mut() = Some(vec![WindowInfo {
        owner: APP,
        rect: [160.0, 100.0, 800.0, 500.0],
        on_screen: true,
    }]);
    assert!(!c.capture_once().unwrap());
    assert!(brain.idle());
    // The next capture plans for where the window is now.
    assert!(c.capture_once().unwrap());
    let meta = brain.frame(true);
    assert_eq!(meta["region"], json!([152.0, 92.0, 816.0, 516.0]));
}

#[test]
fn another_apps_window_costs_a_shared_app_no_frame() {
    // Private mode reads only the shared app's windows, so a window of
    // another app that opens during the grab changes nothing in the frame.
    let other = WindowInfo {
        owner: TargetBinding { pid: 7, start_time: 1 },
        rect: [0.0, 0.0, 300.0, 200.0],
        on_screen: true,
    };
    let mine = WindowInfo {
        owner: APP,
        rect: [100.0, 100.0, 800.0, 500.0],
        on_screen: true,
    };
    let (mut c, mut brain, h) = session("freefall-test/0.1", Mode::DryRun, true);
    *h.move_during_grab.borrow_mut() = Some(vec![other.clone(), mine.clone()]);
    assert!(c.capture_once().unwrap(), "{:?}", c.log);
    brain.frame(true);
    // On the full screen the same window is in the frame: dropped, with the reason.
    let (mut c, mut brain, h) = session("freefall-test/0.1", Mode::DryRun, false);
    *h.move_during_grab.borrow_mut() = Some(vec![other, mine]);
    assert!(!c.capture_once().unwrap());
    assert!(brain.idle());
    assert!(
        c.log
            .iter()
            .any(|l| l == "frame dropped: the screen changed while it was captured (windows, 0 before and 2 after)"),
        "{:?}",
        c.log
    );
}

#[test]
fn input_waits_while_frames_are_held_and_the_recheck_masks_too() {
    let (mut c, mut brain, h) = session("freefall-test/0.1", Mode::Background, true);
    *h.secure.borrow_mut() = vec![FIELD];
    assert!(c.capture_once().unwrap());
    brain.frame(true);
    // A click on that frame: the recheck grabs again with the same mask, so
    // the fresh frame matches and the click goes out.
    let r = command(&mut brain, &mut c, click(1, "background"));
    assert_eq!(r[0]["ok"], true, "{r:?}");
    assert_eq!(h.masks.borrow().len(), 2);
    assert!(h.masks.borrow().iter().all(|m| *m == vec![FIELD]));
    let posted = h.posted.borrow().len();
    assert!(posted > 0);
    // Now the field cannot be checked: frames are held, and a click planned on
    // the last frame is refused before anything is posted.
    *h.secure_fail.borrow_mut() = Some("could not be checked".into());
    assert!(!c.capture_once().unwrap());
    let r = command(&mut brain, &mut c, click(1, "background"));
    assert_eq!(r[0]["error"], "stale_target", "{r:?}");
    assert_eq!(h.posted.borrow().len(), posted, "nothing posted while held");
}

#[test]
fn dry_run_plans_while_held_but_posts_nothing_anyway() {
    let (mut c, mut brain, h) = session("freefall-test/0.1", Mode::DryRun, false);
    assert!(c.capture_once().unwrap());
    brain.frame(false);
    *h.secure_fail.borrow_mut() = Some("could not be checked".into());
    assert!(!c.capture_once().unwrap());
    let r = command(&mut brain, &mut c, click(1, "dry-run"));
    assert_eq!(r[0]["ok"], true);
    assert!(h.posted.borrow().is_empty());
}

// --- #31: following the app between displays ---

/// Display 2 at 150% scaling: 2560x1440 physical pixels, to the left of
/// display 1 at a negative origin. Windows coordinates are physical pixels,
/// so one global space holds both displays whatever their scaling.
fn second_display(h: &FakeHandles) {
    h.more_displays.borrow_mut().push(DisplayInfo {
        id: 2,
        origin: [-2560.0, -200.0],
        width_pt: 2560.0,
        height_pt: 1440.0,
        scale: 1.0,
    });
}

fn app_at(rect: [f64; 4]) -> Vec<WindowInfo> {
    vec![WindowInfo {
        owner: APP,
        rect,
        on_screen: true,
    }]
}

fn first_move(posted: &[(Mode, PlannedEvent)]) -> (f64, f64) {
    posted
        .iter()
        .find_map(|(_, e)| match e {
            PlannedEvent::MouseMove { x, y } => Some((*x, *y)),
            _ => None,
        })
        .expect("a pointer event")
}

#[test]
fn a_click_planned_before_the_app_moved_display_never_lands_at_the_old_place() {
    let (mut c, mut brain, h) = session("freefall-windows/0.1", Mode::Background, true);
    second_display(&h);
    assert!(c.capture_once().unwrap());
    assert_eq!(brain.frame(true)["display"], 1);
    // Dragged to display 2 between two steps. Before any new frame, the
    // stale-input recheck from 0.4.0 refuses a click planned on frame 1.
    *h.moved.borrow_mut() = Some(app_at([-2000.0, 0.0, 1200.0, 900.0]));
    let r = command(&mut brain, &mut c, click(1, "background"));
    assert_eq!(r[0]["error"], "stale_target", "{r:?}");
    assert!(h.posted.borrow().is_empty());
    // The next capture follows the app without a new approval.
    assert!(c.capture_once().unwrap());
    let meta = brain.frame(true);
    assert_eq!(meta["display"], 2);
    assert_eq!(meta["region"], json!([-2008.0, -8.0, 1216.0, 916.0]));
    assert!(c.log.iter().any(|l| l == "the shared app moved from display 1 to display 2"));
    // Frame 1 stays refused; frame 2 maps onto display 2.
    let r = command(&mut brain, &mut c, click(1, "background"));
    assert_eq!(r[0]["error"], "stale_target");
    assert!(h.posted.borrow().is_empty());
    let r = command(&mut brain, &mut c, click(2, "background"));
    assert_eq!(r[0]["ok"], true, "{r:?}");
    let (x, y) = first_move(&h.posted.borrow());
    assert!((-2008.0..-792.0).contains(&x) && (-8.0..908.0).contains(&y), "{x} {y}");
}

#[test]
fn an_element_table_from_the_old_display_is_stale() {
    let (mut c, mut brain, h) = session("freefall-windows/0.1", Mode::Background, true);
    second_display(&h);
    h.tree.borrow_mut().push(freefall_client_core::privacy::AxNode {
        role: "button".into(),
        title: Some("Send".into()),
        enabled: true,
        owner: Some(APP),
        rect: [600, 300, 80, 30],
        ..Default::default()
    });
    assert!(c.capture_once().unwrap());
    brain.frame(true);
    *h.moved.borrow_mut() = Some(app_at([-2000.0, 0.0, 1200.0, 900.0]));
    assert!(c.capture_once().unwrap());
    brain.frame(true);
    let r = command(
        &mut brain,
        &mut c,
        json!([{"cmd_id": "e", "line": "press #1", "frame_seq": 1, "mode": "background",
                "element": {"table": "t1", "n": 1}}]),
    );
    assert_eq!(r[0]["error"], "stale_target", "{r:?}");
    assert!(h.acted.borrow().is_empty());
}

#[test]
fn an_app_split_across_displays_pauses_with_a_reason() {
    let (mut c, mut brain, h) = session("freefall-windows/0.1", Mode::Background, true);
    second_display(&h);
    *h.pointer.borrow_mut() = Some(Point { x: 5.0, y: 5.0 });
    c.hold_report_after = 0.0;
    assert!(c.capture_once().unwrap());
    brain.frame(true);
    let posted = h.posted.borrow().len();
    // Half on each display.
    *h.moved.borrow_mut() = Some(app_at([-500.0, 100.0, 1000.0, 500.0]));
    assert!(!c.capture_once().unwrap());
    let state = brain.expect(ev::CLIENT_STATE);
    let why = state["frames_held"].as_str().unwrap();
    assert!(why.contains("split across displays"), "{why}");
    assert_eq!(*h.grabs.borrow(), 1, "no pixel captured while split");
    let r = command(&mut brain, &mut c, click(1, "background"));
    assert_eq!(r[0]["error"], "stale_target");
    assert_eq!(h.posted.borrow().len(), posted);
    // Moved onto display 1 again: frames resume there.
    *h.moved.borrow_mut() = Some(app_at([100.0, 100.0, 800.0, 500.0]));
    assert!(c.capture_once().unwrap());
    assert!(brain.expect(ev::CLIENT_STATE).get("frames_held").is_none());
    assert_eq!(brain.frame(true)["display"], 1);
}

#[test]
fn unplugging_the_display_the_app_is_on_follows_it_to_where_windows_put_it() {
    let (mut c, mut brain, h) = session("freefall-windows/0.1", Mode::DryRun, true);
    second_display(&h);
    *h.moved.borrow_mut() = Some(app_at([-2000.0, 0.0, 1200.0, 900.0]));
    assert!(c.capture_once().unwrap());
    assert_eq!(brain.frame(true)["display"], 2);
    // Display 2 is unplugged; Windows moves the window onto display 1.
    h.more_displays.borrow_mut().clear();
    *h.moved.borrow_mut() = Some(app_at([50.0, 40.0, 1000.0, 700.0]));
    assert!(c.capture_once().unwrap());
    let meta = brain.frame(true);
    assert_eq!(meta["display"], 1);
    assert_eq!(meta["region"], json!([42.0, 32.0, 1016.0, 716.0]));
}

#[test]
fn other_clients_keep_their_one_display() {
    // Linux knows one display per session: no following.
    let (mut c, mut brain, h) = session("freefall-linux/0.1", Mode::DryRun, true);
    second_display(&h);
    *h.moved.borrow_mut() = Some(app_at([-2000.0, 0.0, 1200.0, 900.0]));
    assert!(!c.capture_once().unwrap());
    assert!(brain.idle());
    assert!(c.log.iter().any(|l| l == "no frame: NoTargetWindow"), "{:?}", c.log);
}
