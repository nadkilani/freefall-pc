//! Sharing one whole display the person chose (`--display N`, #23). A whole
//! session against a scripted brain in memory, with the fake OS backends:
//! frames of display 2 say where they are, password fields on it are still
//! blacked out through the same frame plan, and a display that is unplugged
//! ends the run: capture never moves to another display.

use std::time::Duration;

use freefall_client_core::fakes::{self, FakeHandles};
use freefall_client_core::media;
use freefall_client_core::privacy::CaptureScope;
use freefall_client_core::protocol::*;
use freefall_client_core::runner::chosen_display;
use freefall_client_core::transport::{Incoming, MemTransport, Transport, mem_pair};
use freefall_client_core::{Client, ClientConfig};
use serde_json::{Value, json};

const T: Duration = Duration::from_millis(200);
/// Display 2 of the issue: 1920x1080 physical pixels at 150%, left of display 1.
const SECOND: [f64; 4] = [-1920.0, 0.0, 1920.0, 1080.0];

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
}

fn add_second(h: &FakeHandles) {
    h.more_displays.borrow_mut().push(DisplayInfo {
        id: 2,
        origin: [SECOND[0], SECOND[1]],
        width_pt: SECOND[2],
        height_pt: SECOND[3],
        scale: 1.0,
    });
}

/// A Windows session sharing display `n`, chosen as the runner chooses it.
fn session(n: u32) -> (Client<MemTransport>, Brain, FakeHandles, Value) {
    let (client_end, brain_end) = mem_pair();
    let (backends, handles) = fakes::backends(None);
    add_second(&handles);
    let mut cfg = ClientConfig::new("freefall-windows/0.1");
    cfg.mode = Mode::Guide;
    let display = chosen_display(&backends.capture.displays(), n, Some(SECOND)).unwrap();
    cfg.scope = CaptureScope::FullScreen { display };
    cfg.display_chosen = true;
    let mut brain = Brain(brain_end);
    brain.say("session.created", json!({"session": "s_1", "brain": "freefall/0.2"}));
    let mut c = Client::new(cfg, client_end, backends);
    c.start(Duration::from_secs(1)).unwrap();
    let create = brain.expect("session.create");
    (c, brain, handles, create)
}

#[test]
fn the_chosen_display_is_captured_and_its_frames_say_where_they_are() {
    let (mut c, mut brain, _h, create) = session(2);
    // The brain plans on the shared display from the first message.
    assert_eq!(create["displays"][0]["id"], 2, "{create}");
    assert_eq!(create["displays"][0]["origin"], json!([-1920.0, 0.0]));
    assert!(create.get("target_app").is_none(), "a display binds no app");
    assert!(c.capture_once().unwrap());
    brain.expect("media");
    let meta = brain.expect(ev::FRAME_META);
    assert_eq!(meta["display"], 2);
    assert_eq!(meta["region"], json!(SECOND), "a pointer maps onto display 2, never display 1");
    assert!(brain.idle(), "no element table without a bound app");
}

#[test]
fn password_fields_on_the_chosen_display_are_masked_through_the_frame_plan() {
    let (mut c, mut brain, h, _) = session(2);
    let on_second = [-1500.0, 300.0, 240.0, 24.0];
    let on_first = [100.0, 100.0, 240.0, 24.0];
    *h.secure.borrow_mut() = vec![on_second, on_first];
    assert!(c.capture_once().unwrap());
    brain.expect("media");
    brain.expect(ev::FRAME_META);
    assert_eq!(*h.masks.borrow(), vec![vec![on_second]], "the field inside display 2 is blacked out");
}

#[test]
fn an_unplugged_display_stops_capture_and_never_falls_back() {
    let (mut c, mut brain, h, _) = session(2);
    assert!(c.capture_once().unwrap());
    brain.expect("media");
    brain.expect(ev::FRAME_META);
    h.more_displays.borrow_mut().clear();
    let why = c.capture_once().unwrap_err();
    assert!(why.contains("Display 2 was disconnected"), "{why}");
    assert!(brain.idle(), "no frame of display 1 or any other");
    assert_eq!(*h.grabs.borrow(), 1);
}

