//! A desk: an agent's own browser instead of the person's screen.
//!
//! `--desk ws://127.0.0.1:PORT/devtools/browser/ID` binds the session to a
//! browser the Jump Master app started for it: Microsoft Edge with its own
//! profile folder and no window, reached over the DevTools protocol on the
//! loopback address. The session runs as a Background session bound to that
//! one browser, so the rules of a bound app hold: frames show only its page,
//! element tables hold only its elements, password fields are blacked out and
//! never read. Nothing here touches the person's pointer, keyboard or
//! windows, so several desks can work at once while the person keeps working.
//!
//! - capture: `Page.captureScreenshot` of a fixed 1280 x 800 view, one frame
//!   pixel per page pixel.
//! - accessibility: the page's controls read by a script in the page: links,
//!   buttons, fields, boxes and headings of the top document, of open shadow
//!   roots and of same-site frames. A frame of another site is not read (its
//!   controls are still clicked by coordinates).
//! - input: protocol mouse, wheel and key events and inserted text. The view
//!   has no address bar and no tabs: `open "https://..."` goes to a page,
//!   alt+left and alt+right go back and forward, and a page that opens a new
//!   tab is followed into it.
//! - a page's own prompts never hold the desk: an alert is closed, a
//!   question is answered no, and a download is refused.
//!
//! Everything but the socket is OS-neutral and runs against any Chromium:
//! `tests/desk_browser.rs` drives a real one.

use std::cell::RefCell;
use std::collections::HashMap;
use std::net::{SocketAddr, TcpStream};
use std::rc::Rc;
use std::time::{Duration, Instant};

use freefall_client_core::backend::{Accessibility, AxAction, Backends, Capture, Focus, Frame, Input};
use freefall_client_core::lines::Button;
use freefall_client_core::open::OpenTarget;
use freefall_client_core::plan::PlannedEvent;
use freefall_client_core::privacy::{AxNode, CapturePlan, ProcessProbe, TargetBinding, WindowInfo};
use freefall_client_core::protocol::{AxElement, DisplayInfo, Mode, Point};
use serde_json::{Value, json};
use tungstenite::{Message, WebSocket};

use crate::keys::{self, Vk};

/// The view every desk has, in page pixels (and frame pixels).
pub const VIEW: [u32; 2] = [1280, 800];
/// The name the session knows a desk by (`--private` of a bound app).
pub const APP_NAME: &str = "desk";

const CALL_WAIT: Duration = Duration::from_secs(20);
// One read of the browser's socket while nothing is being waited for.
const READ_WAIT: Duration = Duration::from_millis(200);
const LOAD_WAIT: Duration = Duration::from_secs(12);
const MASK_PAD: f64 = 4.0;

/// `ws://127.0.0.1:PORT/devtools/browser/ID`, and nothing else: a desk is a
/// browser on this computer. Returns the socket address.
pub fn check_endpoint(url: &str) -> Result<SocketAddr, String> {
    let bad = || "a desk is reached at ws://127.0.0.1:PORT/devtools/browser/ID".to_string();
    let rest = url.strip_prefix("ws://127.0.0.1:").ok_or_else(bad)?;
    let (port, path) = rest.split_once('/').ok_or_else(bad)?;
    let port: u16 = port.parse().map_err(|_| bad())?;
    let id = path.strip_prefix("devtools/browser/").ok_or_else(bad)?;
    if port == 0 || id.is_empty() || id.len() > 64 || !id.chars().all(|c| c.is_ascii_alphanumeric() || c == '-') {
        return Err(bad());
    }
    Ok(SocketAddr::from(([127, 0, 0, 1], port)))
}

/// The DevTools connection and the page the desk shows.
pub struct Browser {
    ws: WebSocket<TcpStream>,
    next: u64,
    /// Page targets, oldest first; the desk shows the newest.
    pages: Vec<String>,
    sessions: HashMap<String, String>,
    shown: Option<String>,
    session: String,
    closed: bool,
    /// What happened that the run's log should say: a prompt closed, a tab followed.
    pub notes: Vec<String>,
}

impl Browser {
    pub fn connect(endpoint: &str) -> Result<Browser, String> {
        let addr = check_endpoint(endpoint)?;
        let tcp = TcpStream::connect_timeout(&addr, Duration::from_secs(5))
            .map_err(|e| format!("cannot reach the desk's browser: {e}"))?;
        tcp.set_nodelay(true).ok();
        // The browser may take longer to answer the handshake than one read of
        // an event may wait (seen with Edge on Windows): the short wait is set
        // once the connection is up.
        tcp.set_read_timeout(Some(CALL_WAIT)).ok();
        tcp.set_write_timeout(Some(CALL_WAIT)).ok();
        let (ws, _) = tungstenite::client::client(endpoint, tcp)
            .map_err(|e| format!("the desk's browser refused the connection: {e}"))?;
        ws.get_ref().set_read_timeout(Some(READ_WAIT)).ok();
        let mut b = Browser {
            ws,
            next: 0,
            pages: Vec::new(),
            sessions: HashMap::new(),
            shown: None,
            session: String::new(),
            closed: false,
            notes: Vec::new(),
        };
        b.browser_call("Target.setDiscoverTargets", json!({ "discover": true }))?;
        // A download would write a file the person never asked for.
        b.browser_call("Browser.setDownloadBehavior", json!({ "behavior": "deny" }))
            .ok();
        b.show_newest()?;
        Ok(b)
    }

    /// The browser's process id, for the session's binding; 1 when the browser will not say.
    pub fn pid(&mut self) -> u32 {
        let info = self
            .browser_call("SystemInfo.getProcessInfo", json!({}))
            .unwrap_or(Value::Null);
        info["processInfo"]
            .as_array()
            .into_iter()
            .flatten()
            .find(|p| p["type"] == "browser")
            .and_then(|p| p["id"].as_u64())
            .map_or(1, |id| id as u32)
    }

    pub fn alive(&self) -> bool {
        !self.closed
    }

    fn send(&mut self, method: &str, params: Value, session: Option<&str>) -> Result<u64, String> {
        if self.closed {
            return Err("the desk's browser is closed".into());
        }
        self.next += 1;
        let mut msg = json!({ "id": self.next, "method": method, "params": params });
        if let Some(s) = session {
            msg["sessionId"] = json!(s);
        }
        if let Err(e) = self.ws.send(Message::Text(msg.to_string().into())) {
            self.closed = true;
            return Err(format!("the desk's browser is closed: {e}"));
        }
        Ok(self.next)
    }

