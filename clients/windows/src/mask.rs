//! What a Windows frame blacks out before it is encoded (#17), pure: which
//! pixels, for which password fields and which excluded apps' windows, at
//! which monitor scale, and when a frame is held instead. `win::ax` reads the
//! fields with UI Automation and `win::capture` paints these boxes on the
//! full-size image, before it is downscaled and encoded: no unmasked pixel of
//! a field ever reaches the JPEG encoder, a dump or the brain.
//!
//! Coordinates: fields and windows are global physical pixels (the process
//! is per-monitor DPI aware), the same space as the capture region, so a
//! field maps to the image by subtracting the region's origin, at any scaling.

use crate::frame::{Bgra, MAX_EDGE};
use crate::winlist::{self, RawWindow};

/// The margin around a field, in device independent pixels: 4 px at 100%,
/// 8 at 200%. It covers a focus ring, a reveal button's edge and rounding.
pub const MARGIN_DIP: f64 = 4.0;
/// A monitor scale that cannot be read counts as this: a wider margin.
pub const UNKNOWN_SCALE: f64 = 2.0;
/// Password fields one scan may find (more holds the frame), and how long a scan of the same windows,
/// at the same place, with the same focus, is reused. Like the macOS client.
pub const SECURE_SCAN_LIMIT: usize = 32;
pub const SECURE_SCAN_TTL_MS: u64 = 500;

/// Why a frame is held (not sent). The brain and, after 2 s, the person see these.
pub const HOLD_UNKNOWN: &str = "frame held: the focused element may be a password field and could not be checked";
pub const HOLD_NO_BOUNDS: &str = "frame held: the focused password field has no bounds";
pub const HOLD_SCAN_FAILED: &str = "frame held: a window could not be checked for password fields";
pub const HOLD_TOO_MANY: &str = "frame held: more password fields are showing than Jump Master can hide";

/// The size `frame::fit` gives an image of `w` x `h`: what is encoded.
pub fn fitted_size(w: u32, h: u32, max_edge: u32) -> (u32, u32) {
    let edge = max_edge.max(1);
    if h <= w.max(edge) || w == 0 {
        if w <= edge {
            return (w, h);
        }
        return (edge, ((h as u64 * edge as u64) / w as u64).max(1) as u32);
    }
    (((w as u64 * edge as u64) / h as u64).max(1) as u32, edge)
}

fn sane_scale(scale: f64) -> f64 {
    if scale.is_finite() && scale > 0.0 {
        scale.clamp(1.0, 5.0)
    } else {
        UNKNOWN_SCALE
    }
}

/// The pixel boxes `[x, y, w, h]` to paint black in an image of `size`
/// whose top-left pixel shows the top-left of `region`. Each field grows by
/// the margin at the monitor's `scale`, plus one source block of the
/// downscale to the encoded size, so that no encoded pixel that shows any
/// part of a field also averages in a pixel from outside the mask. Whole
/// pixels, rounded outward, clipped to the image; a field wholly outside
/// it adds nothing.
pub fn boxes(fields: &[[f64; 4]], region: [f64; 4], size: [u32; 2], scale: f64) -> Vec<[u32; 4]> {
    let (ow, oh) = fitted_size(size[0], size[1], MAX_EDGE);
    let block = (size[0] as f64 / ow.max(1) as f64)
        .ceil()
        .max((size[1] as f64 / oh.max(1) as f64).ceil());
    let pad = (MARGIN_DIP * sane_scale(scale)).ceil() + block;
    let (w, h) = (size[0] as f64, size[1] as f64);
    fields
        .iter()
        .filter(|f| f.iter().all(|v| v.is_finite()) && f[2] > 0.0 && f[3] > 0.0)
        .filter_map(|f| {
            let x0 = (f[0] - region[0] - pad).floor().max(0.0);
            let y0 = (f[1] - region[1] - pad).floor().max(0.0);
            let x1 = (f[0] - region[0] + f[2] + pad).ceil().min(w);
            let y1 = (f[1] - region[1] + f[3] + pad).ceil().min(h);
            (x1 > x0 && y1 > y0).then_some([x0 as u32, y0 as u32, (x1 - x0) as u32, (y1 - y0) as u32])
        })
        .collect()
}

