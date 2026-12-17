//! Lines the Python brain accepts and sends parse here to the same action.
//!
//! `fixtures/brain_lines.json` is written by `tests/test_client_line_roundtrip.py`
//! (repository root), which also checks it is current: each entry is a line
//! as the brain sends it in `computer.commands` and what the brain read in
//! it. A line the brain checked and the client refuses, or reads with other
//! coordinates, text or a different number of keys, fails here.

use freefall_client_core::lines::{Button, Line, parse};
use serde_json::Value;

fn fixture() -> Vec<Value> {
    let p = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/brain_lines.json");
    serde_json::from_str(&std::fs::read_to_string(p).unwrap()).unwrap()
}

fn ints(v: &Value) -> Vec<i64> {
    v.as_array().unwrap().iter().map(|x| x.as_i64().unwrap()).collect()
}

#[test]
fn every_line_the_brain_sends_parses_to_the_same_action() {
    let cases = fixture();
    assert!(cases.len() > 40);
    let mut diffs = vec![];
    for c in &cases {
        let line = c["line"].as_str().unwrap();
        let verb = c["verb"].as_str().unwrap();
        let got = match parse(line) {
            Ok(l) => l,
            Err(e) => {
                diffs.push(format!("{line:?}: refused ({e})"));
                continue;
            }
        };
        let ok = match (&got, verb) {
            (Line::Move { x, y }, "move") | (Line::Double { x, y }, "double") => ints(&c["xy"]) == [*x, *y],
            (Line::Click { x, y, button, count }, "click") => {
                let b = match button {
                    Button::Left => "left",
                    Button::Right => "right",
                    Button::Middle => "middle",
                };
                ints(&c["xy"]) == [*x, *y] && c["button"] == b && c["count"] == *count
            }
            (Line::Drag { x1, y1, x2, y2 }, "drag") => ints(&c["xy"]) == [*x1, *y1, *x2, *y2],
            (Line::Scroll { x, y, dx, dy }, "scroll") => ints(&c["xy"]) == [*x, *y, *dx, *dy],
            (Line::Type { text }, "type") | (Line::Open { target: text }, "open") => c["text"] == *text,
            (Line::Press { keys }, "press") => c["keys"] == keys.len(),
            (Line::Hold { .. }, "hold") | (Line::Release { .. }, "release") => true,
            (Line::Wait { ms }, "wait") => c["ms"] == *ms,
            (Line::NoInput { verb: v }, _) => v == verb,
            _ => false,
        };
        if !ok {
            diffs.push(format!("{line:?}: client {got:?}, brain {c}"));
        }
    }
    assert!(diffs.is_empty(), "{}", diffs.join("\n"));
}
