# Viewer rendering code (`site/js/`)

[GitGalaxy](../../README.md) / [site](../README.md) / **js**

This folder holds the rendering code of the GitGalaxy WebGPU viewer: the entry script, the 3D engine, the layout math and the shaders.

The code runs in the browser. A dropped scan file is parsed and drawn in the page and is not sent to a server.

## Files

| File | What it does |
|---|---|
| `main.js` | The entry script. It starts the WebGPU renderer, reads a dragged-in JSON file with `FileReader`, loads gallery entries, and keeps the UI in step. |
| `core/galaxy-engine.js` | The Three.js/WebGPU scene. It builds the `InstancedMesh` groups, handles raycast picking, caps the pixel ratio, and draws the dependency lines. It packs per-file metadata into few vertex buffers to stay inside the 8-buffer limit of mobile GPUs. |
| `core/data-parser.js` | Turns the JSON into positions. It places functions around their parent file by golden-angle (Fibonacci) spacing and limits how many are drawn by a depth step. |
| `core/phase-6-shaders.js` | The shaders, written in TSL (Three.js Shading Language). They unpack the vertex attributes and color each file by the selected metric. |
| `core/materials.js` | Caches materials per theme and metric so a theme change does not leak them. |
| `core/metavisualizer.html` | A 2D dashboard over the same JSON: histograms with a log or linear scale, shown in an iframe of the viewer page. |

The helper modules the viewer loads beside these (poster export, performance monitor, screen-reader tree, search) are
in [`site/tools/`](../tools/README.md).

## Running it locally

The viewer needs no backend. Serve `site/` with any static HTTP server, since a page opened from `file://` cannot load its modules:

```bash
cd site
python -m http.server 8000
```

Open `http://localhost:8000/index.html` and drop your `<repo>_galaxy_gpu.json` onto the page.
