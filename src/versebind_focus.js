// HARDWARE/DESKTOP-SPECIFIC (4 of 4 places; see CUSTOMIZING.md): this is a KWin script, so it only works on
// KDE Plasma. Other desktops need their own way to report the focused window (GNOME: a Shell extension;
// Hyprland and sway: their IPC) to the engine's D-Bus method org.versebind.Engine.Report.
// VerseBind focus reporter. Loaded into KWin by the VerseBind engine while it runs,
// and unloaded when it stops. Nothing is installed into KWin's settings.
// It also puts VerseBind's own window back where it was left (apps can't place
// their own windows on Wayland; KWin scripts can), and, only if that setting is on,
// brings Star Citizen to the front after an activity switch (R52).
var LOAD = Date.now();
var seq = 0;
var ENGINE = ["org.versebind.Engine", "/Engine", "org.versebind.Engine"];
function info(w) {
    if (!w) return { none: true };
    var o = {};
    try { o.caption = String(w.caption); } catch (e) {}
    try { o.resourceClass = String(w.resourceClass); } catch (e) {}
    try { o.resourceName = String(w.resourceName); } catch (e) {}
    try { o.pid = w.pid; } catch (e) {}
    try { o.desktopWindow = w.desktopWindow; } catch (e) {}
    try { o.id = String(w.internalId); } catch (e) {}
    return o;
}
function send(obj) {
    seq += 1;
    obj.load = LOAD;
    obj.seq = seq;
    try { callDBus(ENGINE[0], ENGINE[1], ENGINE[2], "Report", JSON.stringify(obj)); } catch (e) {}
}
function report(kind, w) {
    send({ kind: kind, w: info(w) });
}

