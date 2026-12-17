//! `open` (#18) acts on the person's desktop like any posted input, so it
//! waits while frames are held (#17), as every other acting line does.

use std::time::Duration;

use freefall_client_core::fakes;
use freefall_client_core::privacy::{CaptureScope, TargetBinding};
use freefall_client_core::protocol::*;
use freefall_client_core::transport::{Incoming, Transport, mem_pair};
use freefall_client_core::{Client, ClientConfig};
use serde_json::{Value, json};

const APP: TargetBinding = TargetBinding { pid: 4242, start_time: 1 };

#[test]
fn nothing_opens_while_frames_are_held() {
    let (client_end, mut brain) = mem_pair();
    let (backends, h) = fakes::backends(Some(APP));
    let mut cfg = ClientConfig::new("freefall-test/0.1");
    cfg.mode = Mode::Background;
    cfg.open = true;
    cfg.scope = CaptureScope::Private { display: 1, binding: APP, name: "FixtureApp".into() };
    let say = |brain: &mut freefall_client_core::transport::MemTransport, kind: &str, data: Value| {
        let env = json!({"type": kind, "id": "evt_b", "session": "s_1", "ts": 1.0, "data": data});
        brain.send_text(env.to_string()).unwrap();
    };
    say(&mut brain, "session.created", json!({"session": "s_1", "brain": "freefall/0.2"}));
    let mut c = Client::new(cfg, client_end, backends);
    c.start(Duration::from_secs(1)).unwrap();
    assert!(c.capture_once().unwrap());
    // A password field cannot be checked: frames are held.
    *h.secure_fail.borrow_mut() = Some("could not be checked".into());
    assert!(!c.capture_once().unwrap());
    assert!(c.frames_held().is_some());
    let cmd = json!({"cmd_id": "c1", "line": "open \"Notepad\"", "frame_seq": 1, "mode": "background",
                     "open_approved": "Notepad"});
    say(&mut brain, "computer.commands", json!({ "cmds": [cmd] }));
    c.pump(Duration::from_millis(50)).unwrap();
    let mut results = Vec::new();
    while let Some(m) = brain.recv(Duration::from_millis(5)).unwrap() {
        if let Incoming::Text(t) = m {
            let v: Value = serde_json::from_str(&t).unwrap();
            if v["type"] == "computer.command.results" {
                results.extend(v["data"]["results"].as_array().unwrap().clone());
            }
        }
    }
    assert_eq!(results.len(), 1, "{results:?}");
    assert_eq!(results[0]["error"], json!("stale_target"), "{results:?}");
    assert!(h.opened.borrow().is_empty(), "opened while frames were held");
}