    /// One message from the browser, or None when none came in the socket's read timeout.
    fn read(&mut self) -> Result<Option<Value>, String> {
        match self.ws.read() {
            Ok(Message::Text(text)) => Ok(serde_json::from_str(&text).ok()),
            Ok(Message::Close(_)) | Err(tungstenite::Error::ConnectionClosed | tungstenite::Error::AlreadyClosed) => {
                self.closed = true;
                Err("the desk's browser is closed".into())
            }
            Ok(_) => Ok(None),
            Err(tungstenite::Error::Io(e))
                if matches!(e.kind(), std::io::ErrorKind::WouldBlock | std::io::ErrorKind::TimedOut) =>
            {
                Ok(None)
            }
            Err(e) => {
                self.closed = true;
                Err(format!("the desk's browser is closed: {e}"))
            }
        }
    }

    fn wait(&mut self, id: u64, method: &str) -> Result<Value, String> {
        let until = Instant::now() + CALL_WAIT;
        loop {
            if Instant::now() > until {
                return Err(format!("the desk's browser did not answer {method}"));
            }
            let Some(msg) = self.read()? else { continue };
            if msg["id"].as_u64() == Some(id) {
                if let Some(e) = msg.get("error") {
                    return Err(format!("{method}: {}", e["message"].as_str().unwrap_or("refused")));
                }
                return Ok(msg["result"].clone());
            }
            self.event(&msg);
        }
    }

    fn browser_call(&mut self, method: &str, params: Value) -> Result<Value, String> {
        let id = self.send(method, params, None)?;
        self.wait(id, method)
    }

    /// A command to the page the desk shows.
    pub fn call(&mut self, method: &str, params: Value) -> Result<Value, String> {
        let session = self.session.clone();
        let id = self.send(method, params, Some(&session))?;
        self.wait(id, method)
    }

    /// What arrives between answers: tabs coming and going, and a page's own prompts.
    fn event(&mut self, msg: &Value) {
        let p = &msg["params"];
        match msg["method"].as_str() {
            Some("Target.targetCreated") if p["targetInfo"]["type"] == "page" => {
                if let Some(id) = p["targetInfo"]["targetId"].as_str()
                    && !self.pages.iter().any(|t| t == id)
                {
                    self.pages.push(id.to_string());
                }
            }
            Some("Target.targetDestroyed") => {
                if let Some(id) = p["targetId"].as_str() {
                    self.pages.retain(|t| t != id);
                    self.sessions.remove(id);
                }
            }
            Some("Page.javascriptDialogOpening") => {
                // An alert is closed and a leave-this-page prompt is let through; a
                // question is answered no. Sent without waiting: the page is held
                // until the browser has this, and the call in flight is waiting on it.
                let kind = p["type"].as_str().unwrap_or("alert");
                let accept = matches!(kind, "alert" | "beforeunload");
                let session = msg["sessionId"].as_str().map(str::to_string);
                self.send(
                    "Page.handleJavaScriptDialog",
                    json!({ "accept": accept }),
                    session.as_deref(),
                )
                .ok();
                let said: String = p["message"].as_str().unwrap_or("").chars().take(120).collect();
                self.notes.push(format!(
                    "the page asked ({kind}): {said:?}; {}",
                    if accept { "closed" } else { "answered no" }
                ));
            }
            _ => {}
        }
    }

    /// Show the newest tab: attach to it and give it the desk's view. A page
    /// that opened a new tab is followed; a closed tab falls back to the one before.
    pub fn show_newest(&mut self) -> Result<(), String> {
        if self.pages.is_empty() {
            let found = self.browser_call("Target.getTargets", json!({}))?;
            for t in found["targetInfos"].as_array().into_iter().flatten() {
                if t["type"] == "page"
                    && let Some(id) = t["targetId"].as_str()
                    && !self.pages.iter().any(|p| p == id)
                {
                    self.pages.push(id.to_string());
                }
            }
        }
        if self.pages.is_empty() {
            let made = self.browser_call("Target.createTarget", json!({ "url": "about:blank" }))?;
            let id = made["targetId"]
                .as_str()
                .ok_or("the desk's browser opened no page")?
                .to_string();
            if !self.pages.contains(&id) {
                self.pages.push(id);
            }
        }
        let newest = self.pages.last().cloned().ok_or("the desk's browser has no page")?;
        if self.shown.as_ref() == Some(&newest) {
            return Ok(());
        }
        let session = match self.sessions.get(&newest) {
            Some(s) => s.clone(),
            None => {
                let attached =
                    self.browser_call("Target.attachToTarget", json!({ "targetId": newest, "flatten": true }))?;
                let s = attached["sessionId"]
                    .as_str()
                    .ok_or("the desk's browser gave no page session")?
                    .to_string();
                self.sessions.insert(newest.clone(), s.clone());
                s
            }
        };
        if self.shown.is_some() {
            self.notes.push("the desk moved to the newest tab".into());
        }
        self.session = session;
        self.shown = Some(newest.clone());
        self.call("Page.enable", json!({}))?;
        self.call(
            "Emulation.setDeviceMetricsOverride",
            json!({ "width": VIEW[0], "height": VIEW[1], "deviceScaleFactor": 1, "mobile": false }),
        )?;
        // The page behaves as the one in front, with a caret and focus events.
        self.call("Emulation.setFocusEmulationEnabled", json!({ "enabled": true }))
            .ok();
        self.browser_call("Target.activateTarget", json!({ "targetId": newest }))
            .ok();
        Ok(())
    }

    /// Take in what the browser sent since the last call, then follow tabs.
    pub fn refresh(&mut self) -> Result<(), String> {
        // One cheap round trip drains the pending events through `wait`.
        self.browser_call("Browser.getVersion", json!({}))?;
        if self.pages.last() != self.shown.as_ref() {
            self.shown = self.shown.take().filter(|s| self.pages.contains(s));
            self.show_newest()?;
        }
        Ok(())
    }

    /// Run a script in the page and return its value.
    pub fn eval(&mut self, script: &str) -> Result<Value, String> {
        let r = self.call(
            "Runtime.evaluate",
            json!({ "expression": script, "returnByValue": true }),
        )?;
        if let Some(e) = r.get("exceptionDetails") {
            return Err(format!(
                "the page refused a read: {}",
                e["text"].as_str().unwrap_or("script error")
            ));
        }
        Ok(r["result"]["value"].clone())
    }

    /// Go to a link and wait, for a bounded time, until the page has its content.
    pub fn navigate(&mut self, url: &str) -> Result<(), String> {
        let r = self.call("Page.navigate", json!({ "url": url }))?;
        if let Some(e) = r["errorText"].as_str().filter(|e| !e.is_empty()) {
            return Err(format!("open_failed: the page did not open ({e})"));
        }
        self.settle();
        Ok(())
    }

