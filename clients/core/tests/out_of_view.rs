//! `ax.query` `out_of_view` and `reveal`: what is scrolled out of view is read
//! only when the brain asks, with the privacy rules of the element table, and
//! a reveal scrolls one such element into view in a few steps that Esc twice
//! and the person's own input stop. Fake backends: nothing on this machine is
//! read or scrolled.

use std::time::Duration;

use freefall_client_core::backend::{DesktopRoot, DesktopTree, OutOfView, Reveal};
use freefall_client_core::fakes::{self, FakeHandles};
use freefall_client_core::media;
use freefall_client_core::privacy::{AxNode, CaptureScope, MAX_OUT_OF_VIEW, TargetBinding};
use freefall_client_core::protocol::*;
use freefall_client_core::safety::{UserEvent, UserEventKind};
use freefall_client_core::session::{ITEM_WALK_MAX, ITEM_WALK_STEP, REVEAL_TRIES};
use freefall_client_core::transport::{Incoming, MemTransport, Transport, mem_pair};
use freefall_client_core::{Client, ClientConfig};
use serde_json::{Value, json};

const APP: TargetBinding = TargetBinding {
    pid: 4242,
    start_time: 1,
};
const OTHER: TargetBinding = TargetBinding { pid: 70, start_time: 7 };
const T: Duration = Duration::from_millis(200);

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
                let (_, _, seq, _) = media::decode(&b).unwrap();
                ("media".into(), json!({ "seq": seq }))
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

fn below(n: AxNode) -> OutOfView {
    OutOfView { node: n, side: "below" }
}

/// A Private-mode session on APP with one frame sent and drained.
fn session(mode: Mode) -> (Client<MemTransport>, Brain, FakeHandles) {
    let (client_end, brain_end) = mem_pair();
    let (backends, h) = fakes::backends(Some(APP));
    let mut cfg = ClientConfig::new("freefall-windows/0.4");
    cfg.mode = mode;
    cfg.drive_consent = true;
    cfg.scope = CaptureScope::Private {
        display: 1,
        binding: APP,
        name: "FixtureApp".into(),
    };
    let mut brain = Brain(brain_end);
    brain.say("session.created", json!({"session": "s_1", "brain": "freefall/0.2"}));
    let mut c = Client::new(cfg, client_end, backends);
    c.start(Duration::from_secs(1)).unwrap();
    brain.expect("session.create");
    c.set_sleeper(Box::new(|_| {}));
    h.tree
        .borrow_mut()
        .push(node("row", "Apple settings", APP, [20, 100, 300, 24]));
    assert!(c.capture_once().unwrap());
    while !brain.idle() {}
    (c, brain, h)
}

fn ask(c: &mut Client<MemTransport>, brain: &mut Brain, q: Value) -> Value {
    brain.say("ax.query", q);
    c.pump(T).unwrap();
    brain.expect("ax.result")
}

fn titles(v: &Value) -> Vec<String> {
    v.as_array()
        .unwrap()
        .iter()
        .map(|e| e["title"].as_str().unwrap_or("").to_string())
        .collect()
}

#[test]
fn nothing_out_of_view_is_read_or_sent_unless_the_brain_asks() {
    let (mut c, mut brain, h) = session(Mode::Background);
    h.out_of_view
        .borrow_mut()
        .push(below(node("row", "Zebra settings", APP, [20, 1400, 300, 24])));
    let res = ask(&mut c, &mut brain, json!({"query_id": "q1"}));
    assert_eq!(titles(&res["elements"]), ["Apple settings"]);
    assert!(res.get("out_of_view").is_none(), "{res}");
    assert!(res.get("revealed").is_none() && res.get("reveal_error").is_none());
    // Frames and their tables read as before too.
    assert!(c.capture_once().unwrap());
    while !brain.idle() {}
    assert_eq!(*h.noted_reads.borrow(), 0);
}

