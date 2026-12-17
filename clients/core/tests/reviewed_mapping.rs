//! A reviewed step (#1) is rechecked against the screen the person reviewed
//! (`reviewed_seq`), but its coordinates come from the frame the model
//! planned on (`frame_seq`). When the app moved between the two, those
//! coordinates point somewhere else on the reviewed screen: refused.

use std::time::Duration;

use freefall_client_core::fakes;
use freefall_client_core::privacy::{CaptureScope, TargetBinding, WindowInfo};
use freefall_client_core::protocol::*;
use freefall_client_core::transport::{Incoming, MemTransport, Transport, mem_pair};
use freefall_client_core::{Client, ClientConfig};
use serde_json::{Value, json};

const APP: TargetBinding = TargetBinding { pid: 4242, start_time: 1 };

fn say(brain: &mut MemTransport, kind: &str, data: Value) {
    let env = json!({"type": kind, "id": "evt_b", "session": "s_1", "ts": 1.0, "data": data});
    brain.send_text(env.to_string()).unwrap();
}

fn results(brain: &mut MemTransport) -> Vec<Value> {
    let mut out = Vec::new();
    while let Some(m) = brain.recv(Duration::from_millis(5)).unwrap() {
        if let Incoming::Text(t) = m {
            let v: Value = serde_json::from_str(&t).unwrap();
            if v["type"] == "computer.command.results" {
                out.extend(v["data"]["results"].as_array().unwrap().clone());
            }
        }
    }
    out
}

#[test]
fn a_reviewed_step_planned_before_the_app_moved_is_refused() {
    let (client_end, mut brain) = mem_pair();
    let (backends, h) = fakes::backends(Some(APP));
    let mut cfg = ClientConfig::new("freefall-test/0.1");
    cfg.mode = Mode::Background;
    cfg.scope = CaptureScope::Private { display: 1, binding: APP, name: "FixtureApp".into() };
    say(&mut brain, "session.created", json!({"session": "s_1", "brain": "freefall/0.2"}));
    let mut c = Client::new(cfg, client_end, backends);
    c.start(Duration::from_secs(1)).unwrap();
    // Frame 1: the app at [100, 100, 800, 500]. The model plans on it.
    assert!(c.capture_once().unwrap());
    // The app moves 300 px right; frame 2 is the screen the person reviews.
    *h.moved.borrow_mut() = Some(vec![WindowInfo { owner: APP, rect: [400.0, 100.0, 800.0, 500.0], on_screen: true }]);
    assert!(c.capture_once().unwrap());
    results(&mut brain);
    let cmd = json!({"cmd_id": "c1", "line": "click 10 10", "frame_seq": 1, "mode": "background", "reviewed_seq": 2});
    say(&mut brain, "computer.commands", json!({ "cmds": [cmd] }));
    c.pump(Duration::from_millis(50)).unwrap();
    let r = results(&mut brain);
    assert_eq!(r.len(), 1, "{r:?}");
    assert!(h.posted.borrow().is_empty(), "clicked by the old layout's coordinates: {:?}", h.posted.borrow());
    assert_eq!(r[0]["error"], json!("stale_target"), "{r:?}");
    // Planned on the reviewed screen itself: it runs.
    let cmd = json!({"cmd_id": "c2", "line": "click 10 10", "frame_seq": 2, "mode": "background", "reviewed_seq": 2});
    say(&mut brain, "computer.commands", json!({ "cmds": [cmd] }));
    c.pump(Duration::from_millis(50)).unwrap();
    let r = results(&mut brain);
    assert_eq!(r[0]["ok"], json!(true), "{r:?}");
    assert!(!h.posted.borrow().is_empty());
}
