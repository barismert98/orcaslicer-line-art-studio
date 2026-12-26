"""The plugin tab: one self-contained page, put together from its markup, style and script."""
from .oneline_ui import CSS
from .ui_script import SCRIPT
from .ui_style import STYLE

_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
/*ONELINE_CSS*/
/*TAB_STYLE*/
</style>
</head>
<body>
<div class="tab">
  <main class="work">
    <header class="head">
      <h1>Line Art Studio</h1>
      <span class="ol-muted">One line, one width, never crossing itself</span>
      <span class="grow"></span>
      <button type="button" class="ol-button quiet withPhoto" id="change">Change photo</button>
    </header>

    <section class="stage" id="stage">
      <canvas id="c" tabindex="0" aria-label="The print, as the nozzle will draw it. Drag to move the photo, wheel to zoom"></canvas>
      <div class="invite" id="invite">
        <strong>Drop a photo here</strong>
        <span>A face, a pet, a logo. Or paste one with Ctrl+V.</span>
        <button type="button" class="ol-button" id="choose">Choose photo</button>
        <button type="button" class="textLink" id="sample">Try a sample picture</button>
      </div>
      <figure class="afar withPhoto"><canvas id="afar"></canvas><figcaption>From across the room</figcaption></figure>
      <div class="working" id="working" hidden></div>
      <input id="file" type="file" accept="image/*" hidden>
    </section>

    <div class="tools withPhoto" id="crop">
      <label class="ol-field ol-slider zoom">Zoom <input id="zoom" type="range" min="1" max="8" step="0.05" value="1"></label>
      <span class="ol-muted hint">Drag the picture to move it</span>
      <span class="grow"></span>
      <button type="button" class="ol-button quiet" id="compare">Hold to see photo</button>
      <button type="button" class="ol-button quiet" id="replay">Watch it draw</button>
      <input id="panx" type="number" value="0" hidden><input id="pany" type="number" value="0" hidden>
    </div>

    <section class="styles" id="modes" aria-label="Style"></section>
    <select id="mode" hidden><option value="tsp"></option><option value="waves"></option><option value="hilbert"></option></select>
  </main>

  <aside class="panel">
    <div class="settings">
      <section class="verdict" id="verdict" hidden></section>

      <section class="group">
        <h2>Filaments</h2>
        <div class="slotRow"><span>Base</span><div class="slots" id="baseSlots"></div><span class="ol-muted slotName" id="baseName"></span></div>
        <div class="slotRow"><span>Line</span><div class="slots" id="lineSlots"></div><span class="ol-muted slotName" id="lineName"></span></div>
        <div class="slotFoot"><button type="button" class="textLink" id="swap">Swap base and line</button></div>
        <select id="base_filament" hidden></select><select id="art_filament" hidden></select>
        <label class="ol-field" id="pauseRow">Same filament for both <span class="ol-input ol-select" style="width:170px"><select id="color_change"><option value="pause">Pause to change it</option><option value="none">No pause</option></select></span></label>
      </section>

      <section class="group">
        <h2>Shape and size</h2>
        <div class="shapes" id="shapes"></div>
        <select id="shape" hidden><option value="square">Square</option><option value="circle">Circle</option><option value="hexagon">Hexagon</option><option value="rectangle">Rectangle</option><option value="rounded_rectangle">Rounded rectangle</option><option value="oval">Oval</option></select>
        <div class="ol-muted" id="shapeNote"></div>
        <div class="ol-field ol-slider" id="sizeRow"><span>Size</span><input id="diameterSlider" type="range" aria-label="Size slider"><span class="ol-input unit"><input id="diameter" type="number" step="0.1" min="60" aria-label="Size"><small>mm</small></span></div>
        <label class="ol-field" id="widthRow">Width <span class="ol-input unit"><input id="width" type="number" step="0.1" min="60"><small>mm</small></span></label>
        <label class="ol-field" id="heightRow">Height <span class="ol-input unit"><input id="height" type="number" step="0.1" min="60"><small>mm</small></span></label>
      </section>

      <section class="group">
        <h2>Picture</h2>
        <div class="ol-field ol-slider"><span>Contrast</span><input id="contrastSlider" type="range" aria-label="Contrast slider"><span class="ol-input"><input id="contrast" type="number" aria-label="Contrast"></span></div>
        <div class="ol-field ol-slider"><span title="Gamma">Darkness</span><input id="gammaSlider" type="range" aria-label="Darkness slider"><span class="ol-input"><input id="gamma" type="number" aria-label="Darkness"></span></div>
        <label class="tick"><input id="invert" type="checkbox"> Draw the light parts instead of the dark ones</label>
        <label class="tick"><input id="auto_tone" type="checkbox"> Even out the light and sharpen</label>
      </section>

      <details class="group">
        <summary>Fine settings</summary>
        <label class="ol-field">Line width <span class="ol-input unit"><input id="line_width" type="number" step="0.01" min="0.2"><small>mm</small></span></label>
        <label class="ol-field" title="How close two strands may come, as a multiple of the line width. Larger: coarser and faster">Detail spacing <span class="ol-input"><input id="spacing" type="number" step="0.1" min="1.3" max="4"></span></label>
        <label class="ol-field">Base layers <span class="ol-input"><input id="base_layers" type="number" step="1" min="1"></span></label>
        <label class="ol-field">Line layers <span class="ol-input"><input id="art_layers" type="number" step="1" min="1" max="10"></span></label>
        <label class="ol-field">Print speed <span class="ol-input unit"><input id="speed" type="number" step="1" min="1"><small>mm/s</small></span></label>
        <p class="ol-muted" id="facts"><span id="stack"></span> Line width <span id="mWidth">-</span>, most flow <span id="mFlow">-</span>. Nozzle and layer height come from your presets.</p>
        <input id="nozzle" type="hidden" value="0"><input id="layer_height" type="hidden" value="0">
      </details>

      <details class="group">
        <summary>Test prints</summary>
        <p class="ol-muted">Your photo as 13 small numbered drafts: every style with coarser and finer detail, on two plates. Print them, pick the number you like, and set the same style and spacing here.</p>
        <button type="button" class="ol-button quiet wide" id="sampler">Make the 13 drafts</button>
      </details>
    </div>

    <footer class="finish">
      <div id="checks"></div>
      <div class="stats ol-muted withPhoto"><span id="mLength">-</span> of line, <span id="mTime">-</span> to draw, plus the base</div>
      <button type="button" class="ol-button main" id="save" disabled>Add to plate</button>
      <div class="ol-muted" id="saveNote"></div>
      <ol class="steps" id="progress" hidden></ol>
      <div class="ol-muted" id="lastSlice"></div>
      <div id="msg" role="status"></div>
      <div class="path" id="path"></div>
    </footer>
  </aside>
</div>
<script>
/*TAB_SCRIPT*/
</script>
</body>
</html>
"""

PAGE_HTML = (
    _PAGE.replace("/*ONELINE_CSS*/", CSS).replace("/*TAB_STYLE*/", STYLE).replace("/*TAB_SCRIPT*/", SCRIPT)
)