    /// Wait until the page says it has loaded, at most LOAD_WAIT.
    pub fn settle(&mut self) {
        let until = Instant::now() + LOAD_WAIT;
        while Instant::now() < until {
            match self.eval("document.readyState") {
                Ok(Value::String(s)) if s == "complete" => return,
                Err(_) if self.closed => return,
                _ => std::thread::sleep(Duration::from_millis(120)),
            }
        }
    }
}

type Shared = Rc<RefCell<Browser>>;

/// The script that reads a page's controls. Returns JSON: `nodes`, each with
/// role, names, a rectangle in page pixels and the dialog it sits in, and
/// `dialogs` with their title and text. A password field is reported by its
/// rectangle alone: never its name, never its value.
const READ_PAGE: &str = r#"(function(){
var nodes=[],dialogs=[],dialogEls=[],LIMIT=400;
function clean(s,n){return (s||'').replace(/\s+/g,' ').trim().slice(0,n);}
function words(el,n){return clean(el.innerText||el.textContent,n);}
function role(el){
  var t=el.tagName,r=(el.getAttribute('role')||'').toLowerCase();
  if(r==='button'||r==='link'||r==='tab'||r==='menuitem'||r==='checkbox'||r==='radio'||r==='combobox'||r==='slider')return r;
  if(r==='textbox'||r==='searchbox')return 'field';
  if(r==='switch')return 'checkbox';
  if(r==='option'||r==='menuitemcheckbox'||r==='menuitemradio')return 'menuitem';
  if(t==='A')return el.hasAttribute('href')?'link':null;
  if(t==='BUTTON'||t==='SUMMARY')return 'button';
  if(t==='TEXTAREA')return 'field';
  if(t==='SELECT')return 'combobox';
  if(t==='INPUT'){
    var k=(el.type||'text').toLowerCase();
    if(k==='hidden')return null;
    if(k==='button'||k==='submit'||k==='reset'||k==='image'||k==='file')return 'button';
    if(k==='checkbox')return 'checkbox';
    if(k==='radio')return 'radio';
    if(k==='range')return 'slider';
    return 'field';
  }
  if(el.isContentEditable&&!(el.parentElement&&el.parentElement.isContentEditable))return 'field';
  if(/^H[1-6]$/.test(t))return 'text';
  if(t==='IMG'&&el.alt)return 'image';
  return null;
}
function named(el,r){
  var a=el.getAttribute('aria-label');
  if(a)return clean(a,120);
  var by=el.getAttribute('aria-labelledby');
  if(by){var parts=by.split(/\s+/).map(function(id){var e=el.ownerDocument.getElementById(id);return e?words(e,120):'';});var j=clean(parts.join(' '),120);if(j)return j;}
  if(el.tagName==='INPUT'&&r==='button')return clean(el.value||el.alt||el.title,120);
  if(el.tagName==='IMG')return clean(el.alt,120);
  if(r==='field'||r==='combobox'||r==='slider')return clean(el.title,120);
  return words(el,120)||clean(el.title,120);
}
function dialogOf(el){
  var d=el.closest?el.closest('dialog[open],[role=dialog],[role=alertdialog],[aria-modal=true]'):null;
  if(!d)return -1;
  var i=dialogEls.indexOf(d);
  if(i<0){
    dialogEls.push(d);i=dialogEls.length-1;
    var h=d.querySelector('h1,h2,h3,[role=heading]');
    dialogs.push({t:clean(d.getAttribute('aria-label'),120)||(h?words(h,120):''),x:words(d,400)});
  }
  return i;
}
function walk(root,ox,oy,doc){
  var all=root.querySelectorAll('*');
  for(var i=0;i<all.length&&nodes.length<LIMIT;i++){
    var el=all[i];
    if(el.shadowRoot)walk(el.shadowRoot,ox,oy,doc);
    if(el.tagName==='IFRAME'||el.tagName==='FRAME'){
      var inner=null;try{inner=el.contentDocument;}catch(e){}
      if(inner&&inner.documentElement){var f=el.getBoundingClientRect();walk(inner,ox+f.left+el.clientLeft,oy+f.top+el.clientTop,inner);}
      continue;
    }
    var r=role(el);
    if(!r)continue;
    var b=el.getBoundingClientRect();
    if(b.width<=0||b.height<=0)continue;
    var view=doc.defaultView,s=view.getComputedStyle(el);
    if(s.visibility==='hidden'||s.display==='none')continue;
    var cx=b.left+b.width/2,cy=b.top+b.height/2;
    if(cx>=0&&cy>=0&&cx<view.innerWidth&&cy<view.innerHeight){
      var hit=(root.elementFromPoint?root:doc).elementFromPoint(cx,cy);
      if(hit&&hit!==el&&!el.contains(hit)&&!(hit.shadowRoot&&hit.shadowRoot.contains(el))){
        var lab=hit.closest?hit.closest('label'):null;
        if(!(lab&&(lab.control===el||lab.contains(el))))continue;
      }
    }
    var n={r:r,x:b.left+ox,y:b.top+oy,w:b.width,h:b.height,d:dialogOf(el)};
    if(el.tagName==='INPUT'&&(el.type||'').toLowerCase()==='password'){n.s=true;nodes.push(n);continue;}
    n.t=named(el,r);
    n.e=!(el.disabled||el.getAttribute('aria-disabled')==='true');
    if(el.id)n.i=clean(el.id,80);
    if(r==='field'||r==='combobox'||r==='slider'){
      if(el.labels&&el.labels.length)n.l=words(el.labels[0],120);
      if(el.placeholder)n.p=clean(el.placeholder,120);
      if(el.tagName==='SELECT'){var o=el.options[el.selectedIndex];n.v=o?clean(o.text,200):'';}
      else n.v=clean(el.value!==undefined&&el.tagName!=='DIV'?String(el.value):el.innerText,200);
    }
    if(r==='checkbox'||r==='radio'){
      var c=el.getAttribute('aria-checked');
      n.v=el.indeterminate||c==='mixed'?'mixed':(el.checked||c==='true'?'on':'off');
      if(!n.t&&el.labels&&el.labels.length)n.t=words(el.labels[0],120);
    }
    nodes.push(n);
  }
}
walk(document,0,0,document);
return JSON.stringify({nodes:nodes,dialogs:dialogs});
})()"#;

