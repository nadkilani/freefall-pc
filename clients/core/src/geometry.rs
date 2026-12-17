//! Where the shared app is, and which rectangles a frame must black out,
//! pure (#17, #31). Every rect is `[x, y, w, h]` in global points, which on
//! Windows are physical pixels: one space for every monitor, whatever its
//! scaling, so a rect needs no conversion when the app changes monitor.

use crate::privacy::{TargetBinding, WindowInfo};
use crate::protocol::DisplayInfo;

/// A window counts as split across displays when a second display shows at
/// least this share of it. Less is a sliver over the edge (a shadow, a
/// window dragged a little too far) that the frame of its main display can
/// leave out without the planner missing anything it acts on.
pub const SPLIT_SHARE: f64 = 0.1;

/// Where the bound app instance is shown now.
#[derive(Debug, Clone, PartialEq)]
pub enum Placement {
    /// Its top window is (almost) all on this display.
    On(u32),
    /// Its top window is split across these displays (largest part first):
    /// no single display's frame shows it, and a click mapped through one of
    /// them could be meant for the other.
    Split(Vec<u32>),
    /// No window of it is on any display (minimized, closed, cloaked).
    Hidden,
}

pub fn intersect(a: [f64; 4], b: [f64; 4]) -> Option<[f64; 4]> {
    let x1 = a[0].max(b[0]);
    let y1 = a[1].max(b[1]);
    let x2 = (a[0] + a[2]).min(b[0] + b[2]);
    let y2 = (a[1] + a[3]).min(b[1] + b[3]);
    (x2 > x1 && y2 > y1).then_some([x1, y1, x2 - x1, y2 - y1])
}

/// A rect that can be blacked out: finite, with an area.
pub fn maskable(r: &[f64; 4]) -> bool {
    r.iter().all(|v| v.is_finite()) && r[2] > 0.0 && r[3] > 0.0
}

/// The display of the bound instance's topmost on-screen window (Windows
/// lists windows topmost first), as `privacy::private_display` picks it at
/// startup, and whether that window is split. Displays come primary first;
/// on equal parts the earlier one wins. A window in a gap between displays
/// is skipped, as at startup.
pub fn placement(binding: TargetBinding, displays: &[DisplayInfo], windows: &[WindowInfo]) -> Placement {
    for window in windows.iter().filter(|w| w.owner == binding && w.on_screen) {
        let mut parts: Vec<(u32, f64)> = displays
            .iter()
            .filter_map(|d| {
                let [x, y] = d.origin;
                intersect(window.rect, [x, y, d.width_pt, d.height_pt]).map(|[_, _, w, h]| (d.id, w * h))
            })
            .collect();
        let total: f64 = parts.iter().map(|(_, a)| a).sum();
        if parts.is_empty() || total <= 0.0 {
            continue;
        }
        // Stable: equal parts keep the display order (primary first).
        parts.sort_by(|a, b| b.1.total_cmp(&a.1));
        let shown: Vec<u32> = parts
            .iter()
            .filter(|(_, a)| a / total >= SPLIT_SHARE)
            .map(|(id, _)| *id)
            .collect();
        return if shown.len() > 1 {
            Placement::Split(shown)
        } else {
            Placement::On(parts[0].0)
        };
    }
    Placement::Hidden
}

