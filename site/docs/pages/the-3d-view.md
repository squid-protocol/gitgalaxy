---
title: Reading the 3D view
description: What the shapes, sizes, colors and lines mean, and how to open your own scan.
---
The [viewer](https://gitgalaxy.io/) draws a repository as a map you can move around in. **Each glowing shape is one file.** Files from the same folder sit together, with the largest in the middle.

![The hiredis library in the 3D viewer. Clusters of glowing shapes, colored from blue to red.](/docs/images/viewer-color.jpg)

*hiredis, a small C library, colored by cognitive load: how much a reader has to keep in mind. Blue is low and red is high.*

## What you are looking at

| You see | It means |
|---|---|
| A large shape | A file with more code, more decisions and more parameters |
| A smooth ball | More than a quarter of the file's lines are comments or blank |
| An angular shape | A larger share of the lines is code. The sharper the shape, the fewer comments and blank lines |
| A small dot | A file with little code. A long text file can be a dot too |
| Specks around a file | Its most complex functions, 12 at most. A longer function sits farther out, and one with more parameters is slightly bigger |
| A brighter glow | More files import this one. This applies only until you choose a color |
| The ring in the middle | The files the scan skipped. Click it to see how many. The `_audit.json` report lists them |

Height means nothing. Neither does the distance between two folders. They only keep the clusters from overlapping.

## Choosing what the color shows

At first the colors are only decoration. Open the `MANAGEMENT` tab and pick a measurement under `STRUCTURAL EXPOSURE`. Blue is low, red is high, and gray means it was not measured.

A few choices use other colors. `LANGUAGE IDENTITY` gives each language its own color, for example.

Red marks a file to look at first. It does not mean the code is bad, and [Known limits](page:known-limits) explains why.

## Seeing what depends on what

Turn on `NETWORK` to draw the imports between files. To keep the picture readable, it leaves out files that only one other file imports. On a slow computer or a very large repository it leaves out more.

![The same view with import lines switched on. Many curved lines meet at a few files.](/docs/images/viewer-network.jpg)

*The same view with the imports drawn. A file where many lines meet is one that much of the library relies on.*

For one file, click it. The panel lists the files that import it and the files it imports. Set the selection mode to `CONSTELLATION` to select a whole folder instead.

## Moving around

| To | Do this |
|---|---|
| Slide the view | Drag with the left mouse button |
| Turn it | Drag with the right mouse button |
| Zoom | Scroll |
| Find a file | Type two letters of its name in the search box |
| Start again | `RESET FOCUS` |

## Opening your own scan

```bash
gitgalaxy scan path/to/repository --emit-gpu
```

Drag the file ending in `_gpu.json` onto the [viewer](https://gitgalaxy.io/). It opens in your browser and is not uploaded. A file over 50 MB may be too much for the browser, so the viewer asks first.
