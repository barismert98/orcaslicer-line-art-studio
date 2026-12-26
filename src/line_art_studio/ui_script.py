"""Behavior of the tab. It asks Python for every drawing and keeps no copy of the engine's rules."""

from .ui_drawing import DRAWING

_CONTROLS = r"""
var STYLES = {
  tsp: ["One path", "Wanders like a pen that never lifts, and crowds together where the photo is dark. Best for faces."],
  waves: ["Pulse", "Rows that shake faster in the dark, like a sound wave. Calm and graphic."],
  hilbert: ["Maze", "A folded maze with finer folds in the dark. The most detail."]
};
var SHAPE_ICONS = {
  square: '<rect x="4.5" y="2.5" width="17" height="17"/>', circle: '<circle cx="13" cy="11" r="9"/>',
  hexagon: '<path d="M23 11L18 19.5H8L3 11 8 2.5h10z"/>', rectangle: '<rect x="1.5" y="4" width="23" height="14"/>',
  rounded_rectangle: '<rect x="1.5" y="4" width="23" height="14" rx="4"/>', oval: '<ellipse cx="13" cy="11" rx="11.5" ry="7.5"/>'
};
var RECTANGLE_HEIGHT_PER_WIDTH = 0.625;
var SLIDER_STEPS = { contrast: 0.05, gamma: 0.01, diameter: 1 };
var LARGEST_ON_SLIDER = 250, LARGER_BY = 30, MORE_CONTRAST = 0.5, ZOOM_IN = 1.4;
var MAX_ENCODED_SIDE = 600, WHEEL_ZOOM = 1.0015;
var WIDTHS_PER_NOZZLE = { line_width: 1.05 };
var PREVIEW_DELAY = 250, WORKING_DELAY = 600, FIRST_DRAW_MS = 1600, REPLAY_MS = 9000;
var STATE_EVERY = 4000, STATE_EVERY_WHEN_WAITING = 1000, ALIKE_BELOW = 0.25;
var TILE_FIELDS = ["shape", "width", "height", "contrast", "gamma", "invert", "auto_tone", "line_width"];
var UNSAVED_NOTE = "Save the process preset first (and any other edited preset): OrcaSlicer stops to ask about unsaved " +
  "changes when the base comes in. If it does ask, press Save there.";
var PERMISSION_NOTE = "The first time, OrcaSlicer asks two permission questions: may Line Art Studio read the base file it " +
  "just made, and may it use the Python open event. Answer Yes to both.";
var fields = ["mode", "shape", "width", "height", "base_filament", "art_filament", "color_change", "nozzle", "layer_height",
  "base_layers", "art_layers", "speed", "auto_tone", "invert", "contrast", "gamma", "line_width", "spacing"];

var limits = null, shapeTable = null, host = { filaments: [], printer: {}, before_save: {} };
var source = null, sourceVersion = 0, image = null, line = null, shownLineOf = -1, tiles = {}, tilesKey = "", lastStats = null;
var requestNumber = 0, previewTimer = null, workingTimer = null, workingSince = 0, stateTimer = null;
var showPhoto = false, dragging = null, animation = 0, invertTouched = false, switchFailed = false;
var savedKey = null, savedNow = false, saving = false, seenNozzle = 0;

function el(id) { return document.getElementById(id); }
function number(id) { return parseFloat(el(id).value); }
function send(message) { window.orca.postMessage(message); }
function has(list, item) { return list.indexOf(item) >= 0; }
function make(tag, className, text) {
  var node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  if (tag === "button") node.type = "button";
  return node;
}
function button(className, text, action) { var b = make("button", className, text); b.onclick = action; return b; }
function clamp(value, low, high) { return Math.min(high, Math.max(low, value)); }

/* ---------- settings ---------- */

function mode() { return el("mode").value; }
function shapeInfo() { return shapeTable.filter(function (shape) { return shape.id === el("shape").value; })[0]; }
function hasTwoSizes() { return !!shapeTable && shapeInfo().sides === 2; }
function aspect() {
  return hasTwoSizes() ? number("width") / number("height") : shapeInfo().aspect;
}
function outlineSize() {
  if (hasTwoSizes()) return [number("width"), number("height")];
  var d = number("diameter");
  return [d, d / aspect()];
}

function params() {
  var p = {};
  fields.forEach(function (name) {
    var e = el(name);
    p[name] = e.type === "checkbox" ? e.checked : (e.tagName === "SELECT" ? e.value : parseFloat(e.value));
  });
  if (!hasTwoSizes()) p.width = p.height = number("diameter");
  // Height steps depend on the layer height only when there is more than one line layer.
  p.layer_height = p.art_layers > 1 ? host.printer.layer_height : 0;
  p.margin = 0.4;
  return p;
}

function setField(name, value) {
  var e = el(name);
  if (e.type === "checkbox") e.checked = !!value; else e.value = value;
  if (SLIDER_STEPS[name]) el(name + "Slider").value = value;
}

function setRange(name, low, high) {
  [el(name), el(name + "Slider")].forEach(function (e) { e.min = low; e.max = high; e.step = SLIDER_STEPS[name]; });
  el(name + "Slider").value = el(name).value;  // a slider clamps its value to the range it had before
}

function applyLimits() {
  setRange("contrast", limits.contrast[0], limits.contrast[1]);
  setRange("gamma", limits.gamma[0], limits.gamma[1]);
  var bed = host.machine.bed, room = Math.floor(Math.min(bed[2] - bed[0], bed[3] - bed[1]));
  setRange("diameter", limits.min_side, Math.min(room, LARGEST_ON_SLIDER));
}

function followNozzle() {
  var nozzle = host.printer.nozzle;
  if (!nozzle || nozzle === seenNozzle) return;
  if (seenNozzle) Object.keys(WIDTHS_PER_NOZZLE).forEach(function (name) {
    setField(name, (nozzle * WIDTHS_PER_NOZZLE[name]).toFixed(2));
  });
  var changed = !!seenNozzle;
  seenNozzle = nozzle;
  applyLimits();
  if (changed) settingsChanged();
}

function setShape(shape) {
  var wasTwo = hasTwoSizes();
  el("shape").value = shape;
  if (hasTwoSizes() && !wasTwo) {
    setField("width", number("diameter"));
    setField("height", Math.round(number("diameter") * RECTANGLE_HEIGHT_PER_WIDTH));
  } else if (!hasTwoSizes() && wasTwo) setField("diameter", Math.max(number("width"), number("height")));
}

function setMode(next) {
  if (mode() === next) return;
  el("mode").value = next;
  settingsChanged();
}

function settingsChanged() { renderControls(); schedulePreview(); }

/* ---------- photo ---------- */

function openFile(file) {
  if (!file) return;
  if (file.type.indexOf("image/") !== 0) { showMessage("That is not a picture. Choose a JPG, PNG or WebP file.", true); return; }
  var picture = new Image(), url = URL.createObjectURL(file);
  picture.onload = function () { usePicture(onWhite(picture)); URL.revokeObjectURL(url); };
  picture.onerror = function () { showMessage("This picture could not be opened. Save it as JPG or PNG and try again.", true); };
  picture.src = url;
}

function onWhite(picture) {
  var c = document.createElement("canvas"); c.width = picture.naturalWidth; c.height = picture.naturalHeight;
  var g = c.getContext("2d");
  g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); g.drawImage(picture, 0, 0);
  return c;
}

function usePicture(canvas) {
  source = canvas; sourceVersion++;
  el("zoom").value = 1; el("panx").value = 0; el("pany").value = 0;
  document.querySelector(".tab").classList.add("hasPhoto");
  showMessage("");
  cancelAnimationFrame(animation); animation = 0;
  showPhoto = true;
  drawStage();
  settingsChanged();
}

function cropBox(picture) {
  var a = aspect(), w = Math.min(picture.width, picture.height * a) / number("zoom"), h = w / a;
  var freeX = (picture.width - w) / 2, freeY = (picture.height - h) / 2;
  return { x: freeX * (1 + number("panx") / 100), y: freeY * (1 + number("pany") / 100), w: w, h: h, freeX: freeX, freeY: freeY };
}

function movePhoto(dxPixels, dyPixels) {
  var box = cropBox(source), size = outlineSize(), view = viewFor(el("c"), size[0], size[1], EDGE_ROOM);
  var perPixel = box.w / (size[0] * view.scale) * (window.devicePixelRatio || 1);
  if (box.freeX > 0) el("panx").value = clamp(number("panx") - dxPixels * perPixel / box.freeX * 100, -100, 100);
  if (box.freeY > 0) el("pany").value = clamp(number("pany") - dyPixels * perPixel / box.freeY * 100, -100, 100);
  cropChanged();
}

function zoomTo(value) { el("zoom").value = clamp(value, 1, 8); cropChanged(); }
function cropChanged() { showPhoto = true; drawStage(); schedulePreview(); }

function encode(picture) {
  var box = cropBox(picture), fit = Math.min(1, MAX_ENCODED_SIDE / Math.max(box.w, box.h));
  var w = Math.max(1, Math.round(box.w * fit)), h = Math.max(1, Math.round(box.h * fit));
  var c = document.createElement("canvas"); c.width = w; c.height = h;
  var g = c.getContext("2d", { willReadFrequently: true });
  g.imageSmoothingQuality = "high";
  g.drawImage(picture, box.x, box.y, box.w, box.h, 0, 0, w, h);
  var d = g.getImageData(0, 0, w, h).data, gray = new Uint8Array(w * h), text = "";
  for (var i = 0; i < gray.length; i++) gray[i] = Math.round(0.299 * d[i * 4] + 0.587 * d[i * 4 + 1] + 0.114 * d[i * 4 + 2]);
  for (var k = 0; k < gray.length; k += 8192) text += String.fromCharCode.apply(null, gray.subarray(k, k + 8192));
  return { width: w, height: h, data: btoa(text) };
}

function pictureKey() { return [sourceVersion, el("zoom").value, el("panx").value, el("pany").value].join(); }
function drawingKey() { return pictureKey() + JSON.stringify(params()); }

/* ---------- asking for a drawing ---------- */

function canDraw() { return !!limits && !!source; }

function schedulePreview() {
  clearTimeout(previewTimer);
  renderFinish();
  if (canDraw()) previewTimer = setTimeout(requestPreview, PREVIEW_DELAY);
  else requestTiles();
}

function requestPreview() {
  previewTimer = null;
  if (source) image = encode(source);
  requestNumber++;
  send({ cmd: "preview", request: requestNumber, params: params(), image: image });
  startWorking();
}

function startWorking() {
  stopWorking();
  workingSince = Date.now();
  workingTimer = setInterval(function () {
    var seconds = Math.round((Date.now() - workingSince) / 1000), note = el("working");
    if (Date.now() - workingSince < WORKING_DELAY) return;
    note.hidden = false;
    showStats(false);  // they still describe the old drawing
    note.textContent = "Finding one unbroken line. " + seconds + " s";
  }, 200);
}
function stopWorking() { clearInterval(workingTimer); workingTimer = null; el("working").hidden = true; showStats(true); }
function showStats(shown) { document.querySelector(".stats").style.visibility = shown ? "" : "hidden"; }

function receivePreview(m) {
  if (m.request !== requestNumber) return;
  stopWorking();
  showMessage("");
  line = unpackLine(m.line); lastStats = m.stats;
  if (previewTimer === null && !dragging) showPhoto = false;
  receiveHost(m);
  renderFacts(m);
  renderVerdict(m.reading);
  if (shownLineOf !== sourceVersion && source) { shownLineOf = sourceVersion; playLine(FIRST_DRAW_MS); }
  else { cancelAnimationFrame(animation); animation = 0; drawStage(); }
  requestTiles();
}

function requestTiles() {
  if (!limits) return;
  var p = params(), key = pictureKey() + TILE_FIELDS.map(function (name) { return p[name]; }).join();
  if (key === tilesKey) return;
  tilesKey = key;
  drawTiles();
  // Without a photo the sample shows what each style does.
  send({ cmd: "tiles", params: p, image: source ? image : encode(samplePicture()), key: key });
}

/* ---------- the stage ---------- */

function filamentColor(id) {
  var slot = host.filaments[number(id) - 1];
  return slot ? slot.color.slice(0, 7) : "#808080";
}
function colors() { return { base: filamentColor("base_filament"), line: filamentColor("art_filament") }; }

// Lines melt into tones at a distance; up close on a screen a good portrait can look like stripes.
function drawFromAfar() {
  var from = el("c"), canvas = el("afar"), size = outlineSize();
  if (!from.width || !from.height) return;
  // The square around the whole piece, so a wide shape keeps its ends.
  var side = Math.max(size[0], size[1]) * viewFor(from, size[0], size[1], 1).scale;
  sizeCanvas(canvas);
  drawShrunk(canvas, from, (from.width - side) / 2, (from.height - side) / 2, side, side);
}

// A wide print would run under the "From across the room" picture, so it makes room for it.
function keepAfarClear() {
  var stage = el("stage"), size = outlineSize(), w = stage.clientWidth, h = stage.clientHeight;
  var scale = Math.min(w / size[0], h / size[1]) * EDGE_ROOM;
  var besides = (w - size[0] * scale) / 2, below = (h - size[1] * scale) / 2;
  stage.classList.toggle("crowded", !!source && besides < AFAR_WIDTH && below < AFAR_HEIGHT);
}

function drawStage() {
  var canvas = el("c"), size = outlineSize();
  if (animation || !limits) return;
  keepAfarClear();
  sizeCanvas(canvas);
  requestAnimationFrame(drawFromAfar);
  if (source && (showPhoto || !line)) drawPhoto(canvas, source, cropBox(source), el("shape").value, size[0], size[1], colors().base);
  else if (line) drawPrint(canvas, line, colors(), EDGE_ROOM, true);
  else {
    drawBlank(canvas, el("shape").value, size[0], size[1], colors().base);
    el("invite").style.setProperty("--ink", lightness(colors().base) > 0.5 ? "#1c1c1c" : "#f4f4f4");
  }
}

function playLine(duration) {
  if (!line) return;
  cancelAnimationFrame(animation);
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) { animation = 0; drawStage(); return; }
  var canvas = el("c"), playing = line, tint = colors(), count = playing.widths.length, done = 0, start = 0;
  sizeCanvas(canvas);
  // The corner shows the finished picture while the big one is still being drawn.
  drawPrint(canvas, playing, tint, EDGE_ROOM, true);
  drawFromAfar();
  var view = viewFor(canvas, playing.width, playing.height, EDGE_ROOM);
  view.strands = true;
  var layer = document.createElement("canvas"); layer.width = canvas.width; layer.height = canvas.height;
  var ink = layer.getContext("2d");
  drawBase(ink, playing.shape, playing.width, playing.height, view, tint.base);
  function frame(now) {
    start = start || now;
    var next = Math.min(count, Math.ceil(count * (now - start) / duration)), g = canvas.getContext("2d");
    strokeSegments(ink, playing, done, next, view, tint.line);
    done = next;
    g.clearRect(0, 0, canvas.width, canvas.height);
    g.drawImage(layer, 0, 0);
    if (done >= count) { animation = 0; drawStage(); return; }
    drawNozzle(g, view.x + playing.points[done * 2] * view.scale / 100, view.y - playing.points[done * 2 + 1] * view.scale / 100, view.scale);
    animation = requestAnimationFrame(frame);
  }
  animation = requestAnimationFrame(frame);
}

function drawNozzle(g, x, y, scale) {
  g.beginPath(); g.arc(x, y, Math.max(5, scale * 1.1), 0, Math.PI * 2);
  g.fillStyle = "#c98a2b"; g.strokeStyle = "#fff"; g.lineWidth = 2; g.fill(); g.stroke();
}

/* ---------- panel ---------- */

function buildStyles(names) {
  var box = el("modes");
  names.forEach(function (name) {
    var b = button("", "", function () { setMode(name); });
    b.dataset.mode = name;
    b.appendChild(document.createElement("canvas"));
    var words = b.appendChild(make("span", ""));
    words.appendChild(make("b", "", STYLES[name][0])); words.appendChild(make("small", "", STYLES[name][1]));
    box.appendChild(b);
  });
}

function drawTiles() {
  Array.prototype.forEach.call(el("modes").children, function (b) {
    var canvas = b.firstChild, tile = tiles[b.dataset.mode];
    sizeCanvas(canvas);
    canvas.classList.toggle("waiting", !tile || tile.key !== tilesKey);
    if (tile) drawPrintSmall(canvas, tile, colors(), EDGE_ROOM);
    else drawBlank(canvas, el("shape").value, outlineSize()[0], outlineSize()[1], colors().base);
  });
}

function buildShapes() {
  Object.keys(SHAPE_ICONS).forEach(function (name) {
    var b = button("", "", function () { setShape(name); settingsChanged(); });
    b.dataset.shape = name; b.title = el("shape").querySelector("[value=" + name + "]").textContent;
    b.setAttribute("aria-label", b.title);
    b.innerHTML = '<svg viewBox="0 0 26 22">' + SHAPE_ICONS[name] + "</svg>";
    el("shapes").appendChild(b);
  });
}

function buildSlots(boxId, selectId, nameId) {
  var box = el(boxId), select = el(selectId), chosen = select.value || "1";
  box.textContent = ""; select.textContent = "";
  host.filaments.forEach(function (slot) {
    select.appendChild(new Option(slot.name, slot.slot));
    var b = button(String(slot.slot) === chosen ? "on" : "", "", function () { select.value = slot.slot; filamentsChanged(); });
    b.style.background = slot.color; b.title = slot.slot + ": " + slot.name;
    b.setAttribute("aria-label", b.title);
    box.appendChild(b);
  });
  select.value = chosen;
  if (!select.value) select.value = "1";
  var slot = host.filaments[number(selectId) - 1];
  el(nameId).textContent = slot ? slot.slot + ": " + slot.name : "";
}

function filamentsChanged() {
  if (!invertTouched) el("invert").checked = lightness(colors().line) > lightness(colors().base);
  renderControls();
  drawStage();
  schedulePreview();
}

function renderControls() {
  Array.prototype.forEach.call(el("modes").children, function (b) { b.classList.toggle("on", b.dataset.mode === mode()); });
  Array.prototype.forEach.call(el("shapes").children, function (b) {
    b.classList.toggle("on", b.dataset.shape === el("shape").value);
  });
  el("sizeRow").hidden = hasTwoSizes(); el("widthRow").hidden = el("heightRow").hidden = !hasTwoSizes();
  buildSlots("baseSlots", "base_filament", "baseName"); buildSlots("lineSlots", "art_filament", "lineName");
  el("pauseRow").hidden = el("base_filament").value !== el("art_filament").value;
  drawTiles();
  renderFinish();
}

function renderFacts(m) {
  var s = m.stats, minutes = Math.max(1, Math.round(s.time_s / 60));
  el("mLength").textContent = (s.length_mm / 1000).toFixed(1) + " m";
  el("mTime").textContent = "about " + minutes + " min";
  el("mWidth").textContent = s.width.toFixed(2) + " mm";
  el("mFlow").textContent = s.max_flow.toFixed(1) + " mm³/s";
  el("stack").textContent = "Base " + m.stack.base.toFixed(2) + " mm, line " + m.stack.art.toFixed(2) + " mm, " +
    m.stack.total.toFixed(2) + " mm in all.";
}

function renderVerdict(reading) {
  var box = el("verdict"), fixes = make("div", "fixes");
  box.textContent = ""; box.hidden = !reading || !source;
  if (box.hidden) return;
  function say(title, text) { box.appendChild(make("strong", "", title)); box.appendChild(make("span", "", text)); }
  function fix(text, action) { fixes.appendChild(button("ol-button quiet", text, action)); }
  box.classList.toggle("todo", reading.verdict !== "good");
  if (reading.verdict === "good") return say("This photo reads well", "Its light and dark areas are bold enough for a line.");
  if (reading.verdict === "too_fine") {
    say("Too much fine detail", "Much of this photo is finer than one line, so it will blur. Get closer to the face, or print larger.");
    fix("Zoom in", function () { zoomTo(number("zoom") * ZOOM_IN); });
    fix("Make it larger", makeLarger);
  } else {
    say("Too even", "Light and dark are close together here, so the line hardly changes.");
    fix("More contrast", function () {
      setField("contrast", clamp(number("contrast") + MORE_CONTRAST, limits.contrast[0], limits.contrast[1])); settingsChanged();
    });
  }
  box.appendChild(fixes);
}

function makeLarger() {
  if (hasTwoSizes()) {
    var ratio = 1 + LARGER_BY / Math.max(number("width"), number("height"));
    setField("width", Math.round(number("width") * ratio)); setField("height", Math.round(number("height") * ratio));
  } else setField("diameter", number("diameter") + LARGER_BY);
  settingsChanged();
}

/* ---------- plate, slicing step, last slice ---------- */

function check(text, bad, action, onAction) {
  var row = make("div", "check" + (bad ? " bad" : ""), text);
  if (action) row.appendChild(button("textLink", action, onAction));
  el("checks").appendChild(row);
}

function stepIsOff() { return host.on_plate && !host.selected; }

/* Saving switches the tower on with the drawing step, so there is something to say only when that is not possible or was undone. */
function checkTower() {
  var problem = "The prime tower is off, so the line would start in the base color.";
  if (switchFailed || !host.can_switch) check(problem + " Turn it on in Process > Multimaterial.");
  else if (host.on_plate && !saving) check(problem, false, "Switch on", function () { send({ cmd: "tower_on" }); });
}

/* The base is found by its name in the G-code, and without this setting there are no names. */
function checkLabels() {
  var problem = "Label objects is off, so the slice cannot find the base.";
  if (switchFailed || !host.can_switch) check(problem + " Turn it on in Process > Others.", true);
  else if (!saving) check(problem, true, "Switch on", function () { send({ cmd: "switch_on" }); });
}

function checkOtherModels(two) {
  if (!two) check("This project has other models. To print them on one plate, give the line its own filament.");
}

function renderChecks() {
  var tint = colors(), two = el("base_filament").value !== el("art_filament").value;
  el("checks").textContent = "";
  if (stepIsOff() && (switchFailed || !host.can_switch)) {
    check("The drawing step is off, so the plate would print blank. Turn it on in Process > Others > Slicing Pipeline Plugin: " +
      "choose Line Art Studio G-code.", true);
  } else if (stepIsOff() && !saving) {
    check("The drawing step is off, so the plate would print blank.", true, "Switch on", function () { send({ cmd: "switch_on" }); });
  }
  if (host.on_plate && host.printer.labels === false) checkLabels();
  if (host.status && host.status.ok === false && host.on_plate) check("The last slice failed: " + host.status.message, true);
  else if (host.with_other_models) checkOtherModels(two);
  if (!source) return;
  if (two && host.printer.tower === false) checkTower();
  if (two && Math.abs(lightness(tint.base) - lightness(tint.line)) < ALIKE_BELOW) {
    check("These two filaments are close in brightness. The picture will be faint.");
  }
  if (two && el("invert").checked !== (lightness(tint.line) > lightness(tint.base))) {
    check("With these filaments the picture comes out as a negative.", false, "Fix", function () { invertTouched = false; filamentsChanged(); });
  }
}

function saveLabel() {
  if (saving) return "Adding to the plate";
  if (!host.on_plate) return "Add to plate";
  return drawingKey() === savedKey ? "On the plate" : "Update drawing";
}

function renderFinish() {
  if (!limits) return;
  var label = saveLabel(), ready = canDraw() && !!line, before = host.before_save || {};
  el("save").textContent = label;
  el("save").disabled = !ready || saving || label === "On the plate";
  var notes = [];
  if (ready && !host.on_plate && before.unsaved) notes.push(UNSAVED_NOTE);
  if (ready && !host.on_plate && before.first_save) notes.push(PERMISSION_NOTE);
  el("saveNote").textContent = notes.join(" ");
  renderChecks();
  renderSteps();
}

function lineIsIn() { return !!(host.status && host.status.ok && host.status.changed); }

function renderSteps() {
  var list = el("progress"), sliced = lineIsIn();
  list.hidden = !savedNow || !host.on_plate;
  list.textContent = "";
  el("lastSlice").textContent = host.on_plate && host.status && host.status.ok ? host.status.message : "";
  if (list.hidden) return;
  var slice = host.printer.bambu === false
    ? "Press Slice plate in Prepare, then export or print. On this printer the line is drawn at export, so the preview stays blank."
    : "Press Slice plate in Prepare. The preview then shows the line.";
  if (host.with_other_models) slice = CLEAR_BASE_FIRST + " " + slice;
  var steps = [["Base on the plate", true],
    [host.selected ? "Drawing step on" : "Switching the drawing step on", host.selected]];
  steps.push([sliced ? "Sliced, with the line in it" : slice, sliced]);
  steps.forEach(function (step, i, all) {
    var now = !step[1] && (i === 0 || all[i - 1][1]);
    list.appendChild(make("li", step[1] ? "done" : (now ? "now" : ""), "")).appendChild(make("span", "", step[0]));
  });
}

function save() {
  if (previewTimer !== null) { clearTimeout(previewTimer); requestPreview(); }
  saving = true; switchFailed = false; savedNow = false; savedKey = drawingKey();
  showMessage(""); renderFinish();
  send({ cmd: "save", params: params(), image: image });
}

function sendSampler() {
  if (!source) { showMessage("Choose a photo first.", true); return; }
  if (previewTimer !== null) { clearTimeout(previewTimer); requestPreview(); }
  saving = true; switchFailed = false; savedNow = false; savedKey = null;
  showMessage("Drawing 13 drafts. This takes about a minute.");
  renderFinish();
  send({ cmd: "sampler", params: params(), image: image });
}

var PLATE_TEXT = {
  added: "", present: "",
  stale: "The base on the plate has another size, shape or color. Delete it in Prepare, then press the button again.",
  manual: "OrcaSlicer did not take the base. Drag this file onto the plate yourself:"
};

// OrcaSlicer puts what comes in at mid-bed, on top of what is there, and no plugin call moves a model.
var CLEAR_BASE_FIRST = "If the base lies on another model in Prepare, press Arrange there first.";

var SAMPLER_TEXT = "The drafts are open on two plates. Slice and print one plate, then the other.";

function receiveSaved(m) {
  saving = false;
  savedNow = m.plate !== "stale" && !m.sampler;
  if (m.plate === "stale") savedKey = null;
  showMessage(m.sampler && m.plate === "added" ? SAMPLER_TEXT : PLATE_TEXT[m.plate] || "", m.plate === "stale");
  el("path").textContent = m.plate === "manual" ? m.stl : "";
  host.status = null;
  renderFinish();
  askState(STATE_EVERY_WHEN_WAITING);
}

function receiveHost(m) {
  var before = JSON.stringify([host.filaments, host.printer]);
  ["filaments", "printer", "selected", "can_switch", "on_plate", "with_other_models", "before_save", "status"].forEach(function (name) {
    if (name in m) host[name] = m[name];
  });
  if (host.selected) switchFailed = false;
  followNozzle();
  if (JSON.stringify([host.filaments, host.printer]) !== before) { renderControls(); drawStage(); }
  else renderFinish();
}

function waiting() { return savedNow && !switchFailed && !lineIsIn(); }
function askState(delay) {
  clearTimeout(stateTimer);
  stateTimer = setTimeout(function () {
    if (!document.hidden) send({ cmd: "state" });
    askState(waiting() ? STATE_EVERY_WHEN_WAITING : STATE_EVERY);
  }, delay);
}

function showMessage(text, bad) { el("msg").textContent = text || ""; el("msg").className = bad ? "ol-error" : "ol-muted"; }

/* ---------- messages ---------- */

var receivers = {
  init: function (m) {
    limits = m.limits; shapeTable = m.shapes;
    fields.forEach(function (name) { if (name in m.params && el(name).tagName !== "SELECT") setField(name, m.params[name]); });
    ["nozzle", "layer_height"].forEach(function (name) { el(name).value = 0; });
    ["mode", "shape", "color_change"].forEach(function (name) { el(name).value = m.params[name]; });
    setField("diameter", m.params.width);
    host = m;
    buildStyles(m.styles); buildShapes();
    renderControls();
    el("base_filament").value = m.params.base_filament; el("art_filament").value = m.params.art_filament;
    followNozzle();
    filamentsChanged();
    requestTiles();
    askState(STATE_EVERY);
  },
  preview: receivePreview,
  tile: function (m) { if (m.key === tilesKey) { tiles[m.mode] = unpackLine(m.line); tiles[m.mode].key = m.key; drawTiles(); } },
  tiles_done: function () {},
  state: receiveHost,
  status: function (m) { host.status = m.status; renderFinish(); },
  saved: receiveSaved,
  switch_failed: function () { switchFailed = true; renderFinish(); },
  error: function (m) {
    stopWorking();
    if (saving) { saving = false; savedKey = null; renderFinish(); }
    showMessage(m.message, true);
  }
};

/* ---------- wiring ---------- */

function pointerDown(event) {
  if (!source || event.button) return;
  dragging = [event.clientX, event.clientY];
  el("c").setPointerCapture(event.pointerId); el("c").classList.add("moving");
  cancelAnimationFrame(animation); animation = 0;
}
function pointerMove(event) {
  if (!dragging) return;
  var dx = event.clientX - dragging[0], dy = event.clientY - dragging[1];
  if (!dx && !dy) return;
  dragging = [event.clientX, event.clientY];
  movePhoto(dx, dy);
}
function pointerUp() { dragging = null; el("c").classList.remove("moving"); }

function arrowKeys(event) {
  var steps = { ArrowLeft: [-12, 0], ArrowRight: [12, 0], ArrowUp: [0, -12], ArrowDown: [0, 12] }[event.key];
  if (!steps || !source) return;
  event.preventDefault(); movePhoto(steps[0], steps[1]);
}

function wireStage() {
  var stage = el("stage"), canvas = el("c");
  el("choose").onclick = el("change").onclick = function () { el("file").click(); };
  el("file").onchange = function () { openFile(this.files[0]); this.value = ""; };
  el("sample").onclick = function () { usePicture(samplePicture()); };
  canvas.onclick = function () { if (!source) el("file").click(); };
  canvas.onpointerdown = pointerDown; canvas.onpointermove = pointerMove;
  canvas.onpointerup = canvas.onpointercancel = pointerUp; canvas.onkeydown = arrowKeys;
  canvas.addEventListener("wheel", function (event) {
    if (!source) return;
    event.preventDefault(); zoomTo(number("zoom") * Math.pow(WHEEL_ZOOM, -event.deltaY));
  }, { passive: false });
  window.addEventListener("dragover", function (event) { event.preventDefault(); stage.classList.add("over"); });
  window.addEventListener("dragleave", function (event) { if (!event.relatedTarget) stage.classList.remove("over"); });
  window.addEventListener("drop", function (event) {
    event.preventDefault(); stage.classList.remove("over"); openFile(event.dataTransfer.files[0]);
  });
  window.addEventListener("paste", function (event) {
    var file = event.clipboardData && event.clipboardData.files[0];
    if (file) { event.preventDefault(); openFile(file); }
  });
  el("zoom").oninput = function () { cropChanged(); };
  var compare = el("compare");
  compare.onpointerdown = function () { cancelAnimationFrame(animation); animation = 0; showPhoto = true; drawStage(); };
  compare.onpointerup = compare.onpointerleave = function () { showPhoto = false; drawStage(); };
  el("replay").onclick = function () { playLine(REPLAY_MS); };
  new ResizeObserver(function () {
    if (!limits) return;
    cancelAnimationFrame(animation); animation = 0; drawStage(); drawTiles();
  }).observe(stage);
}

function wireFields() {
  fields.concat("diameter").forEach(function (name) {
    el(name).addEventListener("change", function () {
      if (name === "invert") invertTouched = true;
      if (SLIDER_STEPS[name]) el(name + "Slider").value = this.value;
      settingsChanged();
    });
  });
  Object.keys(SLIDER_STEPS).forEach(function (name) {
    el(name + "Slider").addEventListener("input", function () {
      el(name).value = this.value;
      schedulePreview();
    });
  });
}

function wireActions() {
  el("swap").onclick = function () {
    var base = el("base_filament").value;
    el("base_filament").value = el("art_filament").value; el("art_filament").value = base; filamentsChanged();
  };
  el("save").onclick = save;
  el("sampler").onclick = sendSampler;
  document.addEventListener("visibilitychange", function () { if (!document.hidden) send({ cmd: "state" }); });
}

window.orca.onMessage(function (m) { if (receivers[m.type]) receivers[m.type](m); });
wireStage(); wireFields(); wireActions();
send({ cmd: "init" });
"""

SCRIPT = DRAWING + _CONTROLS
