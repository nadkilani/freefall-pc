//! A screen or element re-read the OS fails for a moment, right before a
//! command acts, refuses that command as `stale_target` (the brain answers
//! with a fresh frame), posts nothing, and keeps the OS's own words in the
//! local log, out of what the model sees. A failed scheduled grab sends
//! nothing at all (session_fake.rs `a_failed_grab_skips_one_frame...`).

use std::time::Duration;

use freefall_client_core::fakes::{self, FakeHandles};
use freefall_client_core::privacy::{AxNode, CaptureScope, TargetBinding};
use freefall_client_core::protocol::*;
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
    fn drain(&mut self) -> Vec<Value> {
        let mut out = Vec::new();
        while let Some(m) = self.0.recv(Duration::from_millis(5)).unwrap() {
            if let Incoming::Text(t) = m {
                out.push(serde_json::from_str(&t).unwrap());
            }
        }
        out
    }
}

fn session() -> (Client<MemTransport>, Brain, FakeHandles, String) {
    let (client_end, brain_end) = mem_pair();
    let (backends, h) = fakes::backends(Some(APP));
    h.tree.borrow_mut().push(AxNode {
        role: "button".into(),
        title: Some("Send".into()),
        enabled: true,
        owner: Some(APP),
        rect: [200, 200, 80, 30],
        ..Default::default()
    });
    let mut cfg = ClientConfig::new("freefall-test/0.1");
    cfg.mode = Mode::Background;
    cfg.scope = CaptureScope::Private { display: 1, binding: APP, name: "FixtureApp".into() };
    let mut brain = Brain(brain_end);
    brain.say("session.created", json!({"session": "s_1", "brain": "freefall/0.2"}));
    let mut c = Client::new(cfg, client_end, backends);
    c.start(Duration::from_secs(1)).unwrap();
    assert!(c.capture_once().unwrap());
    let table = brain
        .drain()
        .into_iter()
        .find(|v| v["type"] == "ax.elements")
        .map(|v| v["data"]["table"].as_str().unwrap().to_string())
        .unwrap();
    (c, brain, h, table)
}

fn run(c: &mut Client<MemTransport>, brain: &mut Brain, cmd: Value) -> Vec<Value> {
    brain.say("computer.commands", json!({ "cmds": [cmd] }));
    c.pump(Duration::from_millis(50)).unwrap();
    brain.drain()
}

fn only_result(sent: &[Value]) -> Value {
    let results: Vec<&Value> = sent.iter().filter(|v| v["type"] == "computer.command.results").collect();
    assert_eq!(results.len(), 1, "{sent:?}");
    results[0]["data"]["results"][0].clone()
}

#[test]
fn an_element_line_whose_re_read_fails_is_stale_and_posts_nothing() {
    let (mut c, mut brain, h, table) = session();
    *h.fail_trees.borrow_mut() = 1;
    let sent = run(
        &mut c,
        &mut brain,
        json!({"cmd_id": "c1", "line": "press #1", "frame_seq": 1, "mode": "background",
               "element": {"table": table, "n": 1}}),
    );
    let r = only_result(&sent);
    assert_eq!(r["error"], json!("stale_target"), "{r}");
    assert!(h.acted.borrow().is_empty() && h.posted.borrow().is_empty());
    let wire = serde_json::to_string(&sent).unwrap();
    assert!(!wire.contains("0x8004") && !wire.contains("Users"), "the OS's words stay local: {wire}");
    assert!(c.log.iter().any(|l| l.starts_with("re-read failed (table): UIA")), "{:?}", c.log);

    // The read works again: the same line acts.
    let r = only_result(&run(
        &mut c,
        &mut brain,
        json!({"cmd_id": "c2", "line": "press #1", "frame_seq": 1, "mode": "background",
               "element": {"table": table, "n": 1}}),
    ));
    assert_eq!(r["ok"], json!(true), "{r}");
}

#[test]
fn a_reviewed_step_whose_screen_re_read_fails_is_stale_and_posts_nothing() {
    for (grab, tree) in [(1, 0), (0, 1)] {
        let (mut c, mut brain, h, _) = session();
        *h.fail_grabs.borrow_mut() = grab;
        *h.fail_trees.borrow_mut() = tree;
        let sent = run(
            &mut c,
            &mut brain,
            json!({"cmd_id": "c1", "line": "click 10 10", "frame_seq": 1, "mode": "background", "reviewed_seq": 1}),
        );
        let r = only_result(&sent);
        assert_eq!(r["error"], json!("stale_target"), "grab {grab}, tree {tree}: {r}");
        assert!(h.posted.borrow().is_empty());
        assert!(!serde_json::to_string(&sent).unwrap().contains("fake"), "no OS text on the wire");
        assert!(c.log.iter().any(|l| l.starts_with("re-read failed")), "{:?}", c.log);
    }
}
