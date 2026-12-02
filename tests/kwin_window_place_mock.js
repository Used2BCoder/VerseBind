const fs = require("fs");
function sig() { const l = []; return { connect: f => l.push(f), emit: (...a) => l.forEach(f => f(...a)) }; }
function win(cls, x, y) { return { resourceClass: cls, caption: cls, pid: 1, internalId: cls + x + Math.random(),
  frameGeometry: { x, y, width: 760, height: 600 }, interactiveMoveResizeFinished: sig(), windowClassChanged: sig() }; }
const screens = [{ geometry: { x: 0, y: 0, width: 1920, height: 1080 } }, { geometry: { x: 1920, y: 0, width: 3440, height: 1440 } }];
function load(existing) {
  const sent = [];
  global.callDBus = (s, p, i, method, arg) => { if (method === "WindowPlace") arg(JSON.stringify({ x: 4432, y: 112, w: 760, h: 600 })); else sent.push(JSON.parse(arg)); };
  global.workspace = { windowActivated: sig(), windowRemoved: sig(), windowAdded: sig(), currentActivityChanged: sig(),
    activeWindow: null, screens, windowList: () => existing };
  eval(fs.readFileSync("src/versebind_focus.js", "utf8"));
  return sent;
}
// A: what happened on the author's PC: window already open when the script starts
let vb = win("versebind", 280, 290); let sent = load([vb, win("org.kde.konsole", 0, 0)]);
console.log("A window open before script:", vb.frameGeometry.x, vb.frameGeometry.y, sent.map(s => s.kind).join(","));
// B: window opens after the script
sent = load([]); vb = win("versebind", 280, 290); workspace.windowAdded.emit(vb);
console.log("B window opens after:", vb.frameGeometry.x, vb.frameGeometry.y);
// C: name arrives late
sent = load([]); vb = win("", 280, 290); workspace.windowAdded.emit(vb);
const before = vb.frameGeometry.x; vb.resourceClass = "versebind"; vb.windowClassChanged.emit();
console.log("C name arrives late:", before, "->", vb.frameGeometry.x, vb.frameGeometry.y);
// D: move saves once (no duplicate watchers after class change twice)
vb.windowClassChanged.emit(); vb.frameGeometry = { x: 3000, y: 200, width: 760, height: 600 };
vb.interactiveMoveResizeFinished.emit();
console.log("D saves on move:", sent.filter(s => s.kind === "place").length, "save(s)");
// E: other windows never moved
sent = load([]); const ff = win("org.mozilla.firefox", 5, 5); workspace.windowAdded.emit(ff); ff.resourceClass = "firefox"; ff.windowClassChanged.emit();
console.log("E firefox untouched:", ff.frameGeometry.x, ff.frameGeometry.y);
