Version 2.0.0 · OrcaSlicer 2.5

# Line Art Studio: how-to guide

Line Art Studio turns a photo into one unbroken line that never crosses itself, printed on top of a thin base. The line keeps one width all the way. Dark parts of the picture appear because the line winds more tightly there.

1. [Install, subscribe and activate](#1-install-subscribe-and-activate)
2. [Where the tab is](#2-where-the-tab-is)
3. [Your first line art, step by step](#3-your-first-line-art-step-by-step)
4. [The settings](#4-the-settings)
5. [Printing tips for an X1 Carbon with AMS](#5-printing-tips-for-an-x1-carbon-with-ams)
6. [Projects saved with an earlier version](#6-projects-saved-with-an-earlier-version)
7. [Troubleshooting](#7-troubleshooting)

> Every picture in this guide is a capture of a real OrcaSlicer window, with its version in the caption. The cat is a public domain (CC0) photo by Stefan van der Walt.

## 1. Install, subscribe and activate

Line Art Studio is published on Orca Cloud, OrcaSlicer's plugin catalog. It needs OrcaSlicer 2.5.0 or later.

1. **Open the Plugins dialog.** In OrcaSlicer, open the main menu (the **☰** button next to **File**, at the top left) and choose **Plugins**.

![OrcaSlicer's main menu: Edit, View, Preferences, Open Speed Dial, Preset Bundle, Sync Presets, Plugins (highlighted) and Help.](orca-menu-plugins.png)

*OrcaSlicer 2.5.2 · The main menu. **Plugins** opens the Plugins dialog.*

2. **Find Line Art Studio on Orca Cloud and subscribe.** In the Plugins dialog, press **Install plugin**. It opens Orca Cloud in your browser: sign in, find **Line Art Studio** and press **Subscribe** there. Back in the Plugins dialog, press **Refresh**. Line Art Studio appears in the list with **Subscribed** in the Source column, and OrcaSlicer downloads and installs it.

![The top of the Plugins dialog: a search box, the Refresh and Install plugin buttons, and the Activate, Name, Plugin Version, Source and Status columns.](orca-plugins-dialog-top.png)

*OrcaSlicer 2.5.2 · The top of the Plugins dialog. **Install plugin** opens Orca Cloud, where the **Subscribe** button is. **Refresh** then brings the plugin into this list.*

3. **Activate it.** Tick the plugin's box in the **Activate** column. An installed plugin that is not activated adds no tab and no drawing step. The arrow before the name shows its two parts, the **Line Art Studio** tab (Pages) and the **Line Art Studio G-code** drawing step (Slicing Pipeline). Keep both ticked.
4. **Allow the background thread, once.** The first time the plugin loads, OrcaSlicer asks whether it may create a thread. Choose **Yes**. The plugin then computes the line in the background, so the tab stays quick while it works. You can change the answer later in the Plugins dialog, on the **Permissions** tab.

![OrcaSlicer dialog titled Plugin permissions: Plugin Line-Art-Studio is requesting permission to create a thread, with Yes and No buttons.](orca-permission-prompt.png)

*OrcaSlicer 2.5.2 · The permission question. Choose **Yes**.*

## 2. Where the tab is

Once activated, Line Art Studio adds its own tab to the row of tabs at the top of the OrcaSlicer window, after **Prepare**, **Preview**, **Device**, **Project** and **Calibration**. If the window is narrow and you have several plugin tabs, some of them move behind a menu button at the end of the row.

![The empty Line Art Studio tab](orca-tab-empty.png)

*OrcaSlicer 2.5.3 · The Line Art Studio tab before a photo is chosen.*

## 3. Your first line art, step by step

This walk-through makes a 150 mm square in two filaments, on a Bambu Lab X1 Carbon with a 0.4 mm nozzle.

1. **Load two filaments.** In Prepare, have two filaments that contrast in the filament list, such as cream and black. Save your process preset if it has unsaved changes.
2. **Choose a photo.** Open the Line Art Studio tab and choose a photo, drop one, or paste one. Drag the picture to move it and zoom until the crop is right. The small picture shows the print from across the room.

![The tab with a cat drawn in the One path style](orca-tab-one-path.png)

*OrcaSlicer 2.5.3 · A photo of a cat in the **One path** style, with Contrast at 2. The tiles below show the same photo in all three styles.*

3. **Read the note at the top right.** It says whether the photo will read as a line picture, and what to change if not. *Too much fine detail* means get closer to the face or print larger. *Too even* means light and dark are close together: raise **Contrast**.
4. **Pick a style.** The three tiles show your own photo in each style. **One path** wanders like a pen that never lifts and is best for faces. **Pulse** runs in rows that shake faster in the dark, like a sound wave. **Maze** folds finer in the dark and carries the most detail.

![The same photo in the Pulse style](orca-tab-pulse.png)

*OrcaSlicer 2.5.3 · The same photo in the **Pulse** style.*

![The same photo in the Maze style](orca-tab-maze.png)

*OrcaSlicer 2.5.3 · The same photo in the **Maze** style.*

5. **Check the filaments, the shape and the size.** Under **Filaments**, the colors on the page are those of your project. **Swap base and line** turns them round. Under **Shape and size**, pick one of six shapes and a size. Faces come out best at about 150 mm. **Hold to see photo** compares the line with the photo, and **Watch it draw** follows the nozzle.
6. **Press Add to plate.** The base comes in, and the tab switches on the drawing step and the prime tower in your process preset. The first time, OrcaSlicer asks whether the plugin may read the base file it just made, then whether it may use the Python open event. Choose **Yes** to both. OrcaSlicer puts the base in the middle of the bed, so press **Arrange** in Prepare if it lands on another model.

![The base on the plate in Prepare](orca-prepare-base.png)

*OrcaSlicer 2.5.3 · The base on the plate after **Add to plate**. The line isn't shown here; it appears in the preview.*

7. **Slice.** Press **Slice plate** in Prepare. The drawing step replaces the top of the base with the line, and the tab's list shows **Sliced, with the line in it**.
8. **Check the preview, then print.** On a Bambu Lab printer the Preview tab shows the line on the base. On other printers OrcaSlicer runs the drawing step at export: the preview shows a plain base, and the line is in the exported file.

![The sliced plate in Preview](orca-preview-line.png)

*OrcaSlicer 2.5.3 · The sliced plate in **Preview**, with the line on the base.*

To change the picture afterwards, change it in the tab, press **Update drawing** and slice again. If the shape, the size or the colors changed, delete the old base in Prepare first. The tab says so when it is needed.

## 4. The settings

The line is drawn again a moment after each change.

| Setting | What it does | Default and range |
|---|---|---|
| Base, Line | Which filament of the project prints the base and which prints the line. | The project's filaments |
| Same filament for both | Shown when Base and Line are one filament. **Pause to change it** stops the print before the line, so you can swap the filament by hand. | Pause to change it |
| Shape | Square, Circle, Hexagon, Rectangle, Rounded rectangle or Oval. The picture is cropped to it and the line stays inside. | Square |
| Size, or Width and Height | The size of the art on the plate. Below 100 mm only bold shapes read well. | 150 mm; at least 60 mm per side |
| Contrast | Spreads light and dark apart. Raise it for a flat or pale photo. | 1.25 |
| Darkness | Above 1 gives the middle tones more line, below 1 less. | 1.0 |
| Draw the light parts instead of the dark ones | For a light line on a dark base, so the picture does not come out as a negative. | Set from your two filaments |
| Even out the light and sharpen | Stretches the photo across its light-to-dark range. Leave it on for most photos. | On |
| Line width | The width of the printed line. | 0.42 mm on a 0.4 mm nozzle |
| Detail spacing | How close the line may come to itself, as a multiple of its width. Lower gives more detail and a longer line. | 1.3; 1.3 to 4 |
| Base layers | How thick the base is. | 4 |
| Line layers | How many layers the line is stacked. More give a raised line. | 1; 1 to 10 |
| Print speed | The speed of the line. The filament's own flow limit can hold it lower. | 40 mm/s |

The nozzle and the layer height come from your presets.

![The side panel with Fine settings open](orca-tab-fine-settings.png)

*OrcaSlicer 2.5.3 · The side panel with **Fine settings** open.*

**Test prints:** **Make the 13 drafts** prints your photo as 13 small numbered drafts on two plates, with every style and shape. It needs an empty project, two filaments and a bed of at least 256 mm.

## 5. Printing tips for an X1 Carbon with AMS

These tips assume a Bambu Lab X1 Carbon with AMS and a Cool Plate SuperTack.

- **Pick a strong contrast.** In the darkest areas the line covers about half of the surface, so dark areas read as dense texture, not solid black. White and black work best. Similar colors wash the picture out.
- **Go big for faces.** About 150 mm reads well for a face. Look at the print from a step back.
- **Keep the prime tower on.** It cleans the nozzle at the color change, so the line starts in its own color. The tab switches it on for you.
- **Set the bed type** in OrcaSlicer to the plate that is on the printer, so the bed temperature matches.
- **Give the line its own filament** when other models share the plate.

## 6. Projects saved with an earlier version

A project file holds the base, not the drawing. Version 1.0.0 also kept only the last drawing you saved. So a project from 1.0.0 may need its photo once more:

1. **Open the project.** OrcaSlicer may say that the Line Art Studio plugin is missing, because the project names the old version.
2. **Open the Line Art Studio tab.** This renews the entry in the project, and the message goes away.
3. **Slice and check the preview.** If it shows the right line, there is nothing more to do.
4. **If the slice stops, or the preview shows another picture,** delete the base in Prepare, add the photo again in the tab, set the size and the style, and press **Add to plate**. Then slice again and save the project.

When the drawing is not there, the slice stops with *The base would print blank.* and the print button stays gray, so nothing blank is printed. From 2.0.0 on, each project finds its own drawing again on the computer that made it. On another computer, add the photo again.

## 7. Troubleshooting

**The slice stops with "The base would print blank."**

The project has a Line Art Studio base, but the drawing for it is not on this computer. Delete the base in Prepare, add your photo in the tab, press **Add to plate** and slice again. See [Projects saved with an earlier version](#6-projects-saved-with-an-earlier-version).

**OrcaSlicer says the Line Art Studio plugin is missing**

The project was saved with another version of the plugin. Make sure the plugin is activated in the Plugins dialog, then open the Line Art Studio tab. If the message stays, check that **Line Art Studio G-code** is ticked under the plugin's name.

**The tab says "The drawing step is off, so the plate would print blank."**

Another process preset was loaded after the base went in. Press **Switch on** next to the message. By hand, the setting is **Slicing Pipeline Plugin** in the process settings, under **Others**. Prints that are not from this plugin stay as they are, so it can stay on.

![The process settings' Others page: Slicing Pipeline Plugin with the Add plugin button and Line Art Studio G-code listed under it.](orca-process-others.png)

*OrcaSlicer 2.5.2 · The drawing step on the process preset's **Others** page.*

**The slice says Label objects is off**

The drawing step finds the base by the names that this setting writes. Turn on **Label objects** in the process settings, under **Others**, and slice again. The tab also offers to switch it on.

**The base on the plate has another size, shape or color**

The shape, the size or the filaments were changed after the base went in. Delete the base in Prepare, then press the button again.

**The slice names a different layer height, nozzle or filament**

A preset or the base's filaments changed after the drawing was made. Open the tab again, delete the base in Prepare, press **Add to plate** and slice.

**The line is not in the preview**

On a Bambu Lab printer, make sure you sliced after the last press of the button. On other printers the preview shows a plain base, and the line is in the exported file.

**The picture is too light to draw**

Raise **Contrast** or **Darkness**, keep **Even out the light and sharpen** on, and check **Draw the light parts instead of the dark ones**.

**You answered No to the thread permission**

The plugin still works, but OrcaSlicer waits while each line is computed. To allow it, open the Plugins dialog, select Line Art Studio and turn on threading on the **Permissions** tab.

---

Line Art Studio 2.0.0 for OrcaSlicer 2.5. Free and open source, GPL-3.0-or-later. Source: [github.com/barismert98/orcaslicer-line-art-studio](https://github.com/barismert98/orcaslicer-line-art-studio).