/// The element under a point, through open shadow roots and same-site frames.
const DEEP_AT: &str = r#"function deepAt(x,y){
  var doc=document,el=doc.elementFromPoint(x,y);
  for(var i=0;i<20&&el;i++){
    if(el.shadowRoot){var s=el.shadowRoot.elementFromPoint(x,y);if(s&&s!==el){el=s;continue;}}
    if(el.tagName==='IFRAME'||el.tagName==='FRAME'){
      var inner=null;try{inner=el.contentDocument;}catch(e){}
      if(!inner)break;
      var f=el.getBoundingClientRect();x-=f.left+el.clientLeft;y-=f.top+el.clientTop;
      var n=inner.elementFromPoint(x,y);if(!n)break;el=n;continue;
    }
    break;
  }
  return el;
}"#;

/// Password fields on the page now, `[x, y, w, h]` in page pixels.
const SECURE_RECTS: &str = r#"(function(){
var out=[];
function walk(root,ox,oy){
  var all=root.querySelectorAll('*');
  for(var i=0;i<all.length;i++){
    var el=all[i];
    if(el.shadowRoot)walk(el.shadowRoot,ox,oy);
    if(el.tagName==='IFRAME'||el.tagName==='FRAME'){
      var inner=null;try{inner=el.contentDocument;}catch(e){}
      if(inner&&inner.documentElement){var f=el.getBoundingClientRect();walk(inner,ox+f.left+el.clientLeft,oy+f.top+el.clientTop);}
      continue;
    }
    if(el.tagName==='INPUT'&&(el.type||'').toLowerCase()==='password'){
      var b=el.getBoundingClientRect();
      if(b.width>0&&b.height>0)out.push([b.left+ox,b.top+oy,b.width,b.height]);
    }
  }
}
walk(document,0,0);
return JSON.stringify(out);
})()"#;

/// The page read into nodes, rects in pixels of the frame that shows `region` at `frame`.
pub fn nodes_from(read: &str, owner: TargetBinding, region: [f64; 4], frame: [u32; 2]) -> Result<Vec<AxNode>, String> {
    let v: Value = serde_json::from_str(read).map_err(|_| "the page's controls could not be read")?;
    let (sx, sy) = (frame[0] as f64 / region[2], frame[1] as f64 / region[3]);
    let text = |n: &Value, key: &str| n[key].as_str().filter(|s| !s.is_empty()).map(str::to_string);
    let mut dialogs: Vec<AxNode> = v["dialogs"]
        .as_array()
        .into_iter()
        .flatten()
        .map(|d| AxNode {
            role: "group".into(),
            title: text(d, "t"),
            enabled: true,
            owner: Some(owner),
            layer: Some("dialog".into()),
            dialog: true,
            children: text(d, "x")
                .into_iter()
                .map(|words| AxNode {
                    role: "text".into(),
                    title: Some(words),
                    enabled: true,
                    owner: Some(owner),
                    ..Default::default()
                })
                .collect(),
            ..Default::default()
        })
        .collect();
    let mut roots = Vec::new();
    for n in v["nodes"].as_array().into_iter().flatten() {
        let px =
            |key: &str, origin: f64, scale: f64| ((n[key].as_f64().unwrap_or(0.0) - origin) * scale).round() as i64;
        let size = |key: &str, scale: f64| (n[key].as_f64().unwrap_or(0.0) * scale).round() as i64;
        let node = AxNode {
            role: n["r"].as_str().unwrap_or("group").to_string(),
            title: text(n, "t"),
            label: text(n, "l"),
            placeholder: text(n, "p"),
            id: text(n, "i"),
            value: n["v"].as_str().map(str::to_string),
            enabled: n["e"].as_bool().unwrap_or(true),
            secure: n["s"].as_bool().unwrap_or(false),
            owner: Some(owner),
            rect: [
                px("x", region[0], sx),
                px("y", region[1], sy),
                size("w", sx),
                size("h", sy),
            ],
            ..Default::default()
        };
        match n["d"]
            .as_i64()
            .filter(|d| *d >= 0)
            .and_then(|d| dialogs.get_mut(d as usize))
        {
            Some(dialog) => dialog.children.push(node),
            None => roots.push(node),
        }
    }
    dialogs.extend(roots);
    Ok(dialogs)
}

struct DeskCapture {
    b: Shared,
    owner: TargetBinding,
}

fn view_bounds() -> [f64; 4] {
    [0.0, 0.0, VIEW[0] as f64, VIEW[1] as f64]
}

impl Capture for DeskCapture {
    fn refresh(&mut self) {
        // A browser that went away shows as no window: the session stops capturing.
        self.b.borrow_mut().refresh().ok();
    }
    fn displays(&self) -> Vec<DisplayInfo> {
        vec![DisplayInfo {
            id: 1,
            width_pt: VIEW[0] as f64,
            height_pt: VIEW[1] as f64,
            scale: 1.0,
            origin: [0.0, 0.0],
        }]
    }
    fn display_bounds(&self, display: u32) -> Option<[f64; 4]> {
        (display == 1).then(view_bounds)
    }
    fn windows(&self) -> Vec<WindowInfo> {
        vec![WindowInfo {
            owner: self.owner,
            rect: view_bounds(),
            on_screen: self.b.borrow().alive(),
        }]
    }
    fn grab(&mut self, _display: u32, plan: &CapturePlan) -> Result<Frame, String> {
        let mut b = self.b.borrow_mut();
        let masked = !plan.mask.is_empty();
        if masked {
            // Black boxes over the password fields, in the page, for this one picture.
            let boxes: Vec<String> = plan
                .mask
                .iter()
                .map(|r| {
                    format!(
                        "[{},{},{},{}]",
                        r[0] - MASK_PAD,
                        r[1] - MASK_PAD,
                        r[2] + 2.0 * MASK_PAD,
                        r[3] + 2.0 * MASK_PAD
                    )
                })
                .collect();
            b.eval(&format!(
                "(function(){{var h=document.createElement('div');h.id='jm-desk-mask';h.style.cssText='position:fixed;left:0;top:0;width:0;height:0;z-index:2147483647;pointer-events:none';\
                 [{}].forEach(function(r){{var d=document.createElement('div');d.style.cssText='position:fixed;background:#000;left:'+r[0]+'px;top:'+r[1]+'px;width:'+r[2]+'px;height:'+r[3]+'px';h.appendChild(d);}});\
                 document.documentElement.appendChild(h);return 1;}})()",
                boxes.join(",")
            ))
            .map_err(|e| format!("password fields could not be covered: {e}"))?;
        }
        let mut params = json!({ "format": "jpeg", "quality": 72, "optimizeForSpeed": true });
        let r = plan.region;
        if r != view_bounds() {
            params["clip"] = json!({ "x": r[0], "y": r[1], "width": r[2], "height": r[3], "scale": 1 });
        }
        let shot = b.call("Page.captureScreenshot", params);
        if masked {
            b.eval("(function(){var h=document.getElementById('jm-desk-mask');if(h)h.remove();return 1;})()")
                .ok();
        }
        let data = shot?;
        let jpeg = base64_decode(data["data"].as_str().ok_or("the desk's browser sent no picture")?)?;
        let (width, height) = jpeg_size(&jpeg).ok_or("the desk's browser sent a picture that could not be read")?;
        Ok(Frame {
            jpeg,
            width,
            height,
            owner: Some(self.owner),
        })
    }
}

