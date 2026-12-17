//! Pause on takeover (issue 2), the issue's verification with the fake backends:
//! a scripted two-field fill, the person clicks in the bound app after the first
//! entry, and nothing of the second entry reaches the app, then or later. Then the
//! same with the app closed before a resumed session, and with Esc twice.

use std::cell::{Cell, RefCell};
use std::rc::Rc;
use std::time::Duration;

use freefall_client_core::fakes::{self, FakeHandles};
use freefall_client_core::plan::PlannedEvent;
use freefall_client_core::privacy::{AxNode, CaptureScope, TargetBinding};
use freefall_client_core::protocol::*;
use freefall_client_core::safety::{EVENT_TAG, UserEvent, UserEventKind};
use freefall_client_core::transport::{Incoming, MemTransport, Transport, mem_pair};
use freefall_client_core::{Client, ClientConfig};
use serde_json::{Value, json};

const APP: TargetBinding = TargetBinding { pid: 4242, start_time: 1 };

struct Brain(MemTransport);

impl Brain {
    fn say(&mut self, kind: &str, data: Value) {
        let env = json!({"type": kind, "id": "evt_b", "session": "s_1", "ts": 1.0, "data": data});
        self.0.send_text(env.to_string()).unwrap();
    }
    /// Every text event the client sent so far, skipping frames.
    fn drain(&mut self) -> Vec<(String, Value)> {
        let mut out = Vec::new();
        while let Some(m) = self.0.recv(Duration::from_millis(5)).unwrap() {
            if let Incoming::Text(t) = m {
                let v: Value = serde_json::from_str(&t).unwrap();
                out.push((v["type"].as_str().unwrap().to_string(), v["data"].clone()));
            }
        }
        out
    }
}

/// A Background session bound to APP with two named fields (the Windows
/// client's monitor hears only that app, and Esc anywhere). `user` is what the person does, polled by the client.
fn session(handles_alive: bool) -> (Client<MemTransport>, Brain, FakeHandles, Rc<RefCell<Vec<UserEvent>>>) {
    let (client_end, brain_end) = mem_pair();
    let (backends, h) = fakes::backends(Some(APP));
    let mut cfg = ClientConfig::new("freefall-test/0.1");
    cfg.mode = Mode::Background;
    cfg.scope = CaptureScope::Private { display: 1, binding: APP, name: "FormApp".into() };
    let mut brain = Brain(brain_end);
    brain.say("session.created", json!({"session": "s_1", "brain": "freefall/0.2"}));
    let mut c = Client::new(cfg, client_end, backends);
    let user = Rc::new(RefCell::new(Vec::new()));
    let pending = user.clone();
    c.set_user_monitor(Box::new(move || pending.borrow_mut().drain(..).collect()));
    c.start(Duration::from_secs(1)).unwrap();
    for (title, y) in [("First name", 300), ("Last name", 360)] {
        h.tree.borrow_mut().push(AxNode {
            role: "field".into(),
            title: Some(title.into()),
            enabled: true,
            owner: Some(APP),
            rect: [600, y, 200, 30],
            ..Default::default()
        });
    }
    assert!(c.capture_once().unwrap());
    if !handles_alive {
        h.alive.borrow_mut().clear();
    }
    brain.drain();
    (c, brain, h, user)
}

fn cmd(id: &str, line: &str) -> Value {
    json!({"cmd_id": id, "line": line, "frame_seq": 1, "mode": "background"})
}

/// The fill: click the first field, type, click the second, type.
fn fill() -> Value {
    json!({"cmds": [cmd("c1", "click 700 315"), cmd("c2", "type \"Ann\""),
                    cmd("c3", "click 700 375"), cmd("c4", "type \"Lee\"")]})
}

fn click(tag: i64) -> UserEvent {
    UserEvent { kind: UserEventKind::MouseDown, tag, t: 1.0 }
}