#[test]
fn out_of_view_lists_named_controls_of_the_target_only_nearest_first_and_capped() {
    let (mut c, mut brain, h) = session(Mode::Background);
    let mut pw = node("field", "Password", APP, [20, 1500, 200, 24]);
    pw.secure = true;
    let mut unnamed = node("row", "", APP, [20, 1550, 300, 24]);
    unnamed.title = None;
    let above = OutOfView {
        node: node("link", "Top of page", APP, [20, -300, 80, 20]),
        side: "above",
    };
    {
        let mut found = h.out_of_view.borrow_mut();
        found.extend([
            below(node("row", "Zebra settings", APP, [20, 1400, 300, 24])),
            below(pw),
            below(node("button", "Theirs", OTHER, [20, 1450, 80, 20])),
            below(unnamed),
            below(node("document", "Page", APP, [0, 1600, 900, 900])),
            below(node("text", "Footer", APP, [0, 1700, 900, 20])),
            above,
        ]);
        found.extend((0..100).map(|i| below(node("link", &format!("Entry {i}"), APP, [20, 2000 + 30 * i, 80, 20]))));
    }
    let res = ask(&mut c, &mut brain, json!({"query_id": "q1", "out_of_view": true}));
    assert_eq!(titles(&res["elements"]), ["Apple settings"], "what shows is as before");
    let hidden = res["out_of_view"].as_array().unwrap();
    assert_eq!(hidden.len(), MAX_OUT_OF_VIEW);
    assert_eq!(
        titles(&res["out_of_view"])[..4],
        ["Zebra settings", "Top of page", "Entry 0", "Entry 1"]
    );
    assert_eq!(hidden[0]["side"], json!("below"));
    assert_eq!(hidden[1]["side"], json!("above"));
    assert!(hidden.iter().all(|e| e.get("n").is_none() && e.get("value").is_none()));
    // Noted for this answer only.
    assert_eq!(*h.noted_reads.borrow(), 1);
    assert!(!*h.noting.borrow());
    assert!(c.capture_once().unwrap());
    while !brain.idle() {}
    assert_eq!(*h.noted_reads.borrow(), 1);
}

#[test]
fn a_reveal_scrolls_until_the_element_holds_still_in_view() {
    let (mut c, mut brain, h) = session(Mode::Background);
    let zebra = node("row", "Zebra settings", APP, [20, 1400, 300, 24]);
    h.out_of_view.borrow_mut().push(below(zebra));
    let at = [20, 420, 300, 24];
    h.reveal_steps.borrow_mut().extend([
        Ok(Reveal::Scrolled),
        Ok(Reveal::InView([20, 430, 300, 24])),
        Ok(Reveal::InView(at)),
        Ok(Reveal::InView(at)),
    ]);
    let want =
        json!({"role": "row", "title": "Zebra settings", "side": "below", "x": 20, "y": 1400, "w": 300, "h": 24});
    let res = ask(
        &mut c,
        &mut brain,
        json!({"query_id": "q1", "out_of_view": true, "reveal": want}),
    );
    assert_eq!(
        res["revealed"],
        json!({"role": "row", "title": "Zebra settings", "x": 20, "y": 420, "w": 300, "h": 24})
    );
    assert!(res.get("reveal_error").is_none());
    assert_eq!(h.reveal_asked.borrow().len(), 4);
    assert_eq!(h.reveal_asked.borrow()[0].title.as_deref(), Some("Zebra settings"));
    // The read for the reveal and the one for the answer after it.
    assert_eq!(*h.noted_reads.borrow(), 2);
}

#[test]
fn a_reveal_that_never_settles_or_finds_nothing_says_so_and_clicks_nothing() {
    let (mut c, mut brain, h) = session(Mode::Drive);
    h.out_of_view
        .borrow_mut()
        .push(below(node("row", "Zebra settings", APP, [20, 1400, 300, 24])));
    h.reveal_steps
        .borrow_mut()
        .extend((0..20).map(|_| Ok(Reveal::Scrolled)));
    let want =
        json!({"role": "row", "title": "Zebra settings", "side": "below", "x": 20, "y": 1400, "w": 300, "h": 24});
    let res = ask(&mut c, &mut brain, json!({"query_id": "q1", "reveal": want.clone()}));
    assert!(res.get("revealed").is_none());
    let why = res["reveal_error"].as_str().unwrap();
    assert!(
        why.contains(&format!("{REVEAL_TRIES} tries")) && why.contains("nothing was clicked"),
        "{why}"
    );
    assert_eq!(h.reveal_asked.borrow().len(), REVEAL_TRIES as usize);
    assert!(h.posted.borrow().is_empty(), "a reveal never posts input");
    // Nothing scrolls it at all.
    h.reveal_asked.borrow_mut().clear();
    h.reveal_steps.borrow_mut().clear();
    let res = ask(&mut c, &mut brain, json!({"query_id": "q2", "reveal": want.clone()}));
    assert!(res["reveal_error"].as_str().unwrap().contains("nothing scrolls it"));
    assert_eq!(h.reveal_asked.borrow().len(), 1);
    // Gone from the app.
    h.out_of_view.borrow_mut().clear();
    h.reveal_asked.borrow_mut().clear();
    let res = ask(&mut c, &mut brain, json!({"query_id": "q3", "reveal": want}));
    assert!(res["reveal_error"].as_str().unwrap().contains("no longer in the app"));
    assert!(h.reveal_asked.borrow().is_empty());
}