struct DeskAx {
    b: Shared,
}

impl Accessibility for DeskAx {
    fn tree(&mut self, target: TargetBinding, region: [f64; 4], frame: [u32; 2]) -> Result<Vec<AxNode>, String> {
        let read = self.b.borrow_mut().eval(READ_PAGE)?;
        nodes_from(
            read.as_str().ok_or("the page's controls could not be read")?,
            target,
            region,
            frame,
        )
    }

    fn act(&mut self, _target: TargetBinding, element: &AxElement, action: &AxAction) -> Result<&'static str, String> {
        let mut b = self.b.borrow_mut();
        let (x, y) = (
            element.x as f64 + element.w as f64 / 2.0,
            element.y as f64 + element.h as f64 / 2.0,
        );
        match action {
            AxAction::Press => {
                click(&mut b, x, y, Button::Left, 1, 0)?;
                Ok("ax-press")
            }
            AxAction::Focus => {
                let done = b.eval(&format!("(function(){{{DEEP_AT} var el=deepAt({x},{y});if(!el||!el.focus)return false;el.focus();return true;}})()"))?;
                if done != Value::Bool(true) {
                    return Err("stale_target".into());
                }
                Ok("ax-focus")
            }
            AxAction::Insert(text) => {
                // As on Windows: the text goes after what the field holds.
                let ready = b.eval(&format!(
                    "(function(){{{DEEP_AT} var el=deepAt({x},{y});if(!el)return 'gone';\
                     if(el.tagName==='INPUT'&&(el.type||'').toLowerCase()==='password')return 'secure';\
                     var edits=el.isContentEditable||el.tagName==='TEXTAREA'||(el.tagName==='INPUT'&&!el.readOnly&&!el.disabled);\
                     if(!edits)return 'no';el.focus();\
                     try{{if(el.setSelectionRange){{var n=el.value.length;el.setSelectionRange(n,n);}}else{{var s=el.ownerDocument.getSelection();s.selectAllChildren(el);s.collapseToEnd();}}}}catch(e){{}}\
                     return 'ok';}})()"
                ))?;
                match ready.as_str() {
                    Some("ok") => {}
                    Some("secure") => {
                        return Err("bad_command: secure text fields are never read or typed by element".into());
                    }
                    Some("gone") => return Err("stale_target".into()),
                    _ => return Err("bad_command: element takes no text".into()),
                }
                b.call("Input.insertText", json!({ "text": text }))?;
                Ok("ax-insert")
            }
        }
    }

    fn focus(&mut self, _target: TargetBinding) -> Option<Focus> {
        let read = self
            .b
            .borrow_mut()
            .eval(
                "(function(){var el=document.activeElement;for(var i=0;i<10&&el&&el.shadowRoot&&el.shadowRoot.activeElement;i++)el=el.shadowRoot.activeElement;\
                 if(!el||el===document.body||el===document.documentElement)return '';\
                 var t=el.tagName,k=(el.type||'').toLowerCase();\
                 if(t==='INPUT'&&k==='password')return JSON.stringify({r:'securefield'});\
                 var r=t==='A'?'link':t==='BUTTON'||(t==='INPUT'&&/^(button|submit|reset)$/.test(k))?'button':t==='SELECT'?'combobox':\
                   t==='INPUT'&&k==='checkbox'?'checkbox':t==='INPUT'&&k==='radio'?'radio':t==='TEXTAREA'||t==='INPUT'||el.isContentEditable?'field':(el.getAttribute('role')||'group');\
                 var name=el.getAttribute('aria-label')||(r==='field'||r==='combobox'?(el.labels&&el.labels.length?el.labels[0].innerText:el.placeholder||''):(el.innerText||el.value||''));\
                 var d=el.closest('dialog[open],[role=dialog],[role=alertdialog],[aria-modal=true]');\
                 return JSON.stringify({r:r,t:(name||'').replace(/\\s+/g,' ').trim().slice(0,120),c:d?(d.innerText||'').replace(/\\s+/g,' ').trim().slice(0,200):'',i:el.id||'',m:t==='TEXTAREA'||el.isContentEditable});})()",
            )
            .ok()?;
        let v: Value = serde_json::from_str(read.as_str().filter(|s| !s.is_empty())?).ok()?;
        let role = v["r"].as_str()?.to_string();
        if role == "securefield" {
            return Some(Focus {
                role,
                ..Default::default()
            });
        }
        Some(Focus {
            role,
            title: v["t"].as_str().unwrap_or("").to_string(),
            context: v["c"].as_str().unwrap_or("").to_string(),
            id: v["i"].as_str().unwrap_or("").to_string(),
            multiline: v["m"].as_bool(),
        })
    }

    fn secure_fields(&mut self, _target: Option<TargetBinding>) -> Result<Vec<[f64; 4]>, String> {
        let read = self.b.borrow_mut().eval(SECURE_RECTS)?;
        let rects: Vec<[f64; 4]> = serde_json::from_str(read.as_str().ok_or("password fields could not be checked")?)
            .map_err(|_| "password fields could not be checked")?;
        Ok(rects)
    }
}

/// A key as the DevTools protocol names it.
#[derive(Debug, Clone, PartialEq)]
pub struct KeyDef {
    pub key: String,
    pub code: String,
    pub vk: u16,
    /// What the key types with no Ctrl, Alt or Windows key held.
    pub text: Option<String>,
    /// Its modifier bit (Alt 1, Ctrl 2, Meta 4, Shift 8), 0 for any other key.
    pub modifier: u8,
}

