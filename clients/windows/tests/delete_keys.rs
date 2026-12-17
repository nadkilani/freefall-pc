//! Backspace and Delete: the Windows client presses the key the brain's
//! gate checked, whatever OS the brain runs on.
//!
//! `fixtures/delete_keys.tsv` is written by
//! `tests/test_delete_key_agreement.py` (repository root), which also checks
//! it is current: for each brain OS and spelling (`press delete`,
//! `press shift+del`, `hold backspace`, ...), the line the brain sends and
//! the keys its gate checked, in the brain's names ("delete" is Backspace,
//! "forwarddelete" is Delete). Each line is parsed here with the client's
//! own parser and key table. Shift+Delete deletes files without the Recycle
//! Bin, so the gate asks for it: the client must press it only when the gate
//! saw it.

use freefall_client_core::lines::{Line, parse};
use freefall_windows::keys::{Vk, virtual_key};

/// The virtual key for a key name as the brain's gate reads it.
fn gate_vk(name: &str) -> u16 {
    match name {
        "delete" => 0x08, // the brain's internal name for Backspace
        "forwarddelete" => 0x2E,
        "shift" => 0xA0,
        "control" => 0xA2,
        "option" => 0xA4,
        other => panic!("no expected key for gate name {other:?}"),
    }
}

fn client_vk(name: &str) -> u16 {
    match virtual_key(name) {
        Ok(Vk::Code(vk)) => vk,
        other => panic!("client key {name:?}: {other:?}"),
    }
}

#[test]
fn the_client_presses_the_keys_the_gate_checked() {
    let path = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/delete_keys.tsv");
    let text = std::fs::read_to_string(path).unwrap();
    let mut diffs = vec![];
    let mut rows = 0;
    for row in text.lines().filter(|l| !l.starts_with('#') && !l.is_empty()) {
        let cols: Vec<&str> = row.split('\t').collect();
        let [host, written, sent, gate] = cols[..] else {
            panic!("bad row {row:?}");
        };
        rows += 1;
        let keys = match parse(sent) {
            Ok(Line::Press { keys }) => keys,
            Ok(Line::Hold { key }) | Ok(Line::Release { key }) => vec![key],
            other => {
                diffs.push(format!("{host} {written:?} -> {sent:?}: {other:?}"));
                continue;
            }
        };
        let got: Vec<u16> = keys.iter().map(|k| client_vk(k)).collect();
        let want: Vec<u16> = gate.split(',').map(gate_vk).collect();
        if got != want {
            diffs.push(format!(
                "{host} brain, {written:?} sent as {sent:?}: gate checked {want:02x?}, client presses {got:02x?}"
            ));
        }
    }
    assert!(rows >= 60, "{rows} rows");
    assert!(diffs.is_empty(), "{}", diffs.join("\n"));
}
