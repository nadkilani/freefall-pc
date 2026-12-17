//! The Windows client presses the key the brain's gate checked, whichever OS
//! the brain runs on, or refuses the line.
//!
//! `clients/core/tests/fixtures/brain_keys.txt` is written by
//! `tests/test_client_line_roundtrip.py` (repository root), which also checks
//! it is current: for each key name, the Windows virtual key the brain reads
//! on a Windows host and on a Mac or Linux host (src/freefall/act/keys.py,
//! act/windows.py). `delete` is the one name they read differently: Delete
//! on Windows, Backspace elsewhere. The client must press the key both read,
//! and refuse with a recoverable `ambiguous_key` where they differ, so it
//! never presses a key the gate did not see.

use freefall_client_core::lines::{Line, parse};
use freefall_windows::keys::{AMBIGUOUS_DELETE, Vk, virtual_key};

fn fixture() -> Vec<(String, u16, u16)> {
    let p = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../core/tests/fixtures/brain_keys.txt");
    std::fs::read_to_string(p)
        .unwrap()
        .lines()
        .filter(|l| !l.starts_with('#') && !l.is_empty())
        .map(|l| {
            let cols: Vec<&str> = l.split('\t').collect();
            let hex = |s: &str| u16::from_str_radix(s.trim_start_matches("0x"), 16).unwrap();
            (cols[0].to_string(), hex(cols[1]), hex(cols[2]))
        })
        .collect()
}

#[test]
fn every_key_name_is_pressed_as_the_gate_read_it_on_any_brain_host_or_refused() {
    let cases = fixture();
    assert!(cases.len() >= 8);
    let mut ambiguous = vec![];
    for (name, on_windows, elsewhere) in &cases {
        let Ok(Line::Press { keys }) = parse(&format!("press {name}")) else {
            panic!("press {name} did not parse");
        };
        let got = virtual_key(&keys[0]);
        if on_windows == elsewhere {
            assert_eq!(got, Ok(Vk::Code(*on_windows)), "press {name}");
        } else {
            assert_eq!(got, Err(AMBIGUOUS_DELETE.to_string()), "press {name}");
            ambiguous.push(name.to_ascii_lowercase());
        }
    }
    // The case this guards: a Windows brain reads `delete` as forward Delete.
    assert!(ambiguous.contains(&"delete".to_string()));
    assert!(AMBIGUOUS_DELETE.starts_with("ambiguous_key:"));
}

#[test]
fn the_names_the_planner_is_told_to_use_press_one_key_everywhere() {
    // src/freefall/brain/prompt.py: "press del removes the next character,
    // press backspace the previous one".
    assert_eq!(virtual_key("backspace"), Ok(Vk::Code(0x08)));
    let Ok(Line::Press { keys }) = parse("press del") else { panic!() };
    assert_eq!(virtual_key(&keys[0]), Ok(Vk::Code(0x2E)));
    let Ok(Line::Press { keys }) = parse("press shift+delete") else { panic!() };
    assert!(virtual_key(&keys[1]).unwrap_err().starts_with("ambiguous_key"));
}
