//! A desk against a real browser: the backends of `freefall_windows::desk`
//! drive Microsoft Edge (or any Chromium) with no window and its own profile,
//! on pages this test serves on the loopback address.
//!
//! Runs wherever a browser is found: Edge on Windows, Chrome or Chromium on
//! Linux, or the one `FREEFALL_DESK_BROWSER` names. With no browser the test
//! says so and passes, unless `FREEFALL_DESK_E2E=1` asks for it.

use std::io::{BufRead, BufReader, Write};
use std::net::TcpListener;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

use freefall_client_core::backend::{AxAction, Backends};
use freefall_client_core::lines::Button;
use freefall_client_core::open::OpenTarget;
use freefall_client_core::plan::PlannedEvent;
use freefall_client_core::privacy::{CapturePlan, TargetBinding, element_table};
use freefall_client_core::protocol::{AxElement, Mode};
use freefall_windows::desk::{self, Browser, VIEW};

const HOME: &str = r#"<!doctype html><meta charset=utf-8><title>Desk home</title>
<body style="font:16px sans-serif;margin:20px">
<h1 id=out>Ready</h1>
<p><a href="/second">Second page</a> <a href="/tab" target="_blank">Opens a tab</a></p>
<p><button id=count>Count</button> <button id=ask>Ask</button> <button id=tell>Tell</button></p>
<p><label for=name>Name</label> <input id=name placeholder="Your name"></p>
<p><label for=pw>Password</label> <input id=pw type=password value="hunter2"></p>
<p><label><input id=agree type=checkbox> I agree</label></p>
<p><select id=pick aria-label="Colour"><option>Red<option selected>Green</select></p>
<div style="height:1500px"></div>
<p><button id=far>Far below</button></p>
<script>
var n=0, out=document.getElementById('out');
document.getElementById('count').onclick=function(e){n++; out.textContent='Count '+n+(e.isTrusted?' trusted':' fake');};
document.getElementById('ask').onclick=function(){out.textContent=confirm('Delete everything?')?'said yes':'said no';};
document.getElementById('tell').onclick=function(){alert('Just so you know');out.textContent='told';};
document.getElementById('far').onclick=function(){out.textContent='far pressed';};
document.getElementById('name').addEventListener('keydown',function(e){if(e.key==='Enter')out.textContent='entered '+this.value;});
</script>"#;
const SECOND: &str = "<!doctype html><title>Second</title><body><h1>Second page</h1><a href=\"/\">Home</a>";
const TAB: &str = "<!doctype html><title>Tab</title><body><h1>New tab page</h1>";

fn serve() -> u16 {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let port = listener.local_addr().unwrap().port();
    std::thread::spawn(move || {
        for stream in listener.incoming() {
            let Ok(mut stream) = stream else { continue };
            std::thread::spawn(move || {
                let mut line = String::new();
                if BufReader::new(stream.try_clone().unwrap())
                    .read_line(&mut line)
                    .is_err()
                {
                    return;
                }
                let body = match line.split_whitespace().nth(1) {
                    Some("/second") => SECOND,
                    Some("/tab") => TAB,
                    _ => HOME,
                };
                let _ = write!(
                    stream,
                    "HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
                    body.len()
                );
            });
        }
    });
    port
}

fn find_browser() -> Option<PathBuf> {
    if let Ok(named) = std::env::var("FREEFALL_DESK_BROWSER") {
        return Some(PathBuf::from(named));
    }
    let mut places: Vec<PathBuf> = Vec::new();
    for root in ["ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"] {
        if let Ok(dir) = std::env::var(root) {
            places.push(
                PathBuf::from(dir)
                    .join("Microsoft")
                    .join("Edge")
                    .join("Application")
                    .join("msedge.exe"),
            );
        }
    }
    for path in [
        "/usr/bin/microsoft-edge",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "/opt/pw-browsers/chromium/chrome-linux64/chrome",
    ] {
        places.push(PathBuf::from(path));
    }
    places.into_iter().find(|p| p.exists())
}

struct Running {
    child: Child,
    profile: PathBuf,
    endpoint: String,
}

impl Drop for Running {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
        let _ = std::fs::remove_dir_all(&self.profile);
    }
}

