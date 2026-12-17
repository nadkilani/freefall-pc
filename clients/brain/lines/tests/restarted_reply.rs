//! A reply that starts over after its commands runs once (Python
//! `LineParser.cut_why`, tests/test_commands.py).

use freefall_lines::{LineParser, Parsed};

fn run(text: &str) -> (Vec<String>, LineParser) {
    let mut p = LineParser::new(Some(1280), Some(831), "pixels", None, false).unwrap();
    let mut out = p.feed(text);
    out.extend(p.flush());
    let ran = out
        .into_iter()
        .filter_map(|x| match x {
            Parsed::Command(c) => Some(c.raw),
            Parsed::Rejected(_) => None,
        })
        .collect();
    (ran, p)
}

#[test]
fn a_reply_that_starts_over_runs_once() {
    let plan = "click 10 20\ntype \"hello\"\n";
    let (ran, p) = run(&format!("{plan}```\nWait, no code fences. Correcting:\n{plan}```\n"));
    assert_eq!(ran, ["click 10 20", "type \"hello\""]);
    assert_eq!(p.cut_why, "a code fence after the commands");
    let (ran, p) = run(&format!("{plan}Let me do that again.\n{plan}"));
    assert_eq!(ran, ["click 10 20", "type \"hello\""]);
    assert_eq!(p.cut_why, "the plan written a second time");
    assert_eq!(p.cut[0], "click 10 20");
}

#[test]
fn ordinary_replies_are_not_cut() {
    for text in [
        "```\nclick 10 20\ntype \"hello\"\n```\n",
        "```text\nclick 10 20\n```\n",
        "press down\npress down\npress return\n",
        "I will open it.\nclick 10 20\nNow type.\ntype \"x\"\n",
    ] {
        let (ran, p) = run(text);
        assert!(p.cut_why.is_empty() && !ran.is_empty(), "{text}");
    }
}