fn typed(h: &FakeHandles) -> Vec<String> {
    h.posted.borrow().iter().filter_map(|(_, e)| match e {
        PlannedEvent::Unicode { text } => Some(text.clone()),
        _ => None,
    }).collect()
}

fn pump(c: &mut Client<MemTransport>, n: usize) {
    for _ in 0..n {
        let _ = c.pump(Duration::from_millis(5));
    }
}

/// Background, as in the original: the person's own click in the shared app
/// while Freefall fills the form is not a takeover. Nothing is NACKed, the
/// fill goes on and the session stays up.
#[test]
fn a_click_in_the_shared_app_does_not_stop_a_background_fill() {
    let (mut c, mut brain, h, user) = session(true);
    let fired = Rc::new(Cell::new(false));
    let (watch, posted, flag) = (user.clone(), h.posted.clone(), fired.clone());
    c.set_user_monitor(Box::new(move || {
        let mut out: Vec<UserEvent> = watch.borrow_mut().drain(..).collect();
        out.push(click(EVENT_TAG));
        if !flag.get() && posted.borrow().iter().any(|(_, e)| e.to_string().starts_with("unicode")) {
            flag.set(true);
            out.push(click(0));
        }
        out
    }));
    brain.say("computer.commands", fill());
    pump(&mut c, 20);
    assert!(fired.get(), "the person clicked");
    assert!(!c.stopped(), "a click in Background ended the session");
    assert_eq!(typed(&h), ["Ann", "Lee"], "the whole fill went out");
    let sent = brain.drain();
    assert!(!sent.iter().any(|(k, _)| k == "computer.input.nack"), "no NACK: {sent:?}");
}

#[test]
fn a_resumed_session_never_types_into_a_closed_app() {
    // Resume starts a new session; the app was closed (or replaced) meanwhile.
    let (mut c, mut brain, h, _user) = session(false);
    brain.say("computer.commands", json!({"cmds": [cmd("c1", "click 700 375"), cmd("c2", "type \"Lee\"")]}));
    pump(&mut c, 10);
    assert!(h.posted.borrow().is_empty(), "nothing reaches a closed app: {:?}", h.posted.borrow());
    let results: Vec<Value> = brain.drain().into_iter().filter(|(k, _)| k == "computer.command.results")
        .flat_map(|(_, d)| d["results"].as_array().unwrap().clone()).collect();
    assert!(!results.is_empty() && results.iter().all(|r| r["ok"] == json!(false)), "{results:?}");
}

/// One Esc in the bound app is no takeover in Background; the second within
/// a second stops everything, so the second entry never goes out.
#[test]
fn esc_twice_after_the_first_entry_stops_it_too() {
    let (mut c, mut brain, h, user) = session(true);
    let posted = h.posted.clone();
    let pending = user.clone();
    let sent = Rc::new(Cell::new(false));
    let flag = sent.clone();
    c.set_user_monitor(Box::new(move || {
        let mut out: Vec<UserEvent> = pending.borrow_mut().drain(..).collect();
        if !flag.get() && posted.borrow().iter().any(|(_, e)| e.to_string().starts_with("unicode")) {
            flag.set(true);
            for t in [1.0, 1.2] {
                out.push(UserEvent { kind: UserEventKind::KeyDown { escape: true }, tag: 0, t });
            }
        }
        out
    }));
    brain.say("computer.commands", fill());
    pump(&mut c, 20);
    assert!(c.stopped());
    assert_eq!(typed(&h), ["Ann"]);
    let nack = brain.drain().into_iter().find(|(k, _)| k == "computer.input.nack").expect("a NACK").1;
    assert_eq!(nack["cmd_ids"], json!(["c3", "c4"]));
    let before = h.posted.borrow().len();
    brain.say("computer.commands", json!({"cmds": [cmd("c5", "type \"Lee\"")]}));
    pump(&mut c, 10);
    assert_eq!(h.posted.borrow().len(), before);
}