fn launch(browser: &PathBuf) -> Running {
    let profile = std::env::temp_dir().join(format!(
        "jm-desk-test-{}-{}",
        std::process::id(),
        Instant::now().elapsed().as_nanos()
    ));
    std::fs::create_dir_all(&profile).unwrap();
    let mut cmd = Command::new(browser);
    cmd.arg(format!("--user-data-dir={}", profile.display())).args([
        "--headless=new",
        "--remote-debugging-port=0",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-sync",
        "--window-size=1280,800",
    ]);
    if !cfg!(windows) {
        cmd.arg("--no-sandbox");
    }
    let child = cmd
        .arg("about:blank")
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .expect("the browser starts");
    let port_file = profile.join("DevToolsActivePort");
    let until = Instant::now() + Duration::from_secs(90);
    let endpoint = loop {
        if let Ok(text) = std::fs::read_to_string(&port_file) {
            let mut lines = text.lines();
            if let (Some(port), Some(path)) = (lines.next(), lines.next())
                && !path.is_empty()
            {
                break format!("ws://127.0.0.1:{port}{path}");
            }
        }
        assert!(Instant::now() < until, "the browser opened no DevTools port in 90 s");
        std::thread::sleep(Duration::from_millis(50));
    };
    Running {
        child,
        profile,
        endpoint,
    }
}

fn whole_view(mask: Vec<[f64; 4]>) -> CapturePlan {
    CapturePlan {
        region: [0.0, 0.0, VIEW[0] as f64, VIEW[1] as f64],
        keep: None,
        windows: Some(1),
        mask,
    }
}

struct Desk {
    b: Backends,
    owner: TargetBinding,
    /// A second connection that only reads the page, to check what the first did.
    look: Browser,
}

impl Desk {
    fn table(&mut self) -> Vec<AxElement> {
        let tree = self
            .b
            .ax
            .tree(self.owner, [0.0, 0.0, VIEW[0] as f64, VIEW[1] as f64], VIEW)
            .unwrap();
        element_table(&tree, self.owner, VIEW).0
    }
    fn find(&mut self, role: &str, name: &str) -> AxElement {
        let table = self.table();
        table
            .iter()
            .find(|e| e.role == role && (e.title.as_deref() == Some(name) || e.label.as_deref() == Some(name)))
            .cloned()
            .unwrap_or_else(|| panic!("no {role} named {name:?} in {table:?}"))
    }
    fn heading(&mut self) -> String {
        self.look.refresh().unwrap();
        self.look
            .eval("(document.querySelector('h1')||{}).textContent||''")
            .unwrap()
            .as_str()
            .unwrap_or("")
            .to_string()
    }
    fn press(&mut self, role: &str, name: &str) {
        let el = self.find(role, name);
        assert_eq!(self.b.ax.act(self.owner, &el, &AxAction::Press).unwrap(), "ax-press");
    }
    fn post(&mut self, events: &[PlannedEvent]) {
        self.b.input.post(events, Mode::Background, Some(self.owner)).unwrap();
    }
    fn keys(&mut self, names: &[&str]) {
        let mut events: Vec<PlannedEvent> = names
            .iter()
            .map(|k| PlannedEvent::KeyDown { key: k.to_string() })
            .collect();
        events.extend(names.iter().rev().map(|k| PlannedEvent::KeyUp { key: k.to_string() }));
        self.post(&events);
    }
    fn click_on(&mut self, el: &AxElement) {
        self.post(&[
            PlannedEvent::MouseMove {
                x: el.x as f64 + el.w as f64 / 2.0,
                y: el.y as f64 + el.h as f64 / 2.0,
            },
            PlannedEvent::MouseDown { button: Button::Left },
            PlannedEvent::MouseUp { button: Button::Left },
        ]);
    }
    fn wait_heading(&mut self, want: &str) {
        let until = Instant::now() + Duration::from_secs(10);
        loop {
            let now = self.heading();
            if now == want {
                return;
            }
            assert!(Instant::now() < until, "the heading is {now:?}, not {want:?}");
            std::thread::sleep(Duration::from_millis(100));
        }
    }
}