// ---- VerseBind's own window: reopen where it was left ----
function isVerseBind(w) {
    // Only the main window. VerseBind's dialogs (Change..., Quit, the anti-AFK question) have the same
    // name; stretching or saving those was a bug (Nov 20: the Sprint keys dialog opened full height).
    try {
        if (String(w.resourceClass).toLowerCase() !== "versebind") return false;
        if (w.transient || w.dialog || w.modal) return false;
        if (w.transientFor) return false;
        return true;
    } catch (e) { return false; }
}
function onScreen(x, y) {
    try {
        var s = workspace.screens;
        for (var i = 0; i < s.length; i++) {
            var g = s[i].geometry;
            if (x >= g.x && y >= g.y && x < g.x + g.width && y < g.y + g.height) return true;
        }
        return false;
    } catch (e) { return true; }
}
function savePlace(w) {
    try {
        var g = w.frameGeometry;
        send({ kind: "place", w: info(w),
               place: { x: Math.round(g.x), y: Math.round(g.y), w: Math.round(g.width), h: Math.round(g.height) } });
    } catch (e) {}
}
function restorePlace(w) {
    try {
        callDBus(ENGINE[0], ENGINE[1], ENGINE[2], "WindowPlace", function (s) {
            try {
                var p = JSON.parse(s);
                if (p && typeof p.x === "number" && typeof p.y === "number") {
                    if (onScreen(p.x + 40, p.y + 20)) {
                        var g = w.frameGeometry;
                        w.frameGeometry = { x: p.x, y: p.y, width: g.width, height: g.height };
                        send({ kind: "placed", w: info(w), place: { x: p.x, y: p.y } });
                        settle[String(w.internalId)] = { x: p.x, y: p.y, until: Date.now() + SETTLE_MS, tries: 0 };
                    } else {
                        send({ kind: "place-offscreen", w: info(w), place: { x: p.x, y: p.y } });
                    }
                }
            } catch (e) {}
        });
    } catch (e) {}
}
// ---- Just after reopening, KDE can still place the window itself (centred), on top of the spot
// it was just put back to: when it opens while VerseBind is already running (after the X, and at
// login). For a few seconds, put it back again if anything but the user moves it (Nov 22).
var SETTLE_MS = 4000;
var settle = {};        // window id -> { x, y, until, tries }
function settleCheck(w, why) {
    var id = String(w.internalId);
    var s = settle[id];
    if (!s) return false;
    if (Date.now() > s.until || s.tries >= 5) { delete settle[id]; return false; }
    try { if (w.move || w.resize) { delete settle[id]; return false; } } catch (e) {}
    var g = w.frameGeometry;
    if (Math.round(g.x) === s.x && Math.round(g.y) === s.y) return false;
    s.tries += 1;
    setGeom(w, s.x, s.y, g.width, g.height);
    send({ kind: "placed", w: info(w), place: { x: s.x, y: s.y }, again: why });
    return true;
}
// ---- Settings page: full height on its monitor (Nov 18) ----
// The window stretches itself (apps may set their size on Wayland, not their spot). When the
// engine says it is stretched for Settings, this moves it to the top of the monitor it is on and
// fits it to the space above the panel; when it shrinks back, it goes back to where it was.
var tall = {};          // window id -> { y: where its top was before }
var fitting = false;
function maxArea(w) {
    try {
        var opt = (typeof KWin !== "undefined" && KWin.MaximizeArea !== undefined) ? KWin.MaximizeArea : 2;
        return workspace.clientArea(opt, w);
    } catch (e) { return null; }
}
function setGeom(w, x, y, width, height) {
    fitting = true;
    try { w.frameGeometry = { x: x, y: y, width: width, height: height }; } catch (e) {}
    fitting = false;
    try { lastY[String(w.internalId)] = Math.round(w.frameGeometry.y); } catch (e) {}
}
function rect(r) {
    try { return [Math.round(r.x), Math.round(r.y), Math.round(r.width), Math.round(r.height)].join(","); }
    catch (e) { return "?"; }
}
var DBG_KEEP = { "no-area": 1, "connect-failed": 1 };      // only problems reach the log (Nov 18)
function dbg(step, w, extra) {
    if (!DBG_KEEP[step]) return;
    var o = { kind: "tall-debug", step: step };
    try { o.g = rect(w.frameGeometry); } catch (e) {}
    try { o.a = rect(maxArea(w)); } catch (e) {}
    try { o.saved = tall[String(w.internalId)] ? tall[String(w.internalId)].y : null; } catch (e) {}
    if (extra) for (var k in extra) o[k] = extra[k];
    send(o);
}
var lastY = {};          // window id -> its top as last seen, kept as it changes
function onGeometry(w, old) {
    if (fitting) return;
    var id = String(w.internalId);
    // Where the window was just BEFORE this change: KDE moves a grown window up by itself, so by the
    // time the script looks it is already at the top (Nov 18 on the PC). Use the old spot instead.
    var before = (old && old.y !== undefined) ? Math.round(old.y) : lastY[id];
    lastY[id] = Math.round(w.frameGeometry.y);
    try { if (w.move || w.resize) { dbg("skip-drag", w); return; } } catch (e) {}
    if (settleCheck(w, "moved by KDE")) return;
    var startY = (before !== undefined) ? before : Math.round(w.frameGeometry.y);
    try {
        callDBus(ENGINE[0], ENGINE[1], ENGINE[2], "WindowTall", function (on) {
            try {
                var a = maxArea(w);
                if (!a) { dbg("no-area", w); return; }
                var g = w.frameGeometry;
                if (String(on) === "1" || tall[id]) dbg("seen", w, { on: String(on), startY: startY });
                if (String(on) === "1") {
                    if (!tall[id]) tall[id] = { y: startY };
                    if (Math.round(g.y) !== Math.round(a.y) || Math.round(g.height) !== Math.round(a.height)) {
                        setGeom(w, g.x, a.y, g.width, a.height);
                        dbg("stretched", w);
                    }
                } else if (tall[id]) {
                    // KWin can report a change just before the window shrinks: wait for the real shrink
                    // (Nov 18 on the PC), or the old spot looks off screen and the top stays put.
                    if (Math.round(g.height) >= Math.round(a.height) - 2) { dbg("wait-shrink", w); return; }
                    var y = tall[id].y;
                    delete tall[id];
                    if (y + g.height > a.y + a.height) y = a.y + a.height - g.height;
                    if (y < a.y) y = a.y;
                    setGeom(w, g.x, y, g.width, g.height);
                    dbg("put-back", w, { to: y });
                }
            } catch (e) {}
        });
    } catch (e) {}
}