/// What the session tells the brain (and the person, after 2 s) while the
/// app is split: plain words, no window title.
pub fn split_reason(displays: &[u32]) -> String {
    let list: Vec<String> = displays.iter().map(|d| d.to_string()).collect();
    format!(
        "frame held: the shared app is split across displays {}; move it onto one display",
        list.join(" and ")
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    const APP: TargetBinding = TargetBinding {
        pid: 42,
        start_time: 1000,
    };
    const OTHER: TargetBinding = TargetBinding { pid: 7, start_time: 5 };

    fn display(id: u32, origin: [f64; 2], w: f64, h: f64) -> DisplayInfo {
        DisplayInfo {
            id,
            origin,
            width_pt: w,
            height_pt: h,
            scale: 1.0,
        }
    }

    fn win(owner: TargetBinding, rect: [f64; 4]) -> WindowInfo {
        WindowInfo {
            owner,
            rect,
            on_screen: true,
        }
    }

    /// Display 1: 1920x1080 at 100%. Display 2: 2560x1440 physical (a 150%
    /// monitor of 1707x960 logical) to the left, at a negative origin, its
    /// top 200 px above display 1's.
    fn desk() -> Vec<DisplayInfo> {
        vec![
            display(1, [0.0, 0.0], 1920.0, 1080.0),
            display(2, [-2560.0, -200.0], 2560.0, 1440.0),
        ]
    }

    #[test]
    fn the_app_is_followed_to_the_display_that_shows_its_top_window() {
        let d = desk();
        assert_eq!(placement(APP, &d, &[win(APP, [100.0, 100.0, 800.0, 600.0])]), Placement::On(1));
        // Moved onto the negative-origin display.
        assert_eq!(
            placement(APP, &d, &[win(APP, [-2000.0, 0.0, 1200.0, 900.0])]),
            Placement::On(2)
        );
        // Another app's window in front changes nothing; only the bound instance counts.
        let windows = [
            win(OTHER, [100.0, 100.0, 800.0, 600.0]),
            win(APP, [-2000.0, 0.0, 1200.0, 900.0]),
        ];
        assert_eq!(placement(APP, &d, &windows), Placement::On(2));
        // The top window decides, as at startup.
        let windows = [
            win(APP, [100.0, 100.0, 300.0, 200.0]),
            win(APP, [-2000.0, 0.0, 1200.0, 900.0]),
        ];
        assert_eq!(placement(APP, &d, &windows), Placement::On(1));
    }

    #[test]
    fn a_sliver_over_the_edge_is_not_a_split_but_a_real_split_is() {
        let d = desk();
        // 40 px of 1200 over the edge into display 2: 3 %.
        assert_eq!(
            placement(APP, &d, &[win(APP, [-40.0, 100.0, 1200.0, 600.0])]),
            Placement::On(1)
        );
        // Half on each.
        assert_eq!(
            placement(APP, &d, &[win(APP, [-600.0, 100.0, 1000.0, 600.0])]),
            Placement::Split(vec![2, 1])
        );
        // Just at the share: split.
        assert_eq!(
            placement(APP, &d, &[win(APP, [-100.0, 100.0, 1000.0, 600.0])]),
            Placement::Split(vec![1, 2])
        );
        assert!(split_reason(&[2, 1]).contains("displays 2 and 1"));
    }

    #[test]
    fn a_hidden_app_or_one_in_a_gap_has_no_display() {
        let d = desk();
        assert_eq!(placement(APP, &d, &[]), Placement::Hidden);
        let mut minimized = win(APP, [100.0, 100.0, 300.0, 200.0]);
        minimized.on_screen = false;
        assert_eq!(placement(APP, &d, &[minimized]), Placement::Hidden);
        // Below display 1 and right of display 2's bottom edge: on no display.
        assert_eq!(
            placement(APP, &d, &[win(APP, [100.0, 1500.0, 300.0, 200.0])]),
            Placement::Hidden
        );
        // Unplugged: the window is where display 2 was and display 2 is gone.
        assert_eq!(
            placement(APP, &d[..1], &[win(APP, [-2000.0, 0.0, 1200.0, 900.0])]),
            Placement::Hidden
        );
    }

    #[test]
    fn equal_parts_keep_the_primary_display() {
        let d = vec![
            display(1, [0.0, 0.0], 1000.0, 1000.0),
            display(2, [1000.0, 0.0], 1000.0, 1000.0),
        ];
        assert_eq!(
            placement(APP, &d, &[win(APP, [500.0, 0.0, 1000.0, 500.0])]),
            Placement::Split(vec![1, 2])
        );
    }

    #[test]
    fn only_finite_rects_with_an_area_can_be_masked() {
        assert!(maskable(&[0.0, 0.0, 1.0, 1.0]));
        assert!(maskable(&[-3000.0, -10.0, 20.0, 5.0]));
        for bad in [
            [0.0, 0.0, 0.0, 1.0],
            [0.0, 0.0, 1.0, -1.0],
            [f64::NAN, 0.0, 1.0, 1.0],
            [0.0, f64::INFINITY, 1.0, 1.0],
        ] {
            assert!(!maskable(&bad), "{bad:?}");
        }
    }
}
