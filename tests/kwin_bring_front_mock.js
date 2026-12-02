// R52 in a mock KWin: after an activity switch the focus script brings the game forward
// once, only when the engine says so, only if the game's window is in the new activity.
// Run: node tests/kwin_bring_front_mock.js
const fs = require("fs");
const path = require("path");
const src = fs.readFileSync(path.join(__dirname, "..", "src", "versebind_focus.js"), "utf8");
let pass = 0, fail = 0;
function check(name, ok, detail) {
    if (ok) pass++; else fail++;
    console.log((ok ? "PASS " : "FAIL ") + name + (detail ? "  [" + detail + "]" : ""));
}
function signal() { const fns = []; return { connect: f => fns.push(f), fire: (...a) => fns.forEach(f => f(...a)) }; }

function run(engineAnswer, windows, current, activeClass) {
    const reports = [];
    const ws = {
        windowActivated: signal(), windowRemoved: signal(), windowAdded: signal(), currentActivityChanged: signal(),
        currentActivity: current, screens: [], _active: null,
        windowList: () => windows,
        get activeWindow() { return this._active; },
        set activeWindow(w) { this._active = w; reports.push({ kind: "SET", cls: w.resourceClass }); },
    };
    ws._active = windows.find(w => w.resourceClass === activeClass) || null;
    let pending = [];
    function callDBus(svc, p, iface, method, ...args) {
        if (method === "Report") { reports.push(JSON.parse(args[0])); return; }
        if (method === "BringFront") { const cb = args[1]; pending.push(() => cb(engineAnswer)); return; }
        if (method === "WindowPlace") { return; }
    }
    new Function("workspace", "callDBus", src)(ws, callDBus);
    return { ws, reports, flush: () => { const p = pending; pending = []; p.forEach(f => f()); }, };
}
const GAME = { resourceClass: "starcitizen.exe", activities: ["gaming"], minimized: false, internalId: "g" };
const FOX = { resourceClass: "firefox", activities: ["gaming"], minimized: false, internalId: "f" };

let m = run("starcitizen.exe", [FOX, GAME], "gaming", "firefox");
m.ws.currentActivityChanged.fire("gaming");
m.flush();
check("setting on, game in this activity: brought to the front once",
      m.reports.filter(r => r.kind === "SET").length === 1 && m.ws.activeWindow === GAME);
check("reported to the engine", m.reports.some(r => r.kind === "brought-front"));

m = run("", [FOX, GAME], "gaming", "firefox");
m.ws.currentActivityChanged.fire("gaming"); m.flush();
check("setting off (engine answers nothing): nothing happens", !m.reports.some(r => r.kind === "SET"));

m = run("starcitizen.exe", [FOX, GAME], "main", "firefox");
m.ws.currentActivityChanged.fire("main"); m.flush();
check("game not in this activity: no other window touched", !m.reports.some(r => r.kind === "SET") &&
      m.reports.some(r => r.kind === "bring-front-none"));

m = run("starcitizen.exe", [FOX, Object.assign({}, GAME, { minimized: true })], "gaming", "firefox");
m.ws.currentActivityChanged.fire("gaming"); m.flush();
check("game minimised: left alone", !m.reports.some(r => r.kind === "SET"));

m = run("starcitizen.exe", [FOX, GAME], "gaming", "firefox");
m.ws.currentActivityChanged.fire("gaming");
m.ws.currentActivity = "main";
m.ws.currentActivityChanged.fire("main");       // switched again before the answer came
m.flush();
check("a second switch before the answer: only the latest one acts (once)",
      m.reports.filter(r => r.kind === "SET").length === 0 &&
      m.reports.filter(r => r.kind === "bring-front-none").length === 1);

m = run("starcitizen.exe", [FOX, GAME], "gaming", "starcitizen.exe");
m.ws.currentActivityChanged.fire("gaming"); m.flush();
check("game already in front: nothing to do", !m.reports.some(r => r.kind === "SET"));

m = run("starcitizen.exe", [FOX, Object.assign({}, GAME, { activities: [] })], "main", "firefox");
m.ws.currentActivityChanged.fire("main"); m.flush();
check("game on all activities: brought forward", m.ws.activeWindow && m.ws.activeWindow.resourceClass === "starcitizen.exe");

m = run("starcitizen.exe", [FOX, GAME], "gaming", "firefox");
m.ws.windowActivated.fire(FOX); m.flush();
check("an ordinary focus change (no activity switch) never brings it forward", !m.reports.some(r => r.kind === "SET"));

console.log("\n" + pass + " passed, " + fail + " failed");
process.exit(fail ? 1 : 0);