var watched = [];
function watchVerseBind(w) {
    if (!isVerseBind(w) || watched.indexOf(w) >= 0) return;
    watched.push(w);
    try { w.interactiveMoveResizeFinished.connect(function () { delete settle[String(w.internalId)]; savePlace(w); }); }
    catch (e) {}
    try { w.windowShown.connect(function () { settleCheck(w, "shown"); }); } catch (e) {}
    try { lastY[String(w.internalId)] = Math.round(w.frameGeometry.y); } catch (e) {}
    try { w.frameGeometryChanged.connect(function (old) { onGeometry(w, old); }); dbg("watching", w); }
    catch (e) { send({ kind: "tall-debug", step: "connect-failed", err: String(e) }); }
    restorePlace(w);
}
function onAdded(w) {
    if (isVerseBind(w)) { watchVerseBind(w); return; }
    // On Wayland the window's name can arrive a moment after the window itself.
    try { w.windowClassChanged.connect(function () { watchVerseBind(w); }); } catch (e) {}
}

// ---- R52: bring Star Citizen to the front after an activity switch (setting, off by default) ----
// The engine answers with the game's window class when the setting is on and the game is
// running, or "" otherwise. It answers after a short pause so KWin has finished the switch.
var switchNo = 0;
function inActivity(w, act) {
    try {
        var acts = w.activities;
        if (!acts || acts.length === 0) return true;          // on all activities
        for (var i = 0; i < acts.length; i++) if (String(acts[i]) === String(act)) return true;
        return false;
    } catch (e) { return false; }
}
function bringGameFront() {
    switchNo += 1;
    var mine = switchNo;
    try {
        callDBus(ENGINE[0], ENGINE[1], ENGINE[2], "BringFront", String(workspace.currentActivity), function (cls) {
            try {
                cls = String(cls || "").toLowerCase();
                if (!cls || mine !== switchNo) return;            // setting off, or another switch since
                var act = workspace.currentActivity;
                var front = workspace.activeWindow;
                if (front && String(front.resourceClass).toLowerCase() === cls) return;   // already in front
                var all = workspace.windowList();
                for (var i = 0; i < all.length; i++) {
                    var w = all[i];
                    if (String(w.resourceClass).toLowerCase() !== cls) continue;
                    if (w.minimized || !inActivity(w, act)) continue;
                    workspace.activeWindow = w;
                    report("brought-front", w);
                    return;
                }
                send({ kind: "bring-front-none" });
            } catch (e) {}
        });
    } catch (e) {}
}

// ---- 1.5.1 (Dec 1): which apps have a window open, for Status > Right now > Application ----
function reportWindows(gone) {
    try {
        var all = workspace.windowList();
        var names = [];
        for (var i = 0; i < all.length; i++) {
            var w = all[i];
            if (w === gone) continue;
            try { if (w.desktopWindow || w.dock || w.specialWindow) continue; } catch (e) {}
            var c = "";
            try { c = String(w.resourceClass); } catch (e) {}
            if (c && names.indexOf(c) < 0) names.push(c);
        }
        send({ kind: "windows", list: names });
    } catch (e) {}
}

var p6 = (workspace.windowActivated !== undefined);
report(p6 ? "startup-plasma6" : "startup-plasma5", p6 ? workspace.activeWindow : workspace.activeClient);
if (p6) {
    workspace.windowActivated.connect(function (w) {
        try { if (w && isVerseBind(w)) settleCheck(w, "activated"); } catch (e) {}
        report("activated", w);
    });
    workspace.windowRemoved.connect(function (w) {
        if (isVerseBind(w)) {
            savePlace(w);
            var i = watched.indexOf(w);
            if (i >= 0) watched.splice(i, 1);
        }
        report("removed", w);
        reportWindows(w);
    });
    workspace.windowAdded.connect(onAdded);
    workspace.windowAdded.connect(function (w) {
        reportWindows(null);
        // On Wayland the window's name can arrive a moment after the window itself
        try { w.windowClassChanged.connect(function () { reportWindows(null); }); } catch (e) {}
    });
    reportWindows(null);
    try {
        workspace.currentActivityChanged.connect(function (a) {
            report("activity", workspace.activeWindow);
            bringGameFront();
        });
    } catch (e) {}
    try {
        var all = workspace.windowList();
        // At login the window can open just before this script starts: put it back too.
        for (var i = 0; i < all.length; i++) watchVerseBind(all[i]);
    } catch (e) {}
} else {
    workspace.clientActivated.connect(function (w) { report("activated", w); });
    workspace.clientRemoved.connect(function (w) { report("removed", w); });
}