/// Paint `boxes` opaque black: not a blur, nothing of the field is left.
pub fn paint(img: &mut Bgra, boxes: &[[u32; 4]]) {
    let width = img.width as usize;
    for &[x, y, w, h] in boxes {
        let (x, w) = (x as usize, (w as usize).min(width.saturating_sub(x as usize)));
        for row in y..(y + h).min(img.height) {
            let start = (row as usize * width + x) * 4;
            for px in img.data[start..start + w * 4].chunks_exact_mut(4) {
                px.copy_from_slice(&[0, 0, 0, 255]);
            }
        }
    }
}

/// Mask `img` (showing `region`) for `fields` at the monitor's `scale`.
pub fn apply(img: &mut Bgra, region: [f64; 4], fields: &[[f64; 4]], scale: f64) {
    let found = boxes(fields, region, [img.width, img.height], scale);
    paint(img, &found);
}

/// What UI Automation read of the focused element. Never a value.
#[derive(Debug, Clone, Default)]
pub struct FocusedRead {
    /// IsPassword; None when the read failed.
    pub is_password: Option<bool>,
    /// Its bounds in screen pixels; None when the read failed.
    pub rect: Option<[f64; 4]>,
}

/// The focused element fails closed, as on macOS: Ok(Some) is a password
/// field to black out, Ok(None) is not a password field, and Err holds the
/// frame. `read` is None when UI Automation gave no focused element at all.
pub fn focused_secure(read: Option<&FocusedRead>) -> Result<Option<[f64; 4]>, &'static str> {
    let read = read.ok_or(HOLD_UNKNOWN)?;
    match read.is_password.ok_or(HOLD_UNKNOWN)? {
        false => Ok(None),
        true => read
            .rect
            .filter(|r| r.iter().all(|v| v.is_finite()) && r[2] > 0.0 && r[3] > 0.0)
            .map(Some)
            .ok_or(HOLD_NO_BOUNDS),
    }
}

/// The program name is on the exclusion list (`notepad`, `Notepad.exe` and a
/// full path all match notepad.exe).
pub fn is_excluded(image_path: &str, excluded: &[String]) -> bool {
    excluded.iter().any(|name| winlist::exe_matches(image_path, name))
}

/// Full screen: the rects of every on-screen window of an excluded app, to
/// black out whole. `image` answers a process's image path. A window whose
/// program cannot be read is blacked out too, since it could be one of them.
/// The shell's taskbar and desktop are never an app's window (they belong
/// to explorer.exe, as File Explorer does), so listing File Explorer hides
/// its folder windows and never the whole desktop. No list, no masking.
pub fn excluded_rects(raws: &[RawWindow], image: &dyn Fn(u32) -> Option<String>, excluded: &[String]) -> Vec<[f64; 4]> {
    if excluded.is_empty() {
        return Vec::new();
    }
    raws.iter()
        .filter(|w| w.on_screen() && !winlist::is_shell_window(&w.class))
        .filter(|w| {
            let (pid, _) = winlist::owner(w);
            image(pid).is_none_or(|path| is_excluded(&path, excluded))
        })
        .map(RawWindow::rect)
        .collect()
}

/// The key a password scan is reused under: the windows scanned, where they
/// are, and where the focused element is. Any change scans again.
#[derive(Debug, Clone, PartialEq)]
pub struct ScanKey {
    pub roots: Vec<(isize, [f64; 4])>,
    pub focused: Option<[f64; 4]>,
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::frame;

    fn white(w: u32, h: u32) -> Bgra {
        Bgra {
            width: w,
            height: h,
            data: vec![255; (w * h * 4) as usize],
        }
    }

    fn black_at(img: &Bgra, x: u32, y: u32) -> bool {
        let i = ((y * img.width + x) * 4) as usize;
        img.data[i..i + 3] == [0, 0, 0]
    }