#[test]
fn a_reveal_of_one_that_shows_already_answers_where_it_is() {
    let (mut c, mut brain, h) = session(Mode::Background);
    let want =
        json!({"role": "row", "title": "Apple settings", "side": "above", "x": 20, "y": -200, "w": 300, "h": 24});
    let res = ask(&mut c, &mut brain, json!({"query_id": "q1", "reveal": want}));
    assert_eq!(res["revealed"]["y"], json!(100));
    assert!(h.reveal_asked.borrow().is_empty());
}

#[test]
fn a_reveal_never_scrolls_in_dry_run_or_guide_and_stops_for_the_user() {
    for mode in [Mode::DryRun, Mode::Guide] {
        let (mut c, mut brain, h) = session(mode);
        h.out_of_view
            .borrow_mut()
            .push(below(node("row", "Zebra settings", APP, [20, 1400, 300, 24])));
        let want =
            json!({"role": "row", "title": "Zebra settings", "side": "below", "x": 20, "y": 1400, "w": 300, "h": 24});
        let res = ask(&mut c, &mut brain, json!({"query_id": "q1", "reveal": want}));
        assert!(
            res["reveal_error"].as_str().unwrap().contains("never scrolls"),
            "{mode:?}"
        );
        assert!(h.reveal_asked.borrow().is_empty());
    }
    // Esc twice between two steps: no further step.
    let (mut c, mut brain, h) = session(Mode::Background);
    h.out_of_view
        .borrow_mut()
        .push(below(node("row", "Zebra settings", APP, [20, 1400, 300, 24])));
    h.reveal_steps
        .borrow_mut()
        .extend((0..20).map(|_| Ok(Reveal::Scrolled)));
    let esc = |t| UserEvent {
        kind: UserEventKind::KeyDown { escape: true },
        tag: 0,
        t,
    };
    let mut polls = vec![vec![], vec![], vec![esc(1.0), esc(1.2)]].into_iter();
    c.set_user_monitor(Box::new(move || polls.next().unwrap_or_default()));
    let want =
        json!({"role": "row", "title": "Zebra settings", "side": "below", "x": 20, "y": 1400, "w": 300, "h": 24});
    brain.say("ax.query", json!({"query_id": "q1", "reveal": want}));
    c.pump(T).unwrap();
    let (mut kinds, mut res) = (Vec::new(), Value::Null);
    while let Some(Incoming::Text(t)) = brain.0.recv(Duration::from_millis(20)).unwrap() {
        let v: Value = serde_json::from_str(&t).unwrap();
        let k = v["type"].as_str().unwrap().to_string();
        if k == "ax.result" {
            res = v["data"].clone();
        }
        kinds.push(k);
    }
    assert!(kinds.contains(&"computer.input.nack".to_string()), "{kinds:?} {res}");
    assert!(res["reveal_error"].as_str().unwrap().contains("stopped"), "{res}");
    assert_eq!(h.reveal_asked.borrow().len(), 2);
    assert!(c.stopped());
}

#[test]
fn on_the_whole_desktop_only_the_window_in_front_is_listed_out_of_view() {
    let front = TargetBinding { pid: 50, start_time: 5 };
    let shell = TargetBinding { pid: 60, start_time: 6 };
    let (client_end, brain_end) = mem_pair();
    let (backends, h) = fakes::backends(None);
    let mut window = node("window", "Settings", front, [100, 50, 800, 600]);
    window.children = vec![node("row", "Apple settings", front, [120, 100, 300, 24])];
    *h.desktop.borrow_mut() = Some(Ok(DesktopTree {
        roots: vec![
            DesktopRoot {
                owner: front,
                nodes: vec![window],
                front: true,
            },
            DesktopRoot {
                owner: shell,
                nodes: vec![node("button", "Start", shell, [600, 756, 40, 40])],
                front: false,
            },
        ],
        hidden: Vec::new(),
        front_refused: None,
        front_unread: None,
    }));
    h.out_of_view.borrow_mut().extend([
        below(node("row", "Zebra settings", front, [120, 1400, 300, 24])),
        below(node("button", "Pinned app", shell, [600, 900, 40, 40])),
    ]);
    let mut cfg = ClientConfig::new("freefall-windows/0.4");
    cfg.mode = Mode::Drive;
    cfg.drive_consent = true;
    cfg.follow_front = true;
    let mut brain = Brain(brain_end);
    brain.say("session.created", json!({"session": "s_1", "brain": "freefall/0.2"}));
    let mut c = Client::new(cfg, client_end, backends);
    c.start(Duration::from_secs(1)).unwrap();
    brain.expect("session.create");
    assert!(c.capture_once().unwrap());
    while !brain.idle() {}
    let res = ask(&mut c, &mut brain, json!({"query_id": "q1", "out_of_view": true}));
    assert_eq!(titles(&res["elements"]), ["Apple settings", "Start"]);
    assert_eq!(titles(&res["out_of_view"]), ["Zebra settings"]);
}

