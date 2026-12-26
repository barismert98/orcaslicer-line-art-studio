"""Canvas code of the tab: the base in its filament's color and the packed line on top, as the nozzle lays it."""

DRAWING = r"""
var CORNER_SHARE = 0.15;  // the same share as in core/shapes.py
var WIDTH_BINS_PER_MM = 50;        // Segments of nearly one width share a stroke: far fewer canvas calls.
var STRAND_LIGHT_FROM = 1.7;       // Screen pixels per mm from which a strand is wide enough to show its round top.
var AFAR_WIDTH = 112, AFAR_HEIGHT = 116;   // Room the "From across the room" picture takes in the corner.
var EDGE_ROOM = 0.93;              // Share of the stage the print fills; the rest carries its shadow.
var RELIEF_SHADE_PER_PASS = 0.16;

function decode(base64, ArrayType) {
  var text = atob(base64), bytes = new Uint8Array(text.length);
  for (var i = 0; i < text.length; i++) bytes[i] = text.charCodeAt(i);
  return new ArrayType(bytes.buffer);
}

function unpackLine(packed) {
  return {
    shape: packed.shape, width: packed.width, height: packed.height,
    points: decode(packed.points, Int16Array),
    widths: decode(packed.widths, Uint16Array),
    passes: packed.passes ? decode(packed.passes, Uint8Array) : null
  };
}

function rgbOf(hex) {
  var value = parseInt(String(hex).slice(1, 7), 16);
  return [value >> 16 & 255, value >> 8 & 255, value & 255];
}
function mixColor(hex, other, share) {
  var a = rgbOf(hex), b = rgbOf(other);
  return "rgb(" + a.map(function (c, i) { return Math.round(c + (b[i] - c) * share); }).join(",") + ")";
}
function lightness(hex) {
  var c = rgbOf(hex);
  return (0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]) / 255;
}

function outlinePath(shape, w, h) {
  var path = new Path2D();
  if (shape === "circle" || shape === "oval") path.ellipse(0, 0, w / 2, h / 2, 0, 0, Math.PI * 2);
  else if (shape === "hexagon") {
    path.moveTo(w / 2, 0); path.lineTo(w / 4, h / 2); path.lineTo(-w / 4, h / 2);
    path.lineTo(-w / 2, 0); path.lineTo(-w / 4, -h / 2); path.lineTo(w / 4, -h / 2); path.closePath();
  } else if (shape === "rounded_rectangle") path.roundRect(-w / 2, -h / 2, w, h, CORNER_SHARE * Math.min(w, h));
  else path.rect(-w / 2, -h / 2, w, h);
  return path;
}

// Where the print sits on a canvas: its center in pixels and the pixels per millimeter.
function viewFor(canvas, w, h, room) {
  return { x: canvas.width / 2, y: canvas.height / 2, scale: room * Math.min(canvas.width / w, canvas.height / h) };
}

var SMALL_OVERSAMPLE = 4;

function sizeCanvas(canvas) {
  var ratio = window.devicePixelRatio || 1, box = canvas.getBoundingClientRect();
  var w = Math.max(1, Math.round(box.width * ratio)), h = Math.max(1, Math.round(box.height * ratio));
  if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
}

function drawBase(g, shape, w, h, view, color) {
  var path = outlinePath(shape, w * view.scale, h * view.scale), unit = Math.min(g.canvas.width, g.canvas.height);
  g.save();
  g.translate(view.x, view.y);
  g.shadowColor = "rgba(0,0,0,.38)"; g.shadowBlur = unit * 0.03; g.shadowOffsetY = unit * 0.008;
  g.fillStyle = color;
  g.fill(path);
  g.shadowColor = "transparent";
  g.lineWidth = Math.max(1, unit / 500);
  g.strokeStyle = lightness(color) > 0.5 ? "rgba(0,0,0,.16)" : "rgba(255,255,255,.22)";
  g.stroke(path);
  g.restore();
}

// Strokes the segments [from, to). Strands of one width become one path.
function strokeSegments(g, line, from, to, view, color) {
  var bins = {}, last = {}, s = view.scale / 100, points = line.points;
  for (var i = from; i < to; i++) {
    var bin = Math.round(line.widths[i] * WIDTH_BINS_PER_MM / 1000), pass = line.passes ? line.passes[i] : 0;
    var key = pass * 10000 + bin, path = bins[key];
    if (!path) path = bins[key] = new Path2D();
    if (last[key] !== i) path.moveTo(view.x + points[i * 2] * s, view.y - points[i * 2 + 1] * s);
    path.lineTo(view.x + points[i * 2 + 2] * s, view.y - points[i * 2 + 3] * s);
    last[key] = i + 1;
  }
  g.lineCap = g.lineJoin = "round";
  Object.keys(bins).map(Number).sort(function (a, b) { return a - b; }).forEach(function (key) {
    var width = (key % 10000) / WIDTH_BINS_PER_MM * view.scale, pass = Math.floor(key / 10000);
    var tint = pass ? mixColor(color, lightness(color) > 0.5 ? "#000000" : "#ffffff", RELIEF_SHADE_PER_PASS * pass) : color;
    g.strokeStyle = tint; g.lineWidth = Math.max(0.6, width);
    g.stroke(bins[key]);
    if (view.scale < STRAND_LIGHT_FROM || !view.strands) return;
    g.strokeStyle = lightness(color) > 0.6 ? "rgba(255,255,255,.45)" : "rgba(255,255,255,.17)";
    g.lineWidth = width * 0.34;
    g.stroke(bins[key]);
  });
}

function drawPrint(canvas, line, colors, room, strands) {
  var g = canvas.getContext("2d"), view = viewFor(canvas, line.width, line.height, room);
  view.strands = strands;
  g.clearRect(0, 0, canvas.width, canvas.height);
  drawBase(g, line.shape, line.width, line.height, view, colors.base);
  strokeSegments(g, line, 0, line.widths.length, view, colors.line);
}

// A browser shrinks thin lines into rings that are not there. Halving step by step averages them into tones.
function drawShrunk(target, picture, x, y, w, h) {
  var g = target.getContext("2d");
  while (w >= target.width * 2 && h >= target.height * 2) {
    var half = document.createElement("canvas");
    half.width = Math.round(w / 2); half.height = Math.round(h / 2);
    half.getContext("2d").drawImage(picture, x, y, w, h, 0, 0, half.width, half.height);
    picture = half; x = 0; y = 0; w = half.width; h = half.height;
  }
  g.clearRect(0, 0, target.width, target.height);
  g.drawImage(picture, x, y, w, h, 0, 0, target.width, target.height);
}

function drawPrintSmall(canvas, line, colors, room) {
  var large = document.createElement("canvas");
  large.width = canvas.width * SMALL_OVERSAMPLE; large.height = canvas.height * SMALL_OVERSAMPLE;
  drawPrint(large, line, colors, room, false);
  drawShrunk(canvas, large, 0, 0, large.width, large.height);
}

// The empty tab: a blank base with the grooves a line will fill.
function drawBlank(canvas, shape, w, h, color) {
  var g = canvas.getContext("2d"), view = viewFor(canvas, w, h, EDGE_ROOM);
  g.clearRect(0, 0, canvas.width, canvas.height);
  drawBase(g, shape, w, h, view, color);
  g.save();
  g.translate(view.x, view.y);
  g.clip(outlinePath(shape, w * view.scale, h * view.scale));
  g.strokeStyle = lightness(color) > 0.5 ? "rgba(0,0,0,.09)" : "rgba(255,255,255,.12)";
  g.lineWidth = Math.max(1, view.scale * 0.35);
  g.beginPath();
  var step = 2.2 * view.scale, reach = Math.hypot(w, h) / 2 * view.scale;
  for (var turn = 14 * Math.PI; turn * step / (2 * Math.PI) < reach; turn += 0.05) {
    var r = turn * step / (2 * Math.PI);
    g.lineTo(r * Math.cos(turn), r * Math.sin(turn));
  }
  g.stroke();
  g.restore();
}

function drawPhoto(canvas, source, box, shape, w, h, color) {
  var g = canvas.getContext("2d"), view = viewFor(canvas, w, h, EDGE_ROOM), pw = w * view.scale, ph = h * view.scale;
  g.clearRect(0, 0, canvas.width, canvas.height);
  drawBase(g, shape, w, h, view, color);
  g.save();
  g.translate(view.x, view.y);
  g.clip(outlinePath(shape, pw, ph));
  g.imageSmoothingQuality = "high";
  g.drawImage(source, box.x, box.y, box.w, box.h, -pw / 2, -ph / 2, pw, ph);
  g.restore();
}

// A picture of our own to try the tab with: an eye, because it has the deep shadows and fine rims a line can show.
function samplePicture() {
  var c = document.createElement("canvas"); c.width = c.height = 900;
  var g = c.getContext("2d"), cx = 450, cy = 480, turn = Math.PI * 2;
  function glow(x, y, r, inner, outer, sy) {
    g.save(); g.translate(x, y); g.scale(1, sy || 1);
    var fill = g.createRadialGradient(0, 0, 0, 0, 0, r);
    fill.addColorStop(0, inner); fill.addColorStop(1, outer);
    g.fillStyle = fill; g.fillRect(-r, -r, 2 * r, 2 * r); g.restore();
  }
  function lids(p) {
    p.moveTo(110, 520); p.bezierCurveTo(230, 300, 610, 250, 800, 470); p.bezierCurveTo(660, 660, 330, 700, 110, 520);
  }
  g.fillStyle = "#dcdcdc"; g.fillRect(0, 0, 900, 900);
  glow(450, 330, 480, "rgba(70,70,70,.75)", "rgba(70,70,70,0)", 0.42);
  glow(450, 690, 420, "rgba(110,110,110,.5)", "rgba(110,110,110,0)", 0.3);
  glow(60, 560, 230, "rgba(60,60,60,.55)", "rgba(60,60,60,0)", 1);
  g.save(); g.beginPath(); lids(g); g.clip();
  g.fillStyle = "#f7f7f7"; g.fillRect(0, 0, 900, 900);
  glow(130, 510, 220, "rgba(70,70,70,.7)", "rgba(70,70,70,0)", 1); glow(800, 470, 190, "rgba(70,70,70,.7)", "rgba(70,70,70,0)", 1);
  g.beginPath(); g.arc(cx + 10, cy, 172, 0, turn); g.fillStyle = "#2a2a2a"; g.fill();
  for (var i = 0; i < 150; i++) {
    var a = i / 150 * turn, wobble = Math.sin(i * 12.9898) * 0.5 + 0.5;
    g.beginPath(); g.moveTo(cx + 10 + 74 * Math.cos(a), cy + 74 * Math.sin(a));
    g.lineTo(cx + 10 + (128 + 26 * wobble) * Math.cos(a + 0.04), cy + (128 + 26 * wobble) * Math.sin(a + 0.04));
    g.strokeStyle = "rgba(225,225,225," + (0.35 + 0.5 * wobble) + ")"; g.lineWidth = 4 + 3 * wobble; g.stroke();
  }
  g.beginPath(); g.arc(cx + 10, cy, 76, 0, turn); g.fillStyle = "#050505"; g.fill();
  g.beginPath(); g.ellipse(cx - 48, cy - 62, 40, 30, -0.5, 0, turn); g.fillStyle = "#ffffff"; g.fill();
  glow(450, 290, 400, "rgba(20,20,20,.85)", "rgba(20,20,20,0)", 0.4);
  g.restore();
  g.lineCap = "round"; g.strokeStyle = "#0c0c0c"; g.lineWidth = 20;
  g.beginPath(); g.moveTo(110, 520); g.bezierCurveTo(230, 300, 610, 250, 800, 470); g.stroke();
  g.lineWidth = 6; g.beginPath(); g.moveTo(800, 470); g.bezierCurveTo(660, 660, 330, 700, 110, 520); g.stroke();
  for (var k = 0; k <= 26; k++) {
    var t = k / 26, u = 1 - t;
    var x = u * u * u * 110 + 3 * u * u * t * 230 + 3 * u * t * t * 610 + t * t * t * 800;
    var y = u * u * u * 520 + 3 * u * u * t * 300 + 3 * u * t * t * 250 + t * t * t * 470;
    var lean = (t - 0.42) * 150, reach = 62 + 46 * t;
    g.lineWidth = 8; g.beginPath(); g.moveTo(x, y); g.quadraticCurveTo(x + lean * 0.3, y - reach * 0.75, x + lean, y - reach); g.stroke();
  }
  g.lineWidth = 9; g.strokeStyle = "rgba(30,30,30,.8)";
  g.beginPath(); g.moveTo(150, 400); g.bezierCurveTo(290, 215, 610, 180, 815, 380); g.stroke();
  for (var b = 0; b < 90; b++) {
    var s = b / 90, bx = 110 + 700 * s, by = 190 - 105 * Math.sin(Math.PI * (0.12 + 0.72 * s)) + 60 * Math.max(0, s - 0.6);
    g.lineWidth = 9 * (1 - 0.6 * s); g.strokeStyle = "rgba(25,25,25,.85)";
    g.beginPath(); g.moveTo(bx, by + 30 * (1 - s * 0.7)); g.lineTo(bx + 42, by - 26 * (1 - s * 0.7)); g.stroke();
  }
  return c;
}
"""
