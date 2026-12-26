"""Layout of the tab, on top of the OneLine family's shared controls."""

STYLE = r"""
html, body { height: 100%; margin: 0; }
body { overflow: hidden; }
[hidden] { display: none !important; }
.tab { display: grid; grid-template-columns: minmax(0, 1fr) 372px; height: 100vh; }
.work { display: flex; flex-direction: column; min-width: 0; min-height: 0; padding: 14px 20px 12px; }
.head { display: flex; align-items: baseline; gap: 12px; }
.head h1 { margin: 0; font-size: 17px; font-weight: 600; }
.grow { flex: 1; }
.tab .ol-button { width: auto; }
.tab .ol-button.wide, .tab .ol-button.main { width: 100%; }

.stage { position: relative; flex: 1; min-height: 220px; margin: 8px 0; }
.stage > canvas { position: absolute; inset: 0; width: 100%; height: 100%; outline: none; touch-action: none; }
.stage.crowded > canvas { width: calc(100% - 112px); }
.stage > canvas:focus-visible { outline: 2px solid var(--ol-ok); outline-offset: -2px; border-radius: var(--ol-radius); }
.hasPhoto .stage > canvas { cursor: grab; }
.hasPhoto .stage > canvas.moving { cursor: grabbing; }
.stage.over { outline: 2px dashed var(--ol-ok); outline-offset: -6px; border-radius: 12px; }
.invite { position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%); display: flex; flex-direction: column; align-items: center; gap: 10px; width: 300px; text-align: center; color: var(--ink, inherit); }
.invite strong { font-size: 22px; font-weight: 600; }
.invite .ol-button { margin-top: 6px; padding: 0 22px; height: 38px; }
.invite .textLink { color: inherit; opacity: .8; }
.hasPhoto .invite { display: none; }
.working { position: absolute; left: 50%; bottom: 14px; transform: translateX(-50%); padding: 7px 14px; border-radius: 6px; background: var(--orca-fg); color: var(--orca-bg); font-size: 13px; white-space: nowrap; }
.textLink { background: none; border: 0; padding: 0; font: inherit; color: var(--ol-ok); text-decoration: underline; text-underline-offset: 3px; cursor: pointer; }

.tab:not(.hasPhoto) .withPhoto { visibility: hidden; }
.afar { position: absolute; right: 0; bottom: 0; margin: 0; pointer-events: none; text-align: center; }
.afar canvas { display: block; width: 92px; height: 92px; margin: 0 auto 4px; }
.afar figcaption { font-size: var(--ol-small); color: var(--orca-muted); }
.tools { display: flex; align-items: center; gap: 12px; }
.ol-slider.zoom { grid-template-columns: auto minmax(0, 1fr); width: 230px; margin: 0; }

.styles { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-top: 10px; }
.styles button { display: flex; align-items: center; gap: 12px; padding: 8px 12px 8px 8px; text-align: left; background: none; border: 2px solid transparent; border-radius: 8px; color: inherit; font: inherit; font-size: 12px; cursor: pointer; min-width: 0; }
.styles button:hover { background: var(--ol-surface-2); }
.styles button.on { border-color: var(--ol-ok); background: var(--ol-surface); font-weight: 600; }
.styles canvas { width: 15vh; min-width: 76px; max-width: 45%; aspect-ratio: 1; flex: none; transition: opacity .2s; }
.styles b { display: block; margin-bottom: 3px; font-size: 14px; font-weight: 600; }
.styles small { display: block; font-size: 12px; line-height: 1.4; font-weight: 400; color: var(--orca-muted); }
.styles canvas.waiting { opacity: .35; }

.panel { display: flex; flex-direction: column; min-height: 0; background: var(--ol-surface); border-left: 1px solid var(--ol-line); }
.settings { flex: 1; min-height: 0; overflow-y: auto; padding: 4px 16px 12px; scrollbar-width: thin; scrollbar-color: var(--ol-line) transparent; }
.group { padding: 12px 0; border-bottom: 1px solid var(--ol-line); }
.group:last-child { border-bottom: 0; }
.group h2, .group summary { margin: 0 0 8px; font-size: 13px; font-weight: 600; }
.group summary { margin: 0; cursor: pointer; }
.group[open] summary { margin-bottom: 8px; }
.group p { margin: 8px 0; }
.wide { margin-bottom: 6px; }
.verdict { margin-top: 12px; padding: 10px 12px; border-left: 3px solid var(--ol-ok); background: var(--ol-surface-2); border-radius: 0 6px 6px 0; }
.verdict.todo { border-color: var(--ol-warn); }
.verdict strong { display: block; margin-bottom: 2px; }
.fixes { display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap; }
.slotRow { display: grid; grid-template-columns: 40px auto minmax(0, 1fr); align-items: center; gap: 10px; margin-bottom: 6px; }
.slots { display: flex; gap: 6px; flex-wrap: wrap; }
.slots button { width: 28px; height: 28px; padding: 0; border-radius: 50%; border: 1px solid color-mix(in srgb, var(--orca-fg) 35%, transparent); cursor: pointer; }
.slots button.on { outline: 2px solid var(--ol-ok); outline-offset: 2px; }
.slotName { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; padding-left: 4px; }
.slotFoot { padding-left: 50px; font-size: 12px; }
.shapes { display: flex; gap: 6px; margin-bottom: 8px; }
.shapes button { flex: 1; min-width: 0; padding: 0; height: 40px; display: grid; place-items: center; background: none; border: 1px solid var(--ol-line); border-radius: 6px; color: inherit; cursor: pointer; }
.shapes button.on { border-color: var(--ol-ok); box-shadow: inset 0 0 0 1px var(--ol-ok); }
.shapes button:disabled { opacity: .3; cursor: default; }
.shapes svg { width: 26px; height: 22px; fill: none; stroke: currentColor; stroke-width: 1.6; }
.tick { display: flex; align-items: center; gap: 8px; margin-top: 8px; cursor: pointer; }
.tick input { accent-color: var(--ol-ok); margin: 0; }

.finish { padding: 12px 16px 14px; border-top: 1px solid var(--ol-line); background: var(--orca-bg); display: flex; flex-direction: column; gap: 8px; }
.tab .ol-button.main { height: 42px; font-size: 15px; font-weight: 600; }
.tab .ol-button:disabled { opacity: .45; cursor: default; }
.finish > div:empty { display: none; }
.stats { font-variant-numeric: tabular-nums; }
.check { padding: 8px 10px; border-left: 3px solid var(--ol-warn); background: var(--ol-surface-2); border-radius: 0 6px 6px 0; }
.check + .check { margin-top: 6px; }
.check.bad { border-color: var(--ol-error); }
.check .textLink { margin-left: 4px; }
.steps { list-style: none; margin: 0; padding: 0; display: grid; gap: 5px; }
.steps li { display: grid; grid-template-columns: 20px 1fr; gap: 8px; color: var(--orca-muted); }
.steps li::before { content: "\25CB"; text-align: center; }
.steps li.done::before { content: "\2713"; color: var(--ol-ok); font-weight: 700; }
.steps li.now { color: inherit; font-weight: 600; }
.steps li.now::before { content: "\25CF"; color: var(--ol-ok); }
.path { font-size: 12px; overflow-wrap: anywhere; user-select: all; }

@media (max-width: 1000px) {
  .tab { grid-template-columns: minmax(0, 1fr) 316px; }
  .hint { display: none; }
  .styles button { flex-direction: column; align-items: center; gap: 4px; padding: 8px; text-align: center; }
  .styles canvas { max-width: 100%; }
  .styles small { display: none; }
}
"""