#[test]
fn display_1_chosen_on_purpose_is_pinned_too() {
    let (client_end, brain_end) = mem_pair();
    let (backends, _h) = fakes::backends(None);
    let mut cfg = ClientConfig::new("freefall-windows/0.1");
    cfg.scope = CaptureScope::FullScreen {
        display: chosen_display(&backends.capture.displays(), 1, Some([0.0, 0.0, 1280.0, 800.0])).unwrap(),
    };
    cfg.display_chosen = true;
    let mut brain = Brain(brain_end);
    brain.say("session.created", json!({"session": "s_1", "brain": "freefall/0.2"}));
    let mut c = Client::new(cfg, client_end, backends);
    c.start(Duration::from_secs(1)).unwrap();
    brain.expect("session.create");
    assert!(c.capture_once().unwrap());
    brain.expect("media");
    assert_eq!(brain.expect(ev::FRAME_META)["region"], json!([0.0, 0.0, 1280.0, 800.0]));
}

#[test]
fn the_primary_screen_without_a_choice_is_unchanged() {
    let (client_end, brain_end) = mem_pair();
    let (backends, _h) = fakes::backends(None);
    let cfg = ClientConfig::new("freefall-windows/0.1");
    let mut brain = Brain(brain_end);
    brain.say("session.created", json!({"session": "s_1", "brain": "freefall/0.2"}));
    let mut c = Client::new(cfg, client_end, backends);
    c.start(Duration::from_secs(1)).unwrap();
    brain.expect("session.create");
    assert!(c.capture_once().unwrap());
    brain.expect("media");
    let meta = brain.expect(ev::FRAME_META);
    assert_eq!(meta["display"], 1);
    assert!(meta.get("region").is_none());
}

/// The whole desktop (`--desktop`): every frame shows the display that holds
/// the app in front, and says where it is.
#[test]
fn the_whole_desktop_follows_the_window_in_front_from_frame_to_frame() {
    use freefall_client_core::privacy::{TargetBinding, WindowInfo};
    let (client_end, brain_end) = mem_pair();
    let (backends, h) = fakes::backends(None);
    add_second(&h);
    let mut cfg = ClientConfig::new("freefall-windows/0.1");
    cfg.mode = Mode::Drive;
    cfg.drive_consent = true;
    cfg.follow_front = true;
    let mut brain = Brain(brain_end);
    brain.say("session.created", json!({"session": "s_1", "brain": "freefall/0.2"}));
    let mut c = Client::new(cfg, client_end, backends);
    c.start(Duration::from_secs(1)).unwrap();
    brain.expect("session.create");
    let mail = TargetBinding { pid: 77, start_time: 1 };
    let on = |rect: [f64; 4]| vec![WindowInfo { owner: mail, rect, on_screen: true }];
    // Nothing in front: display 1, as before.
    assert!(c.capture_once().unwrap());
    brain.expect("media");
    let meta = brain.expect(ev::FRAME_META);
    assert_eq!(meta["display"], 1);
    assert!(meta["region"].is_array(), "whole-desktop frames say where they are");
    // The app in front is on display 2: the next frame is display 2.
    *h.frontmost.borrow_mut() = Some(mail);
    *h.moved.borrow_mut() = Some(on([-1500.0, 100.0, 800.0, 600.0]));
    assert!(c.capture_once().unwrap());
    brain.expect("media");
    let meta = brain.expect(ev::FRAME_META);
    assert_eq!((meta["display"].clone(), meta["region"].clone()), (json!(2), json!(SECOND)));
    // Back on display 1.
    *h.moved.borrow_mut() = Some(on([100.0, 100.0, 800.0, 600.0]));
    assert!(c.capture_once().unwrap());
    brain.expect("media");
    assert_eq!(brain.expect(ev::FRAME_META)["display"], 1);
}