// ------------------------------------------------------------ find_item

fn files(n: usize) -> Vec<AxNode> {
    // A virtualized list: items made only when scrolled to have no place yet.
    (0..n)
        .map(|i| node("row", &format!("jm-file-{i:03}.txt"), APP, [0, 0, 0, 0]))
        .collect()
}

#[test]
fn nothing_is_looked_up_in_lists_unless_the_brain_asks_by_name() {
    let (mut c, mut brain, h) = session(Mode::Background);
    h.items.borrow_mut().extend(files(150));
    for q in [json!({"query_id": "q1"}), json!({"query_id": "q2", "out_of_view": true})] {
        let res = ask(&mut c, &mut brain, q);
        assert!(res.get("item_names").is_none() && res.get("revealed").is_none(), "{res}");
    }
    // An empty name is no question either.
    let res = ask(&mut c, &mut brain, json!({"query_id": "q3", "find_item": "  "}));
    assert!(res.get("reveal_error").is_none(), "{res}");
    assert!(h.items_asked.borrow().is_empty());
    assert_eq!(*h.item_steps.borrow(), 0);
}

#[test]
fn an_item_found_by_its_name_is_scrolled_into_view_and_answered_where_it_holds_still() {
    let (mut c, mut brain, h) = session(Mode::Drive);
    h.items.borrow_mut().extend(files(150));
    let at = [20, 420, 300, 24];
    h.reveal_steps
        .borrow_mut()
        .extend([Ok(Reveal::Scrolled), Ok(Reveal::InView(at)), Ok(Reveal::InView(at))]);
    let res = ask(
        &mut c,
        &mut brain,
        json!({"query_id": "q1", "out_of_view": true, "find_item": "jm-file-140.txt"}),
    );
    assert_eq!(
        res["revealed"],
        json!({"role": "row", "title": "jm-file-140.txt", "x": 20, "y": 420, "w": 300, "h": 24})
    );
    assert!(res.get("reveal_error").is_none() && res.get("item_names").is_none(), "{res}");
    assert_eq!(*h.items_asked.borrow(), ["jm-file-140.txt"]);
    assert_eq!(*h.item_steps.borrow(), 0, "an exact find walks nothing");
    assert_eq!(h.reveal_asked.borrow().len(), 3);
    assert_eq!(h.reveal_asked.borrow()[0].title.as_deref(), Some("jm-file-140.txt"));
    assert!(h.posted.borrow().is_empty(), "a find never posts input");
    // The answer is read after the scroll, with what is out of view.
    assert!(res["out_of_view"].is_array(), "{res}");
}

#[test]
fn an_item_that_cannot_be_shown_says_why_and_clicks_nothing() {
    let (mut c, mut brain, h) = session(Mode::Background);
    let mut pw = node("field", "jm-secret", APP, [0, 0, 0, 0]);
    pw.secure = true;
    h.items.borrow_mut().extend([pw, node("row", "jm-file-001.txt", APP, [0, 0, 0, 0])]);
    let res = ask(&mut c, &mut brain, json!({"query_id": "q1", "find_item": "jm-secret"}));
    assert!(res["reveal_error"].as_str().unwrap().contains("cannot be shown"), "{res}");
    assert!(res.get("item_names").is_none() && res.get("revealed").is_none());
    assert!(h.reveal_asked.borrow().is_empty());
    // Found, but nothing scrolls it: the reveal's own words.
    let res = ask(&mut c, &mut brain, json!({"query_id": "q2", "find_item": "jm-file-001.txt"}));
    let why = res["reveal_error"].as_str().unwrap();
    assert!(why.contains("nothing scrolls it") && why.contains("nothing was clicked"), "{why}");
    assert!(res.get("item_names").is_none(), "found: no names");
}

