//! `open` (#18) in a whole session with the fake backends: only in
//! Background with `--open`, only the exact target the person approved, only
//! what the rules allow, never in Dry run or Guide, and the session stays
//! bound to the app the person shared.

use std::time::Duration;

use freefall_client_core::fakes::{self, FakeHandles};
use freefall_client_core::open::{KnownFolder, OpenTarget};
use freefall_client_core::privacy::{CaptureScope, TargetBinding};
use freefall_client_core::protocol::*;
use freefall_client_core::safety::{UserEvent, UserEventKind};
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
    fn results(&mut self) -> Vec<Value> {
        let mut out = Vec::new();
        while let Some(m) = self.0.recv(Duration::from_millis(5)).unwrap() {
            if let Incoming::Text(t) = m {
                let v: Value = serde_json::from_str(&t).unwrap();
                if v["type"] == "computer.command.results" {
                    out.extend(v["data"]["results"].as_array().unwrap().clone());
                }
            }
        }
        out
    }
}

fn session(mode: Mode, open: bool) -> (Client<MemTransport>, Brain, FakeHandles) {
    let (client_end, brain_end) = mem_pair();
    let (backends, handles) = fakes::backends(Some(APP));
    let mut cfg = ClientConfig::new("freefall-test/0.1");
    cfg.mode = mode;
    cfg.open = open;
    cfg.scope = CaptureScope::Private { display: 1, binding: APP, name: "FixtureApp".into() };
    let mut brain = Brain(brain_end);
    brain.say("session.created", json!({"session": "s_1", "brain": "freefall/0.2"}));
    let mut c = Client::new(cfg, client_end, backends);
    c.start(Duration::from_secs(1)).unwrap();
    assert!(c.capture_once().unwrap());
    brain.results();
    (c, brain, handles)
}

fn open(c: &mut Client<MemTransport>, brain: &mut Brain, mode: Mode, target: &str, approved: Option<&str>) -> Value {
    let mut cmd = json!({"cmd_id": "c1", "line": format!("open \"{target}\""), "frame_seq": 1, "mode": mode.as_str()});
    if let Some(a) = approved {
        cmd["open_approved"] = json!(a);
    }
    brain.say("computer.commands", json!({ "cmds": [cmd] }));
    c.pump(Duration::from_millis(50)).unwrap();
    let r = brain.results();
    assert_eq!(r.len(), 1, "{r:?}");
    r[0].clone()
}

#[test]
fn an_approved_target_opens_and_the_session_stays_on_its_app() {
    let (mut c, mut brain, h) = session(Mode::Background, true);
    for (target, kind) in [("Notepad", "app"), ("Downloads", "folder"), ("https://example.com/a", "link")] {
        let r = open(&mut c, &mut brain, Mode::Background, target, Some(target));
        assert_eq!(r["observed"], json!({"via": "shell", "open": kind}), "{target}");
    }
    assert_eq!(
        *h.opened.borrow(),
        [
            OpenTarget::App { name: "Notepad".into() },
            OpenTarget::Known { folder: KnownFolder::Downloads },
            OpenTarget::Link { url: "https://example.com/a".into() },
        ]
    );
    // Still bound to the shared app: frames and input go nowhere else.
    assert!(matches!(c.cfg.scope, CaptureScope::Private { binding: APP, .. }));
    assert!(h.posted.borrow().is_empty());
}

#[test]
fn nothing_opens_without_the_exact_approval() {
    let (mut c, mut brain, h) = session(Mode::Background, true);
    for approved in [None, Some("notepad"), Some("Notepad "), Some("Calculator")] {
        let r = open(&mut c, &mut brain, Mode::Background, "Notepad", approved);
        assert!(r["error"].as_str().unwrap().starts_with("open_not_approved:"), "{approved:?}: {r}");
    }
    assert!(h.opened.borrow().is_empty());
}

#[test]
fn the_rules_hold_even_when_approved() {
    let (mut c, mut brain, h) = session(Mode::Background, true);
    for target in ["cmd", "PowerShell", r"C:\Users\me\Downloads\setup.exe", r"\\server\share", "http://example.com",
                   "file:///C:/x", "mailto:a@example.com", "ms-settings:privacy"] {
        let r = open(&mut c, &mut brain, Mode::Background, &target.replace('\\', "\\\\"), Some(target));
        assert!(r["error"].as_str().unwrap().starts_with("open_refused:"), "{target}: {r}");
    }
    let r = open(&mut c, &mut brain, Mode::Background, "Missing", Some("Missing"));
    assert_eq!(r["error"], json!("open_not_found"));
    assert!(h.opened.borrow().is_empty());
}

#[test]
fn dry_run_and_guide_open_nothing() {
    let (mut c, mut brain, h) = session(Mode::DryRun, false);
    let r = open(&mut c, &mut brain, Mode::DryRun, "FixtureApp", None);
    assert_eq!(r["observed"]["via"], json!("dry-run"));
    let (mut c, mut brain, _) = session(Mode::DryRun, false);
    assert_eq!(open(&mut c, &mut brain, Mode::DryRun, "Notepad", Some("Notepad"))["error"], json!("off_target_app"));
    let (mut c, mut brain, h2) = session(Mode::Guide, false);
    let r = open(&mut c, &mut brain, Mode::Guide, "Notepad", Some("Notepad"));
    assert_eq!(r["ok"], json!(false));
    assert!(h.opened.borrow().is_empty() && h2.opened.borrow().is_empty());
}

#[test]
fn without_open_a_session_stays_on_its_one_app() {
    let (mut c, mut brain, h) = session(Mode::Background, false);
    let r = open(&mut c, &mut brain, Mode::Background, "Notepad", Some("Notepad"));
    assert_eq!(r["error"], json!("off_target_app"));
    let r = open(&mut c, &mut brain, Mode::Background, "FixtureApp", None);
    assert_eq!(r["observed"], json!({"via": "noop", "open": "app"}), "its own app: nothing to open");
    assert!(h.opened.borrow().is_empty());
}

#[test]
fn esc_twice_before_opening_opens_nothing() {
    let (mut c, mut brain, h) = session(Mode::Background, true);
    let esc = |t| UserEvent { kind: UserEventKind::KeyDown { escape: true }, tag: 0, t };
    // Nothing before the command, Esc twice just before it opens.
    let mut polls = vec![vec![], vec![esc(1.0), esc(1.2)]].into_iter();
    c.set_user_monitor(Box::new(move || polls.next().unwrap_or_default()));
    let r = open(&mut c, &mut brain, Mode::Background, "Notepad", Some("Notepad"));
    assert_eq!(r["ok"], json!(false));
    assert!(c.stopped());
    assert!(h.opened.borrow().is_empty());
}
