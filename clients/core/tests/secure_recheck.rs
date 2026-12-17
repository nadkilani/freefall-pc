//! The password-field check after a grab must see the screen after the grab
//! (#17). The Windows backend reuses a password scan for 500 ms (win/ax.rs
//! `secure`), so a check answered from that reuse would compare the scan
//! made before the grab with itself, and a field that appeared or moved
//! while the frame was captured would go out unmasked.

use std::cell::RefCell;
use std::rc::Rc;

use freefall_client_core::backend::{Accessibility, AxAction, Capture, Frame};
use freefall_client_core::fakes::{self, FakeCapture};
use freefall_client_core::privacy::{AxNode, CapturePlan, TargetBinding, WindowInfo};
use freefall_client_core::protocol::{AxElement, DisplayInfo};
use freefall_client_core::transport::mem_pair;
use freefall_client_core::{Client, ClientConfig};

const FIELD: [f64; 4] = [140.0, 160.0, 200.0, 24.0];

/// Password fields as the OS has them now.
type Live = Rc<RefCell<Vec<[f64; 4]>>>;

/// Like WinAx: a scan is reused (here: always) until a fresh one is asked for.
struct ReusingAx {
    live: Live,
    scan: Option<Vec<[f64; 4]>>,
}

impl Accessibility for ReusingAx {
    fn tree(&mut self, _: TargetBinding, _: [f64; 4], _: [u32; 2]) -> Result<Vec<AxNode>, String> {
        Ok(Vec::new())
    }
    fn act(&mut self, _: TargetBinding, _: &AxElement, _: &AxAction) -> Result<&'static str, String> {
        Err("no".into())
    }
    fn secure_fields(&mut self, _: Option<TargetBinding>) -> Result<Vec<[f64; 4]>, String> {
        Ok(self.scan.get_or_insert_with(|| self.live.borrow().clone()).clone())
    }
    fn secure_fields_fresh(&mut self, target: Option<TargetBinding>) -> Result<Vec<[f64; 4]>, String> {
        self.scan = None;
        self.secure_fields(target)
    }
}

/// A password field appears while the frame is captured.
struct AppearingField {
    inner: FakeCapture,
    live: Live,
    masks: Rc<RefCell<Vec<Vec<[f64; 4]>>>>,
}

impl Capture for AppearingField {
    fn displays(&self) -> Vec<DisplayInfo> {
        self.inner.displays()
    }
    fn display_bounds(&self, display: u32) -> Option<[f64; 4]> {
        self.inner.display_bounds(display)
    }
    fn windows(&self) -> Vec<WindowInfo> {
        self.inner.windows()
    }
    fn grab(&mut self, display: u32, plan: &CapturePlan) -> Result<Frame, String> {
        self.masks.borrow_mut().push(plan.mask.clone());
        let mut live = self.live.borrow_mut();
        if !live.contains(&FIELD) {
            live.push(FIELD);
        }
        drop(live);
        self.inner.grab(display, plan)
    }
}

#[test]
fn a_password_field_that_appears_during_the_grab_drops_the_frame_despite_a_reused_scan() {
    let (transport, _brain) = mem_pair();
    let (mut b, _h) = fakes::backends(None);
    let live: Live = Rc::default();
    let masks = Rc::default();
    b.ax = Box::new(ReusingAx {
        live: live.clone(),
        scan: None,
    });
    b.capture = Box::new(AppearingField {
        inner: FakeCapture::new(),
        live: live.clone(),
        masks: Rc::clone(&masks),
    });
    let mut c = Client::new(ClientConfig::new("freefall-test/0.1"), transport, b);
    // Planned with no field (none showed yet); the field is there by the end of the grab.
    assert!(!c.capture_once().unwrap(), "a frame grabbed unmasked over a new password field went out");
    assert_eq!(*masks.borrow(), vec![Vec::<[f64; 4]>::new()]);
    assert!(c.log.iter().any(|l| l.contains("a password field")), "{:?}", c.log);
    // The next capture plans with the field and sends it masked.
    assert!(c.capture_once().unwrap());
    assert_eq!(masks.borrow()[1], vec![FIELD]);
}