#[test]
fn a_desk_reads_and_drives_a_real_browser() {
    let Some(browser) = find_browser() else {
        assert!(
            std::env::var("FREEFALL_DESK_E2E").is_err(),
            "FREEFALL_DESK_E2E is set and no browser was found"
        );
        eprintln!("no Edge or Chromium found: the desk test did not run");
        return;
    };
    let port = serve();
    let home = format!("http://127.0.0.1:{port}/");
    let running = launch(&browser);
    let (b, owner) = desk::backends(&running.endpoint).expect("the desk connects");
    let look = Browser::connect(&running.endpoint).expect("a second connection reads the page");
    let mut d = Desk { b, owner, look };

    // The view is one display with one window, the browser's.
    assert_eq!(d.b.capture.displays().len(), 1);
    assert_eq!(d.b.capture.display_bounds(1), Some([0.0, 0.0, 1280.0, 800.0]));
    assert!(d.b.capture.windows().iter().all(|w| w.owner == owner && w.on_screen));
    assert_eq!(d.b.probe.start_time(owner.pid), Some(owner.start_time));
    assert_eq!(d.b.input.name(), "desk");

    // A link opens in the desk; an app or a folder never does.
    assert_eq!(
        d.b.input.open(&OpenTarget::Link { url: home.clone() }, false).unwrap(),
        "desk-navigate"
    );
    assert!(
        d.b.input
            .open(&OpenTarget::App { name: "Notepad".into() }, false)
            .is_err()
    );
    d.wait_heading("Ready");

    // A frame is the whole view, one frame pixel per page pixel.
    let frame = d.b.capture.grab(1, &whole_view(Vec::new())).unwrap();
    assert_eq!((frame.width, frame.height, frame.owner), (1280, 800, Some(owner)));
    assert!(frame.jpeg.len() > 2000, "a real picture, {} bytes", frame.jpeg.len());

    // The page's controls are listed by role and name; the password field never is.
    let table = d.table();
    for (role, name) in [
        ("link", "Second page"),
        ("button", "Count"),
        ("button", "Ask"),
        ("checkbox", "I agree"),
        ("text", "Ready"),
    ] {
        assert!(
            table.iter().any(|e| e.role == role && e.title.as_deref() == Some(name)),
            "{role} {name:?} in {table:?}"
        );
    }
    let name = d.find("field", "Name");
    assert_eq!(
        (name.placeholder.as_deref(), name.id.as_deref(), name.value.as_deref()),
        (Some("Your name"), Some("name"), Some(""))
    );
    assert_eq!(d.find("combobox", "Colour").value.as_deref(), Some("Green"));
    assert_eq!(d.find("checkbox", "I agree").value.as_deref(), Some("off"));
    assert_eq!(
        table.iter().filter(|e| e.role == "field").count(),
        1,
        "one field: the password field is not listed"
    );
    assert!(
        !format!("{table:?}").contains("hunter2"),
        "a password never leaves the page"
    );
    assert!(
        !table.iter().any(|e| e.title.as_deref() == Some("Far below")),
        "what is scrolled out of view is not in the frame"
    );

    // Its place is known, to black it out of the frame; and the cover is gone after the picture.
    let secure = d.b.ax.secure_fields(Some(owner)).unwrap();
    assert_eq!(secure.len(), 1);
    assert!(secure[0][2] > 50.0 && secure[0][3] > 10.0, "{secure:?}");
    let covered = d.b.capture.grab(1, &whole_view(secure)).unwrap();
    assert_eq!((covered.width, covered.height), (1280, 800));
    assert_eq!(
        d.look.eval("document.getElementById('jm-desk-mask')===null").unwrap(),
        true
    );

    // Pressing an element is a real click in the page.
    d.press("button", "Count");
    d.wait_heading("Count 1 trusted");
    d.press("checkbox", "I agree");
    assert_eq!(d.find("checkbox", "I agree").value.as_deref(), Some("on"));

    // A click by coordinates focuses the field; typed text lands there.
    d.click_on(&name);
    d.post(&[PlannedEvent::Unicode { text: "Ada".into() }]);
    assert_eq!(d.find("field", "Name").value.as_deref(), Some("Ada"));
    assert_eq!(d.b.ax.focus(owner).unwrap().role, "field");
    // Text by element goes after what the field holds, as on Windows.
    let name = d.find("field", "Name");
    assert_eq!(
        d.b.ax.act(owner, &name, &AxAction::Insert(" Lovelace".into())).unwrap(),
        "ax-insert"
    );
    assert_eq!(d.find("field", "Name").value.as_deref(), Some("Ada Lovelace"));
    // A shortcut with a modifier works on a desk: select all, then type over it.
    d.keys(&["ctrl", "a"]);
    d.post(&[PlannedEvent::Unicode { text: "Grace".into() }]);
    assert_eq!(d.find("field", "Name").value.as_deref(), Some("Grace"));
    // Single keys type, with Shift too, and Return reaches the page as Enter.
    d.keys(&["shift", "h"]);
    d.keys(&["i"]);
    d.keys(&["return"]);
    d.wait_heading("entered GraceHi");
    assert!(d.b.input.held().is_empty(), "nothing stays held");

    // The password field takes no text by element, and focus on it is reported without a name.
    let pw = AxElement {
        x: 0,
        y: 0,
        w: 0,
        h: 0,
        ..name.clone()
    };
    let place = d.b.ax.secure_fields(Some(owner)).unwrap()[0];
    let pw = AxElement {
        x: place[0] as i64,
        y: place[1] as i64,
        w: place[2] as i64,
        h: place[3] as i64,
        ..pw
    };
    assert!(
        d.b.ax
            .act(owner, &pw, &AxAction::Insert("x".into()))
            .unwrap_err()
            .contains("secure")
    );
    d.click_on(&pw);
    let focus = d.b.ax.focus(owner).unwrap();
    assert_eq!(
        (focus.role.as_str(), focus.title.as_str(), focus.id.as_str()),
        ("securefield", "", "")
    );

    // A page's own question never holds the desk: it is answered no; an alert is closed.
    d.press("button", "Ask");
    d.wait_heading("said no");
    d.press("button", "Tell");
    d.wait_heading("told");

    // The wheel scrolls the page, and what comes into view is listed.
    d.post(&[
        PlannedEvent::MouseMove { x: 640.0, y: 400.0 },
        PlannedEvent::Scroll { dx: 0, dy: 1400 },
    ]);
    let until = Instant::now() + Duration::from_secs(5);
    while !d.table().iter().any(|e| e.title.as_deref() == Some("Far below")) {
        assert!(Instant::now() < until, "the page did not scroll");
        std::thread::sleep(Duration::from_millis(100));
    }
    d.press("button", "Far below");
    d.wait_heading("far pressed");

    // A link is followed, and alt+left goes back.
    d.b.input
        .open(
            &OpenTarget::Link {
                url: format!("{home}second"),
            },
            false,
        )
        .unwrap();
    d.wait_heading("Second page");
    d.keys(&["alt", "left"]);
    // The page comes back as it was left or loaded again: either way it is the first page.
    let until = Instant::now() + Duration::from_secs(10);
    loop {
        d.look.refresh().unwrap();
        if d.look.eval("document.title").unwrap() == "Desk home" {
            break;
        }
        assert!(Instant::now() < until, "alt+left did not go back");
        std::thread::sleep(Duration::from_millis(100));
    }
    d.b.input.open(&OpenTarget::Link { url: home.clone() }, false).unwrap();
    d.wait_heading("Ready");

    // A page that opens a new tab is followed into it.
    d.press("link", "Opens a tab");
    let until = Instant::now() + Duration::from_secs(10);
    loop {
        d.b.capture.refresh();
        if d.table()
            .iter()
            .any(|e| e.role == "text" && e.title.as_deref() == Some("New tab page"))
        {
            break;
        }
        assert!(Instant::now() < until, "the desk did not follow the new tab");
        std::thread::sleep(Duration::from_millis(150));
    }
    let frame = d.b.capture.grab(1, &whole_view(Vec::new())).unwrap();
    assert_eq!(
        (frame.width, frame.height),
        (1280, 800),
        "the new tab has the desk's view too"
    );

    // When the browser goes away the binding is gone: no window, no frame.
    let mut running = running;
    running.child.kill().ok();
    running.child.wait().ok();
    let until = Instant::now() + Duration::from_secs(10);
    while d.b.probe.start_time(owner.pid).is_some() {
        d.b.capture.refresh();
        assert!(Instant::now() < until, "the desk still believes its browser runs");
        std::thread::sleep(Duration::from_millis(100));
    }
    assert!(d.b.capture.windows().iter().all(|w| !w.on_screen));
    assert!(d.b.capture.grab(1, &whole_view(Vec::new())).is_err());
}