/// A planned key name as a protocol key. The names are the Windows client's
/// (`keys::virtual_key`), so a line means the same key on a desk as in Drive.
pub fn key_def(name: &str) -> Result<KeyDef, String> {
    let plain = |key: &str, code: &str, vk: u16| KeyDef {
        key: key.into(),
        code: code.into(),
        vk,
        text: None,
        modifier: 0,
    };
    let held = |key: &str, code: &str, vk: u16, bit: u8| KeyDef {
        modifier: bit,
        ..plain(key, code, vk)
    };
    Ok(match keys::virtual_key(name)? {
        Vk::NeedsLayout(c) => KeyDef {
            text: Some(c.to_string()),
            ..plain(&c.to_string(), "", 0)
        },
        Vk::Code(vk) => match vk {
            0x08 => plain("Backspace", "Backspace", 8),
            0x09 => plain("Tab", "Tab", 9),
            0x0D => KeyDef {
                text: Some("\r".into()),
                ..plain("Enter", "Enter", 13)
            },
            0x14 => plain("CapsLock", "CapsLock", 20),
            0x1B => plain("Escape", "Escape", 27),
            0x20 => KeyDef {
                text: Some(" ".into()),
                ..plain(" ", "Space", 32)
            },
            0x21 => plain("PageUp", "PageUp", 33),
            0x22 => plain("PageDown", "PageDown", 34),
            0x23 => plain("End", "End", 35),
            0x24 => plain("Home", "Home", 36),
            0x25 => plain("ArrowLeft", "ArrowLeft", 37),
            0x26 => plain("ArrowUp", "ArrowUp", 38),
            0x27 => plain("ArrowRight", "ArrowRight", 39),
            0x28 => plain("ArrowDown", "ArrowDown", 40),
            0x2E => plain("Delete", "Delete", 46),
            0x5B => held("Meta", "MetaLeft", 91, 4),
            0x5C => held("Meta", "MetaRight", 92, 4),
            0xA0 => held("Shift", "ShiftLeft", 16, 8),
            0xA1 => held("Shift", "ShiftRight", 16, 8),
            0xA2 => held("Control", "ControlLeft", 17, 2),
            0xA3 => held("Control", "ControlRight", 17, 2),
            0xA4 => held("Alt", "AltLeft", 18, 1),
            0xA5 => held("Alt", "AltRight", 18, 1),
            0x70..=0x7B => {
                let name = format!("F{}", vk - 0x6F);
                plain(&name, &name, vk)
            }
            0x30..=0x39 => {
                let c = (vk as u8 as char).to_string();
                KeyDef {
                    text: Some(c.clone()),
                    ..plain(&c, &format!("Digit{c}"), vk)
                }
            }
            0x41..=0x5A => {
                let upper = vk as u8 as char;
                let lower = upper.to_ascii_lowercase().to_string();
                KeyDef {
                    text: Some(lower.clone()),
                    ..plain(&lower, &format!("Key{upper}"), vk)
                }
            }
            _ => return Err(format!("unsupported key on a desk: {name}")),
        },
    })
}

fn button_name(b: Button) -> (&'static str, u8) {
    match b {
        Button::Left => ("left", 1),
        Button::Right => ("right", 2),
        Button::Middle => ("middle", 4),
    }
}

fn mouse(
    b: &mut Browser,
    kind: &str,
    at: (f64, f64),
    button: &str,
    buttons: u8,
    count: u32,
    modifiers: u8,
) -> Result<(), String> {
    let (x, y) = at;
    b.call(
        "Input.dispatchMouseEvent",
        json!({ "type": kind, "x": x, "y": y, "button": button, "buttons": buttons, "clickCount": count, "modifiers": modifiers }),
    )
    .map(|_| ())
}

fn click(b: &mut Browser, x: f64, y: f64, button: Button, count: u32, modifiers: u8) -> Result<(), String> {
    let (name, bit) = button_name(button);
    mouse(b, "mouseMoved", (x, y), "none", 0, 0, modifiers)?;
    for n in 1..=count {
        mouse(b, "mousePressed", (x, y), name, bit, n, modifiers)?;
        mouse(b, "mouseReleased", (x, y), name, 0, n, modifiers)?;
    }
    Ok(())
}

struct DeskInput {
    b: Shared,
    at: (f64, f64),
    buttons: u8,
    modifiers: u8,
    keys: Vec<String>,
    held_buttons: Vec<Button>,
    /// The button of the last press and how many presses ran together, for a double click.
    run: Option<(Button, u32)>,
}

impl DeskInput {
    fn key(&mut self, b: &mut Browser, name: &str, down: bool) -> Result<(), String> {
        let def = key_def(name)?;
        if def.modifier != 0 {
            if down {
                self.modifiers |= def.modifier;
            } else {
                self.modifiers &= !def.modifier;
            }
        }
        // The view has no browser buttons: back and forward are the page's history.
        if down && self.modifiers == 1 && matches!(def.vk, 37 | 39) {
            b.eval(if def.vk == 37 {
                "history.back(),1"
            } else {
                "history.forward(),1"
            })?;
            std::thread::sleep(Duration::from_millis(150));
            b.settle();
            return Ok(());
        }
        let shift_only = self.modifiers & !8 == 0;
        let text = def.text.as_ref().filter(|_| down && shift_only).map(|t| {
            if self.modifiers & 8 != 0 {
                t.to_uppercase()
            } else {
                t.clone()
            }
        });
        let kind = match (down, &text) {
            (true, Some(_)) => "keyDown",
            (true, None) => "rawKeyDown",
            (false, _) => "keyUp",
        };
        let mut params = json!({ "type": kind, "key": def.key, "code": def.code, "windowsVirtualKeyCode": def.vk, "modifiers": self.modifiers });
        if let Some(t) = text {
            params["text"] = json!(t);
            if def.vk != 13 {
                params["key"] = json!(t);
            }
        }
        b.call("Input.dispatchKeyEvent", params)?;
        let name = name.to_ascii_lowercase();
        if down {
            if !self.keys.contains(&name) {
                self.keys.push(name);
            }
        } else {
            self.keys.retain(|k| *k != name);
        }
        Ok(())
    }
}