    #[test]
    fn fitted_size_is_what_fit_encodes() {
        for (w, h) in [(1, 1), (1920, 1080), (3840, 2160), (2160, 3840), (2560, 1440), (5120, 1440), (1, 4000), (1921, 3)] {
            let out = frame::fit(Bgra::black(w, h), MAX_EDGE);
            assert_eq!(fitted_size(w, h, MAX_EDGE), (out.width, out.height), "{w}x{h}");
        }
    }

    #[test]
    fn the_margin_grows_with_the_monitor_scale() {
        let field = [[110.0, 60.0, 100.0, 20.0]];
        let region = [100.0, 50.0, 400.0, 200.0];
        // No downscale (block 1): 4 px at 100%, 5 at 125%, 6 at 150%, 8 at 200%, plus 1.
        for (scale, pad) in [(1.0, 5), (1.25, 6), (1.5, 7), (2.0, 9), (f64::NAN, 9), (0.5, 5)] {
            let b = boxes(&field, region, [400, 200], scale);
            assert_eq!(b, vec![[10 - pad, 10 - pad, 100 + 2 * pad, 20 + 2 * pad]], "scale {scale}");
        }
    }

    #[test]
    fn a_field_partly_outside_the_image_is_clipped_and_one_outside_adds_nothing() {
        let region = [0.0, 0.0, 300.0, 100.0];
        let b = boxes(
            &[[-50.0, 80.0, 100.0, 40.0], [1000.0, 10.0, 30.0, 10.0], [5.0, 5.0, 0.0, 10.0]],
            region,
            [300, 100],
            1.0,
        );
        assert_eq!(b, vec![[0, 75, 55, 25]]);
        // Fractional positions round outward.
        let b = boxes(&[[10.4, 10.6, 5.2, 1.0]], region, [300, 100], 1.0);
        assert_eq!(b, vec![[5, 5, 16, 12]]);
    }

    /// The whole way on a 4K monitor at 200% (2:1 downscale) and on a
    /// 5120 x 1440 one (about 2.7:1): every encoded pixel that shows any part
    /// of the field is pure black, and the field's own pixels are gone.
    #[test]
    fn no_encoded_pixel_over_the_field_keeps_any_of_it() {
        for (size, scale, field) in [
            ([3840u32, 2160u32], 2.0, [1001.3, 501.7, 333.0, 41.0]),
            ([5120, 1440], 1.0, [2000.0, 700.0, 7.0, 3.0]),
            ([1920, 1080], 1.5, [3.0, 3.0, 200.0, 30.0]),
            ([2160, 3840], 1.25, [10.0, 3700.0, 400.0, 139.0]),
        ] {
            let region = [-2560.0, -200.0, size[0] as f64, size[1] as f64];
            let global = [field[0] + region[0], field[1] + region[1], field[2], field[3]];
            let mut img = white(size[0], size[1]);
            apply(&mut img, region, &[global], scale);
            let out = frame::fit(img, MAX_EDGE);
            let (sx, sy) = (size[0] as f64 / out.width as f64, size[1] as f64 / out.height as f64);
            let x0 = (field[0] / sx).floor() as u32;
            let y0 = (field[1] / sy).floor() as u32;
            let x1 = (((field[0] + field[2]) / sx).ceil() as u32).min(out.width);
            let y1 = (((field[1] + field[3]) / sy).ceil() as u32).min(out.height);
            for y in y0..y1 {
                for x in x0..x1 {
                    assert!(black_at(&out, x, y), "{size:?} at {x},{y}");
                }
            }
            // And the mask is not the whole frame.
            assert!(!black_at(&out, out.width - 1, 0) || !black_at(&out, 0, out.height - 1));
        }
    }