#[test]
fn an_item_no_list_has_answers_the_names_walked_in_list_order_capped() {
    let (mut c, mut brain, h) = session(Mode::Background);
    let mut pw = node("field", "Password", APP, [0, 0, 0, 0]);
    pw.secure = true;
    let mut unnamed = node("row", "", APP, [0, 0, 0, 0]);
    unnamed.title = None;
    {
        let mut items = h.items.borrow_mut();
        items.extend(files(3));
        items.extend([
            pw,
            unnamed,
            node("row", "Theirs", OTHER, [0, 0, 0, 0]),
            node("row", "jm-file-001.txt", APP, [0, 0, 0, 0]),
            node("row", &"x".repeat(300), APP, [0, 0, 0, 0]),
            node("row", "  jm-budget.xlsx ", APP, [0, 0, 0, 0]),
        ]);
    }
    let res = ask(&mut c, &mut brain, json!({"query_id": "q1", "find_item": "file 141"}));
    assert!(res["reveal_error"].as_str().unwrap().contains("no item named that"), "{res}");
    assert_eq!(
        res["item_names"],
        json!(["jm-file-000.txt", "jm-file-001.txt", "jm-file-002.txt", "jm-budget.xlsx"])
    );
    assert!(h.reveal_asked.borrow().is_empty());
    // A long list: no more than ITEM_WALK_MAX items are walked.
    h.items.borrow_mut().clear();
    h.items
        .borrow_mut()
        .extend((0..3 * ITEM_WALK_MAX).map(|i| node("row", &format!("item {i}"), APP, [0, 0, 0, 0])));
    *h.item_steps.borrow_mut() = 0;
    let res = ask(&mut c, &mut brain, json!({"query_id": "q2", "find_item": "item"}));
    let names = res["item_names"].as_array().unwrap();
    assert_eq!(names.len(), ITEM_WALK_MAX);
    assert_eq!(names.last().unwrap(), &json!(format!("item {}", ITEM_WALK_MAX - 1)));
    assert_eq!(*h.item_steps.borrow() as usize, ITEM_WALK_MAX / ITEM_WALK_STEP);
    // No list at all: an empty list of names, so the brain knows it looked.
    h.items.borrow_mut().clear();
    let res = ask(&mut c, &mut brain, json!({"query_id": "q3", "find_item": "jm-file-140.txt"}));
    assert_eq!(res["item_names"], json!([]));
}

#[test]
fn a_find_never_looks_in_dry_run_or_guide_and_stops_for_the_user() {
    for mode in [Mode::DryRun, Mode::Guide] {
        let (mut c, mut brain, h) = session(mode);
        h.items.borrow_mut().extend(files(150));
        let res = ask(&mut c, &mut brain, json!({"query_id": "q1", "find_item": "jm-file-140.txt"}));
        assert!(res["reveal_error"].as_str().unwrap().contains("never scrolls"), "{mode:?}");
        assert!(res.get("item_names").is_none());
        assert!(h.items_asked.borrow().is_empty());
    }
    // Esc twice during the walk: no further step, no names.
    let (mut c, mut brain, h) = session(Mode::Background);
    h.items
        .borrow_mut()
        .extend((0..1000).map(|i| node("row", &format!("item {i}"), APP, [0, 0, 0, 0])));
    let esc = |t| UserEvent {
        kind: UserEventKind::KeyDown { escape: true },
        tag: 0,
        t,
    };
    let mut polls = vec![vec![], vec![], vec![], vec![esc(1.0), esc(1.2)]].into_iter();
    c.set_user_monitor(Box::new(move || polls.next().unwrap_or_default()));
    brain.say("ax.query", json!({"query_id": "q1", "find_item": "jm-file-140.txt"}));
    c.pump(T).unwrap();
    let mut res = Value::Null;
    while let Some(Incoming::Text(t)) = brain.0.recv(Duration::from_millis(20)).unwrap() {
        let v: Value = serde_json::from_str(&t).unwrap();
        if v["type"] == "ax.result" {
            res = v["data"].clone();
        }
    }
    assert!(res["reveal_error"].as_str().unwrap().contains("stopped"), "{res}");
    assert!(res.get("item_names").is_none(), "{res}");
    assert_eq!(*h.item_steps.borrow(), 2);
    assert!(c.stopped());
}