impl Input for DeskInput {
    fn name(&self) -> &'static str {
        "desk"
    }

    fn post(
        &mut self,
        events: &[PlannedEvent],
        _mode: Mode,
        _target: Option<TargetBinding>,
    ) -> Result<&'static str, String> {
        let shared = self.b.clone();
        let mut b = shared.borrow_mut();
        // Every key name is checked before anything goes out.
        for e in events {
            if let PlannedEvent::KeyDown { key } | PlannedEvent::KeyUp { key } = e {
                key_def(key)?;
            }
        }
        for e in events {
            match e {
                PlannedEvent::MouseMove { x, y } => {
                    self.at = (*x, *y);
                    self.run = None;
                    let name = self.held_buttons.first().map_or("none", |b| button_name(*b).0);
                    mouse(&mut b, "mouseMoved", (*x, *y), name, self.buttons, 0, self.modifiers)?;
                }
                PlannedEvent::MouseDown { button } => {
                    let (name, bit) = button_name(*button);
                    let count = match self.run {
                        Some((last, n)) if last == *button => n + 1,
                        _ => 1,
                    };
                    self.run = Some((*button, count));
                    self.buttons |= bit;
                    if !self.held_buttons.contains(button) {
                        self.held_buttons.push(*button);
                    }
                    mouse(
                        &mut b,
                        "mousePressed",
                        self.at,
                        name,
                        self.buttons,
                        count,
                        self.modifiers,
                    )?;
                }
                PlannedEvent::MouseUp { button } => {
                    let (name, bit) = button_name(*button);
                    self.buttons &= !bit;
                    self.held_buttons.retain(|h| h != button);
                    let count = self.run.map_or(1, |(_, n)| n);
                    mouse(
                        &mut b,
                        "mouseReleased",
                        self.at,
                        name,
                        self.buttons,
                        count,
                        self.modifiers,
                    )?;
                }
                PlannedEvent::Scroll { dx, dy } => {
                    // The same sign as everywhere: dy > 0 moves down the page, in page pixels.
                    let clamp = |v: i64| v.clamp(-20_000, 20_000);
                    b.call(
                        "Input.dispatchMouseEvent",
                        json!({ "type": "mouseWheel", "x": self.at.0, "y": self.at.1, "deltaX": clamp(*dx), "deltaY": clamp(*dy), "modifiers": self.modifiers }),
                    )?;
                }
                PlannedEvent::KeyDown { key } => self.key(&mut b, key, true)?,
                PlannedEvent::KeyUp { key } => self.key(&mut b, key, false)?,
                PlannedEvent::Unicode { text } => {
                    // Line breaks and tabs as their keys, the rest as inserted text.
                    let mut run = String::new();
                    for ch in text.replace("\r\n", "\n").chars() {
                        if matches!(ch, '\n' | '\r' | '\t') {
                            if !run.is_empty() {
                                b.call("Input.insertText", json!({ "text": std::mem::take(&mut run) }))?;
                            }
                            let name = if ch == '\t' { "tab" } else { "return" };
                            self.key(&mut b, name, true)?;
                            self.key(&mut b, name, false)?;
                        } else {
                            run.push(ch);
                        }
                    }
                    if !run.is_empty() {
                        b.call("Input.insertText", json!({ "text": run }))?;
                    }
                }
                PlannedEvent::Sleep { ms } => std::thread::sleep(Duration::from_millis(*ms)),
            }
        }
        Ok("desk-events")
    }

    fn held(&self) -> Vec<String> {
        let mut out = self.keys.clone();
        out.extend(self.held_buttons.iter().map(|b| format!("mouse_{}", button_name(*b).0)));
        out
    }

    fn pointer(&self) -> Option<Point> {
        Some(Point {
            x: self.at.0,
            y: self.at.1,
        })
    }

    fn release_all(&mut self) -> Result<Vec<String>, String> {
        let released = self.held();
        let shared = self.b.clone();
        let mut b = shared.borrow_mut();
        for button in std::mem::take(&mut self.held_buttons) {
            let (name, bit) = button_name(button);
            self.buttons &= !bit;
            mouse(&mut b, "mouseReleased", self.at, name, self.buttons, 1, self.modifiers).ok();
        }
        for key in self.keys.clone().into_iter().rev() {
            self.key(&mut b, &key, false).ok();
        }
        self.keys.clear();
        self.modifiers = 0;
        Ok(released)
    }

    fn open(&mut self, target: &OpenTarget, _front: bool) -> Result<&'static str, String> {
        match target {
            OpenTarget::Link { url } => {
                self.b.borrow_mut().navigate(url)?;
                Ok("desk-navigate")
            }
            _ => Err("open_unavailable: a desk opens links only".into()),
        }
    }
}

struct DeskProbe {
    b: Shared,
    owner: TargetBinding,
}

impl ProcessProbe for DeskProbe {
    fn start_time(&self, pid: u32) -> Option<u64> {
        (pid == self.owner.pid && self.b.borrow().alive()).then_some(self.owner.start_time)
    }
    fn frontmost(&self) -> Option<TargetBinding> {
        Some(self.owner)
    }
}

/// The backends of a desk and the browser they are bound to.
pub fn backends(endpoint: &str) -> Result<(Backends, TargetBinding), String> {
    let mut browser = Browser::connect(endpoint)?;
    let owner = TargetBinding {
        pid: browser.pid(),
        // The connection is the instance: when it closes, the binding is gone.
        start_time: 1,
    };
    let b: Shared = Rc::new(RefCell::new(browser));
    Ok((
        Backends {
            capture: Box::new(DeskCapture { b: b.clone(), owner }),
            ax: Box::new(DeskAx { b: b.clone() }),
            input: Box::new(DeskInput {
                b: b.clone(),
                at: (VIEW[0] as f64 / 2.0, VIEW[1] as f64 / 2.0),
                buttons: 0,
                modifiers: 0,
                keys: Vec::new(),
                held_buttons: Vec::new(),
                run: None,
            }),
            probe: Box::new(DeskProbe { b, owner }),
        },
        owner,
    ))
}

/// Standard base64, as the browser sends a picture.
pub fn base64_decode(text: &str) -> Result<Vec<u8>, String> {
    let mut out = Vec::with_capacity(text.len() * 3 / 4);
    let (mut acc, mut bits) = (0u32, 0u8);
    for c in text.bytes() {
        let v = match c {
            b'A'..=b'Z' => c - b'A',
            b'a'..=b'z' => c - b'a' + 26,
            b'0'..=b'9' => c - b'0' + 52,
            b'+' => 62,
            b'/' => 63,
            b'=' | b'\n' | b'\r' => continue,
            _ => return Err("the desk's browser sent a picture that could not be read".into()),
        };
        acc = (acc << 6) | v as u32;
        bits += 6;
        if bits >= 8 {
            bits -= 8;
            out.push((acc >> bits) as u8);
            acc &= (1 << bits) - 1;
        }
    }
    Ok(out)
}

