// Settings page at full height, in a mock KWin: when the engine says the window is stretched,
// the focus script moves it to the top of its monitor and fits it above the panel; when it
// shrinks back it goes back where it was. Run: node tests/kwin_tall_mock.js
const fs = require("fs");
const path = require("path");
const src = fs.readFileSync(path.join(__dirname, "..", "src", "versebind_focus.js"), "utf8");
let pass = 0, fail = 0;
function check(name, ok, detail) {
    if (ok) pass++; else fail++;
    console.log((ok ? "PASS " : "FAIL ") + name + (detail ? "  [" + detail + "]" : ""));
}
function signal() { const fns = []; return { connect: f => fns.push(f), fire: (...a) => fns.forEach(f => f(...a)) }; }

// two monitors: left 1920x1080 (panel 44 px at the bottom), right 3440x1440 (panel 44 px)
const AREAS = [{ x: 0, y: 0, width: 1920, height: 1036 }, { x: 1920, y: 0, width: 3440, height: 1396 }];
function makeWin(x, y, w, h) {
    const win = { resourceClass: "versebind", internalId: "vb", pid: 5, move: false, resize: false,
                  interactiveMoveResizeFinished: signal(), frameGeometryChanged: signal(), windowClassChanged: signal(),
                  _g: { x, y, width: w, height: h }, sets: 0 };
    Object.defineProperty(win, "frameGeometry", {
        get() { return Object.assign({}, this._g); },
        set(g) { this._g = Object.assign({}, g); this.sets++; this.frameGeometryChanged.fire(); },
    });
    win.client = (w2, h2) => {                         // the app resizes itself
        const old = Object.assign({}, win._g);
        win._g.width = w2; win._g.height = h2;
        if (win.kdeClamps) {                             // KDE keeps a grown window on its screen (seen Nov 18)
            const a = AREAS.find(r => win._g.x + w2 / 2 >= r.x && win._g.x + w2 / 2 < r.x + r.width);
            if (win._g.y + h2 > a.y + a.height) win._g.y = Math.max(a.y, a.y + a.height - h2);
        }
        win.frameGeometryChanged.fire(old);
    };
    return win;
}
function run(win) {
    const reports = [];
    let tallOn = "0";
    const ws = {
        windowActivated: signal(), windowRemoved: signal(), windowAdded: signal(), currentActivityChanged: signal(),
        screens: AREAS.map(a => ({ geometry: a })), activeWindow: null, windowList: () => [win],
        clientArea: (opt, w) => {
            const cx = w.frameGeometry.x + w.frameGeometry.width / 2;
            return Object.assign({}, AREAS.find(a => cx >= a.x && cx < a.x + a.width) || AREAS[0]);
        },
    };
    let pending = [];
    function callDBus(svc, p, iface, method, ...args) {
        if (method === "Report") { reports.push(JSON.parse(args[0])); return; }
        if (method === "WindowTall") { const cb = args[0]; pending.push(() => cb(tallOn)); return; }
        if (method === "WindowPlace") { return; }
    }
    globalThis.KWin = { MaximizeArea: 2 };
    new Function("workspace", "callDBus", src)(ws, callDBus);
    const flush = () => { while (pending.length) { const p = pending; pending = []; p.forEach(f => f()); } };
    return { ws, reports, flush, setTall: v => { tallOn = v ? "1" : "0"; } };
}

// right monitor, window at (2400, 300) 960 x 600
let w = makeWin(2400, 300, 960, 600);
let m = run(w);
m.flush();
m.setTall(true); w.client(960, 1440); m.flush();
let g = w.frameGeometry;
check("stretched on the right monitor: top of the monitor, full height above the panel",
      g.y === 0 && g.height === 1396 && g.x === 2400, JSON.stringify(g));
check("nothing logged when it works", !m.reports.some(r => r.kind === "tall-debug"));
m.setTall(false); w.client(960, 600); m.flush();
g = w.frameGeometry;
check("back to normal: same spot as before, normal height", g.y === 300 && g.height === 600 && g.x === 2400,
      JSON.stringify(g));

// left monitor
w = makeWin(100, 200, 960, 600); m = run(w); m.flush();
m.setTall(true); w.client(960, 1080); m.flush();
g = w.frameGeometry;
check("left monitor: its own height (1036 above the panel)", g.y === 0 && g.height === 1036, JSON.stringify(g));
m.setTall(false); w.client(960, 600); m.flush();
check("left monitor: back where it was", w.frameGeometry.y === 200);

// engine says not tall: a resize by the app alone doesn't move it
w = makeWin(100, 200, 960, 600); m = run(w); m.flush();
w.client(960, 900); m.flush();
check("not stretched for Settings: the script leaves it alone", w.frameGeometry.y === 200 && w.sets === 0);

// The user dragging the window is never fought
w = makeWin(100, 200, 960, 600); m = run(w); m.flush();
m.setTall(true); w.resize = true; w.client(960, 1080); m.flush();
check("while the user drags an edge: left alone", w.frameGeometry.y === 200 && w.sets === 0);

// the old spot would put the bottom below the screen: kept on screen
w = makeWin(100, 900, 960, 600); m = run(w); m.flush();
m.setTall(true); w.client(960, 1080); m.flush();
m.setTall(false); w.client(960, 600); m.flush();
g = w.frameGeometry;
check("back to normal but kept on the monitor", g.y + g.height <= 1036 && g.y >= 0, JSON.stringify(g));

// Nov 18 on the PC: KWin reports a change while the window is still full height, just before it shrinks.
// The script must wait for the real shrink and then put it back where it was.
w = makeWin(2400, 300, 960, 600); m = run(w); m.flush();
m.setTall(true); w.client(960, 1440); m.flush();
m.setTall(false);
w.frameGeometryChanged.fire();            // early report, still 1396 high
m.flush();
w.client(960, 600); m.flush();            // the real shrink
g = w.frameGeometry;
check("an early report before the shrink: still goes back to its spot", g.y === 300 && g.height === 600,
      JSON.stringify(g));

// Nov 18 on the PC (log): left monitor at y 360, window at (444, 553). KDE itself moved the grown
// window to the top before the script saw it; the script must still remember 553.
const LEFT_LOW = { x: 0, y: 360, width: 1920, height: 1080 };
AREAS[0] = LEFT_LOW;
w = makeWin(444, 553, 960, 493); w.kdeClamps = true; m = run(w); m.flush();
m.setTall(true); w.client(960, 1080); m.flush();
check("PC case: stretched to the top of the left monitor", w.frameGeometry.y === 360 && w.frameGeometry.height === 1080,
      JSON.stringify(w.frameGeometry));
m.setTall(false); w.client(960, 493); m.flush();
check("PC case: back to (444, 553)", w.frameGeometry.y === 553 && w.frameGeometry.x === 444,
      JSON.stringify(w.frameGeometry));

console.log("\n" + pass + " passed, " + fail + " failed");
process.exit(fail ? 1 : 0);
