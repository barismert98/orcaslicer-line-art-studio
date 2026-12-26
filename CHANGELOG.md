# Changelog

## 2.0.0
- 2026-12-25: The tab is rebuilt around your photo. It shows the print in your two filaments, and once more as seen from across the room. Drag and zoom to crop, hold a button to compare with the photo, or watch the line being drawn.
- 2026-12-25: The three styles are picked by eye from tiles that show your own photo: One path (TSP line), Pulse (waves) and Maze (Hilbert).
- 2026-12-25: A note says whether the photo will read as a line picture, and what to change if not.
- 2026-12-25: "Add to plate" replaces the separate steps: it adds the base and switches on the drawing step and the prime tower in the process preset. Before this, a plate sliced without that setting printed blank and nothing said so. A blank base now stops the slice with a message.
- 2026-12-25: Drawing is about three times faster. The One path line runs in smooth curves without long stray straights, Pulse follows the tone on both sides of each row and shows faces clearly, and Maze tiles fit any size.
- 2026-12-25: A drawing step that another plugin switched on after ours stays on when the next base goes to the plate. Before this, that plugin's base would have printed blank. If our base never arrives, because the load was canceled, that step comes back within a minute.
- 2026-12-25: A saved project opened where its drawing is not saved, such as on another computer, stops the slice with a message instead of printing a blank base.
- 2026-12-25: A project saved with an earlier version can be used again. OrcaSlicer said the plugin was missing and refused to slice, because the project names the old version. Opening the Line Art Studio tab now repairs that. What to do: open the project, open the Line Art Studio tab, slice and check the preview. The old drawing is not in the project file, and earlier versions kept only the last one. If the slice stops with "The base would print blank", or the preview shows another picture, delete the base in Prepare, add your photo again and press "Add to plate".
- 2026-12-25: A reopened project prints its own drawing, also when you have made a newer one of the same size since. Before this, the newer drawing was printed without a word.
- 2026-12-25: A project saved with Ctrl+S after a two-filament base was opened as a project is no longer overwritten or cleaned up by the plugin. OrcaSlicer saves such a project over the plugin's own base file without asking.
- 2026-12-25: "Update drawing" no longer changes the drawing of another project. A project saved under a second name shares its base with the first one, and an update in one replaced the drawing in both.
- 2026-12-25: Saved drawings are no longer deleted after the newest 40, so an old project keeps its drawing.
- 2026-12-25: With more than one plate, the button works on the selected plate. Before this, a base on any plate had its drawing replaced instead of the selected plate getting a base of its own.
- 2026-12-25: A blank base stops the slice also on printers whose G-code names objects only with `EXCLUDE_OBJECT_START`, such as Klipper ones.
- 2026-12-25: On printers other than Bambu Lab, a taller model beside the base no longer gets the line on its own top. The line goes to the base.
- 2026-12-25: With "Label objects" off, a project with our base stops the slice with a message instead of printing it blank, and the tab offers to switch the setting on.
- 2026-12-25: When a copy of the base stands on another plate, "Update drawing" says so and changes nothing. Before this, it changed the drawing on both plates.
- 2026-12-25: The art can share the plate with other models and be printed in copies. If the base lands on another model, the tab says to press Arrange.
- 2026-12-25: Pressing the button while the picture is still being drawn no longer finds the same line twice, so "Adding to the plate" lasts about half as long there.
- 2026-12-25: The sampler opens by itself as two plates in an empty project.
- 2026-12-25: The preview shows the line at its own width.
- 2026-12-25: Jobs saved with 1.0.0 and 1.2.1 still slice to the same line.
- 2026-12-02: New logo and tab icon in the plugin family's Kobalt palette.

## 1.2.1 (not published)
- 2026-11-26: The sampler project opens in OrcaSlicer 2.5.2 as a two-plate project. 1.2.0's file had no project settings, so 2.5.2 said it came from an old OrcaSlicer, loaded only the geometry and put all 13 drafts on one plate. The file is now an OrcaSlicer "published" project: it keeps your selected printer, process and filament presets and changes none of them; its only settings are the prime tower's place on each plate (x 15, y 220 mm, the corner each plate leaves free). Saved single jobs and their G-code are unchanged.

## 1.2.0 (not published)
- 2026-11-21: Sampler: the tab's new "Save sampler of all styles" button makes 13 small drafts from one picture (every style, every shape, and one-setting tone variations) and writes them as one two-plate X1C project. The slicing step finds each draft's object by name on the top layer and replaces only that object's block, so the sampler is sliced in OrcaSlicer and sent with Print plate like any job. Saved single jobs produce the same G-code as before.
- 2026-11-21: Fixed a Hilbert crash with a very small picture, where a cell thinner than a pixel at the far edge read past the picture. Lines that worked before are unchanged.

## 1.1.0 (not published)
- 2026-11-16: Two new styles, asked for by the user: frequency waves and an adaptive Hilbert curve. TSP output is unchanged.

## 1.0.0
- 2026-11-10: Published: Orca Cloud listing `3f3d02f5-8199-414c-9eaf-1f075a954aa6` and GitHub `barismert98/orcaslicer-line-art-studio`, release v1.0.0.
- 2026-11-10: First public version. Same behavior as 0.4.0.

## 0.4.0 (not published)
- 2026-11-10: Frame shapes: square, circle, rectangle, oval, rounded rectangle, hexagon. The picture, the line and the base follow the shape.
- 2026-11-10: Two-filament bases share vertices, so curved ones slice.
- 2026-11-10: Listing pictures from the real tab and slicer preview.

## 0.3.0 (not published)
- 2026-11-10: Automatic tone preparation, on by default; older jobs count as off.
- 2026-11-10: New defaults from the benchmark: detail spacing 1.3, contrast 1.25.
- 2026-11-10: Sliders with number fields for detail spacing, contrast and gamma. The tone card starts open.

## 0.2.0 (not published)
- 2026-11-09: `tools/benchmark.py`: the factory's art benchmark at fixed settings. The plugin itself is unchanged.
- 2026-11-09: New logo and tab icon, the line specimen chosen by the user.
- 2026-11-09: One-screen workbench tab in the OneLine family look: settings with advanced ones folded, picture, large preview, stats, a Before you slice list and a Save button always in view. Jobs and G-code output are unchanged.

## 0.1.0 (not published)
- 2026-11-09: Copied from Flow Line Art 1.0.1 and renamed. Flow-based modes, calibration and the flow multiplier removed.
- 2026-11-09: Built to the OneLine family rules: mode interface, job `mode`, own-object check.
- 2026-11-09: TSP line art: tone-driven points joined into one self-avoiding, constant-width line on a square base.
