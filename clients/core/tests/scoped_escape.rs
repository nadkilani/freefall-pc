//! Background (#2): the scoped monitor passes on an Esc pressed in any app,
//! so Esc twice is always heard. One Esc in another app is the person
//! working there, not a takeover of the bound app: the task goes on.

use freefall_client_core::fakes;
use freefall_client_core::privacy::{CaptureScope, TargetBinding};
use freefall_client_core::protocol::Mode;
use freefall_client_core::safety::{Decision, OUTSIDE_SCOPE_TAG, UserEvent, UserEventKind};
use freefall_client_core::transport::mem_pair;
use freefall_client_core::{Client, ClientConfig};

const APP: TargetBinding = TargetBinding { pid: 4242, start_time: 1 };

#[test]
fn one_escape_in_another_app_does_not_pause_a_background_task() {
    let (transport, _brain) = mem_pair();
    let (b, _h) = fakes::backends(Some(APP));
    let mut cfg = ClientConfig::new("freefall-windows/0.4");
    cfg.mode = Mode::Background;
    cfg.scope = CaptureScope::Private { display: 1, binding: APP, name: "FixtureApp".into() };
    let mut c = Client::new(cfg, transport, b);
    c.scoped_takeover();
    let esc = |tag, t| UserEvent { kind: UserEventKind::KeyDown { escape: true }, tag, t };
    assert_eq!(c.on_user_event(esc(OUTSIDE_SCOPE_TAG, 1.0)).unwrap(), Decision::Ignore);
    assert!(!c.stopped(), "one Esc in another app ended the task");
    // Esc twice, wherever it is pressed, stops everything.
    assert_eq!(c.on_user_event(esc(OUTSIDE_SCOPE_TAG, 1.3)).unwrap(), Decision::KillAll);
    assert!(c.stopped());
}