    #[test]
    fn paint_is_opaque_and_stays_inside_its_box() {
        let mut img = white(8, 4);
        paint(&mut img, &[[2, 1, 3, 1], [7, 3, 9, 9]]);
        let masked: Vec<(u32, u32)> = (0..4)
            .flat_map(|y| (0..8).map(move |x| (x, y)))
            .filter(|&(x, y)| black_at(&img, x, y))
            .collect();
        assert_eq!(masked, vec![(2, 1), (3, 1), (4, 1), (7, 3)]);
        assert!(img.data.chunks_exact(4).all(|p| p[3] == 255));
    }

    #[test]
    fn the_focused_password_field_is_masked_or_the_frame_is_held() {
        let read = |is_password, rect| FocusedRead { is_password, rect };
        let r = [10.0, 20.0, 200.0, 24.0];
        assert_eq!(focused_secure(Some(&read(Some(true), Some(r)))), Ok(Some(r)));
        assert_eq!(focused_secure(Some(&read(Some(false), None))), Ok(None));
        // No focused element, or it cannot say whether it is a password field.
        assert_eq!(focused_secure(None), Err(HOLD_UNKNOWN));
        assert_eq!(focused_secure(Some(&read(None, Some(r)))), Err(HOLD_UNKNOWN));
        // A password field that cannot be placed.
        for bad in [None, Some([0.0, 0.0, 0.0, 24.0]), Some([f64::NAN, 0.0, 5.0, 5.0])] {
            assert_eq!(focused_secure(Some(&read(Some(true), bad))), Err(HOLD_NO_BOUNDS));
        }
    }

    fn raw(hwnd: isize, pid: u32, class: &str, bounds: [i32; 4]) -> RawWindow {
        RawWindow {
            hwnd,
            pid,
            visible: true,
            bounds,
            class: class.into(),
            ..Default::default()
        }
    }

    #[test]
    fn excluded_apps_are_hidden_whole_and_unknown_programs_too() {
        let raws = [
            raw(1, 10, "Chrome_WidgetWin_1", [0, 0, 800, 600]),
            raw(2, 20, "HwndWrapper", [900, 0, 1500, 500]),
            raw(3, 30, "Notepad", [-1000, 100, -200, 700]),
            raw(4, 40, "Mystery", [10, 700, 110, 800]),
            RawWindow {
                iconic: true,
                ..raw(5, 20, "HwndWrapper", [0, 0, 100, 100])
            },
        ];
        let image = |pid| match pid {
            10 => Some(r"C:\Program Files\Google\Chrome\chrome.exe".to_string()),
            20 => Some(r"C:\Users\me\AppData\Local\1Password\app\8\1Password.exe".to_string()),
            30 => Some(r"C:\Windows\notepad.exe".to_string()),
            _ => None,
        };
        let list = vec!["1password".to_string(), "KeePass".to_string()];
        assert_eq!(
            excluded_rects(&raws, &image, &list),
            vec![[900.0, 0.0, 600.0, 500.0], [10.0, 700.0, 100.0, 100.0]],
            "1Password's open window and the unreadable one; not the minimized one"
        );
        assert!(excluded_rects(&raws, &image, &[]).is_empty(), "no list, no masking");
        assert!(is_excluded(r"C:\x\KeePass.exe", &list));
        assert!(!is_excluded(r"C:\x\KeePassXC.exe", &list));
    }

    #[test]
    fn excluding_file_explorer_never_hides_the_taskbar_or_the_desktop() {
        let shell = |hwnd, class: &str, b| raw(hwnd, 50, class, b);
        let raws = [
            shell(1, "Shell_TrayWnd", [0, 1032, 1920, 1080]),
            shell(2, "CabinetWClass", [200, 100, 1200, 800]),
            shell(3, "Shell_SecondaryTrayWnd", [-2560, 1192, 0, 1240]),
            shell(4, "Progman", [0, 0, 1920, 1080]),
            shell(5, "WorkerW", [0, 0, 1920, 1080]),
        ];
        let image = |_| Some(r"C:\Windows\explorer.exe".to_string());
        assert_eq!(
            excluded_rects(&raws, &image, &["explorer".to_string()]),
            vec![[200.0, 100.0, 1000.0, 700.0]],
            "only the folder window"
        );
    }
}
