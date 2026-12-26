<p align="center"><img src="branding/logo-320.png" width="96" alt="Line Art Studio logo"></p>

# Line Art Studio

![The Line Art Studio tab with a cat drawn in one unbroken line](docs/images/tab.png)

*The Line Art Studio tab: a photo of a cat drawn as one unbroken line.*

Also on [Orca Cloud](https://cloud.orcaslicer.com/app/plugins/shared-plugins/3f3d02f5-8199-414c-9eaf-1f075a954aa6).

Turn a photo into a print made of one unbroken line. The line never crosses itself and keeps one width all the way. Dark parts of the picture appear because the line winds more tightly there. You see the result in your own two filaments before you print, and the nozzle draws it when you slice.

**How to use**

1. Load two filaments that contrast, such as cream and black. Save your process preset if it has unsaved changes.
2. Open the Line Art Studio tab and choose a photo, drop one, or paste one.
3. Read the note at the top right. It says whether the photo will read as a line picture and what to change if not.
4. Pick a style. The three tiles show your own photo in each of them:
   - **One path** wanders like a pen that never lifts. Best for faces.
   - **Pulse** runs in rows that shake faster in the dark, like a sound wave.
   - **Maze** folds finer in the dark. It carries the most detail.
5. Drag the picture and zoom until the crop is right. The small picture shows the print from across the room. "Hold to see photo" compares it with the original, and "Watch it draw" follows the nozzle.
6. Press **Add to plate**. The base comes in, and the drawing step is switched on in your process preset.
7. Press **Slice plate** in Prepare. The preview shows the line on the base.

OrcaSlicer asks for permission the first time: when the plugin loads, whether it may create a thread, and at the first Add to plate, whether it may read the base file it just made and use the Python open event. Answer Yes each time.

**Good to know**

- **Size:** faces come out best at about 150 mm. In the darkest areas the line covers about half of the surface, so look at the print from a step back.
- **Drawing step:** this is the "Slicing Pipeline Plugin" setting (Process, Others). The tab switches it on together with the prime tower, which keeps the color change clean. If you load another process preset, press "Switch on" in the tab. Prints that are not from this plugin stay as they are.
- **Other models:** the art can share the plate with other models and be printed in copies. Give the line its own filament. OrcaSlicer puts the base in the middle of the bed, so press Arrange if it lands on another model.
- **Label objects:** keep this setting on (Process, Others). It is on by default, and the drawing step finds the base by the names it writes. With it off, the slice stops and the tab offers to switch it on.
- **Printers other than Bambu Lab:** OrcaSlicer runs the drawing step at export there. The preview shows a plain base, and the line is in the exported file.
- **Changing the picture:** after a change, press "Update drawing" and slice again. If the shape, size or colors changed, delete the old base first. The tab says so when it is needed.
- **Projects saved with an earlier version:** a project file holds the base, not the drawing. Open the project, then open the Line Art Studio tab; a message that the plugin is missing goes away. Slice and check the preview. Only the last drawing you saved with 1.0.0 can still be there. If the slice stops with "The base would print blank", or the preview shows another picture, delete the base in Prepare, add your photo again and press **Add to plate**.
- **Adding the base by itself** works on Windows. On other systems, drag the file that the tab names onto the plate.

**Test prints**

The sampler prints 13 small numbered drafts of your photo on two plates, with every style and frame shape. It needs an empty project, two filaments and a bed of at least 256 mm. The plates open by themselves. Slice and print one, then the other. The plugin keeps one job at a time: saving a sampler replaces the saved drawing, and the other way round.

Step by step with pictures: [How-to guide](docs/how-to/README.md).

Everything runs on your computer, and your photo is not uploaded. License: GPL-3.0-or-later.

Printed something? Leave a comment with a photo and your settings.