/// Width and height of a JPEG, from its frame header.
pub fn jpeg_size(jpeg: &[u8]) -> Option<(u32, u32)> {
    if jpeg.len() < 4 || jpeg[0] != 0xFF || jpeg[1] != 0xD8 {
        return None;
    }
    let mut i = 2;
    while i + 9 < jpeg.len() {
        if jpeg[i] != 0xFF {
            i += 1;
            continue;
        }
        let marker = jpeg[i + 1];
        if marker == 0xFF {
            i += 1;
            continue;
        }
        // Start-of-frame markers, but not DHT (C4), JPG (C8) or DAC (CC).
        if (0xC0..=0xCF).contains(&marker) && !matches!(marker, 0xC4 | 0xC8 | 0xCC) {
            let h = u32::from(jpeg[i + 5]) << 8 | u32::from(jpeg[i + 6]);
            let w = u32::from(jpeg[i + 7]) << 8 | u32::from(jpeg[i + 8]);
            return (w > 0 && h > 0).then_some((w, h));
        }
        if matches!(marker, 0xD0..=0xD9 | 0x01) {
            i += 2;
            continue;
        }
        let len = usize::from(jpeg[i + 2]) << 8 | usize::from(jpeg[i + 3]);
        i += 2 + len.max(2);
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    const OWNER: TargetBinding = TargetBinding { pid: 7, start_time: 1 };

    #[test]
    fn a_desk_is_a_browser_on_this_computer_only() {
        assert_eq!(
            check_endpoint("ws://127.0.0.1:9222/devtools/browser/0a1b-2c3d").unwrap(),
            SocketAddr::from(([127, 0, 0, 1], 9222))
        );
        for bad in [
            "ws://localhost:9222/devtools/browser/a",
            "ws://10.0.0.5:9222/devtools/browser/a",
            "wss://127.0.0.1:9222/devtools/browser/a",
            "ws://127.0.0.1:9222/devtools/page/a",
            "ws://127.0.0.1:0/devtools/browser/a",
            "ws://127.0.0.1:9222/devtools/browser/",
            "ws://127.0.0.1:9222/devtools/browser/a/../b",
            "ws://127.0.0.1:9222@evil.example/devtools/browser/a",
            "ws://127.0.0.1:99999/devtools/browser/a",
            "",
        ] {
            assert!(check_endpoint(bad).is_err(), "{bad:?}");
        }
    }

    #[test]
    fn a_page_read_becomes_nodes_with_dialogs_on_top_and_passwords_marked() {
        let read = r#"{"nodes":[
            {"r":"button","t":"Search","e":true,"i":"go","x":100,"y":50,"w":80,"h":30,"d":-1},
            {"r":"field","t":"","l":"Name","p":"Your name","v":"Ada","e":true,"x":10,"y":10,"w":200,"h":24,"d":-1},
            {"r":"field","s":true,"x":10,"y":40,"w":200,"h":24,"d":-1},
            {"r":"button","t":"OK","e":true,"x":300,"y":300,"w":60,"h":30,"d":0}],
            "dialogs":[{"t":"Delete report?","x":"Delete report? This cannot be undone. OK"}]}"#;
        let nodes = nodes_from(read, OWNER, [0.0, 0.0, 1280.0, 800.0], [640, 400]).unwrap();
        assert!(
            nodes[0].dialog && nodes[0].layer.as_deref() == Some("dialog"),
            "the dialog comes first"
        );
        assert_eq!(nodes[0].title.as_deref(), Some("Delete report?"));
        assert_eq!(nodes[0].children.last().unwrap().title.as_deref(), Some("OK"));
        let search = nodes.iter().find(|n| n.title.as_deref() == Some("Search")).unwrap();
        assert_eq!(search.rect, [50, 25, 40, 15], "page pixels scale to frame pixels");
        assert_eq!(search.id.as_deref(), Some("go"));
        let name = nodes.iter().find(|n| n.label.as_deref() == Some("Name")).unwrap();
        assert_eq!(
            (name.placeholder.as_deref(), name.value.as_deref()),
            (Some("Your name"), Some("Ada"))
        );
        let secret = nodes.iter().find(|n| n.secure).unwrap();
        assert_eq!(
            (secret.title.as_ref(), secret.value.as_ref()),
            (None, None),
            "a password field carries nothing but its place"
        );
        assert!(nodes.iter().all(|n| n.owner == Some(OWNER)));
        let (table, _) = freefall_client_core::privacy::element_table(&nodes, OWNER, [640, 400]);
        assert!(table.iter().all(|e| e.title.as_deref() != Some("")), "no empty names");
        assert_eq!(
            table.iter().filter(|e| e.role == "field").count(),
            1,
            "the password field is never listed"
        );
        let ok = table.iter().find(|e| e.title.as_deref() == Some("OK")).unwrap();
        assert!(
            ok.dialog.as_deref().unwrap().contains("cannot be undone"),
            "the gate reads OK under its question"
        );
        assert!(nodes_from("not json", OWNER, [0.0, 0.0, 1.0, 1.0], [1, 1]).is_err());
    }

    #[test]
    fn key_names_mean_the_same_keys_as_in_drive() {
        let enter = key_def("return").unwrap();
        assert_eq!(
            (enter.key.as_str(), enter.vk, enter.text.as_deref()),
            ("Enter", 13, Some("\r"))
        );
        assert_eq!(key_def("ctrl").unwrap().modifier, 2);
        assert_eq!(key_def("shift").unwrap().modifier, 8);
        assert_eq!(key_def("alt").unwrap().modifier, 1);
        assert_eq!(key_def("cmd").unwrap().modifier, 4);
        let a = key_def("A").unwrap();
        assert_eq!(
            (a.key.as_str(), a.code.as_str(), a.vk, a.text.as_deref()),
            ("a", "KeyA", 65, Some("a"))
        );
        assert_eq!(key_def("7").unwrap().code, "Digit7");
        assert_eq!(key_def("f5").unwrap().key, "F5");
        assert_eq!(key_def("pagedown").unwrap().vk, 34);
        assert_eq!(key_def("/").unwrap().text.as_deref(), Some("/"));
        assert!(key_def("delete").is_err(), "the ambiguous key is refused as everywhere");
        assert!(key_def("volumeup").is_err());
        assert!(key_def("nosuchkey").is_err());
    }

    #[test]
    fn pictures_decode_and_give_their_size() {
        assert_eq!(base64_decode("aGVsbG8gZGVzaw==").unwrap(), b"hello desk");
        assert_eq!(base64_decode("aGk=").unwrap(), b"hi");
        assert!(base64_decode("a*b").is_err());
        // SOI, an APP0 segment, then SOF0 for 1280 x 800.
        let mut jpeg = vec![0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x04, 0x00, 0x00];
        jpeg.extend([
            0xFF, 0xC0, 0x00, 0x11, 0x08, 0x03, 0x20, 0x05, 0x00, 0x03, 0x01, 0x22, 0x00,
        ]);
        assert_eq!(jpeg_size(&jpeg), Some((1280, 800)));
        assert_eq!(jpeg_size(b"not a jpeg"), None);
        assert_eq!(jpeg_size(&[0xFF, 0xD8, 0xFF, 0xD9]), None);
    }
}
