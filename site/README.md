# The gitgalaxy.io site and WebGPU viewer

[GitGalaxy](../README.md) / **site**

This folder holds the static site served at [gitgalaxy.io](https://gitgalaxy.io), including the WebGPU viewer that draws a scan as a 3D map.

The viewer reads the `<repo>_galaxy_gpu.json` file that `gitgalaxy scan` writes. It does not need your source code.

## In this folder

| Folder | What it holds |
|---|---|
| [`js/`](js/README.md) | The viewer's rendering code: `main.js` and the modules under `core/` |
| [`tools/`](tools/README.md) | Browser-side helpers (poster export, performance tiers, screen-reader tree, search) and the blog and gallery build scripts |
| [`vendor/`](vendor/README.md) | Third-party files (three.js, tween.js, fonts) served from this folder in place of a CDN |
| [`blog/posts/`](blog/posts/README.md) | One Markdown file per blog post; `tools/build_blog.py` builds the pages in `blog/` |
| `css/`, `config/` | Stylesheets and the color configuration (`config/colors.js`) |
| `museum/` | The gallery of pre-scanned repositories the viewer can open |
| `deploy/`, `DEPLOY.md` | The nginx configuration and the hand-deploy procedure for the server |

`index.html` is the viewer page. `app.py` is the Flask server for the poster checkout and is not needed to view a galaxy.

## Videos

Four recorded walkthroughs on YouTube.

| **Ruby on Rails** (network topology) | **Pandas** (dependencies) |
| :---: | :---: |
| [![Ruby on Rails Architecture](https://img.youtube.com/vi/XWWSd8LmoCM/maxresdefault.jpg)](https://youtu.be/XWWSd8LmoCM) | [![Pandas Architecture](https://img.youtube.com/vi/uReG4CdP5KI/maxresdefault.jpg)](https://youtu.be/uReG4CdP5KI) |
| **Kubernetes** (Go) | **Apache Fineract** (Java) |
| [![Kubernetes Architecture](https://img.youtube.com/vi/3ScQCSUBdZw/maxresdefault.jpg)](https://youtu.be/3ScQCSUBdZw) | [![Apache Fineract Architecture](https://img.youtube.com/vi/ycno7VARKWs/maxresdefault.jpg)](https://youtu.be/ycno7VARKWs) |

## What the viewer does

* **Rendering.** It is built on `three/webgpu` with shaders written in TSL (Three.js Shading Language). Files are drawn as instanced meshes with packed vertex attributes.
* **Layout.** Functions are placed around their parent file by golden-angle (Fibonacci) spacing in `js/core/data-parser.js`.
* **Color overlays.** A shader colors each file by one chosen metric of its Structural Surface Profile, such as [Connectivity](https://squid-protocol.github.io/gitgalaxy/08-14-api-exposure/), [Mutation Surface](https://squid-protocol.github.io/gitgalaxy/08-16-state-flux-exposure/), [Complexity Load](https://squid-protocol.github.io/gitgalaxy/08-05-cognitive-load/) or [Civil War](https://squid-protocol.github.io/gitgalaxy/08-12-civil-war/) (tabs against spaces).
* **Dependencies.** Selecting a file draws its inbound and outbound dependency lines.

## Local execution

Viewing a galaxy needs no backend. A dropped `<repo>_galaxy_gpu.json` is read by the browser's `FileReader` and parsed and rendered in the page. The viewer code does not upload it.

## Getting started

To view your own repository on gitgalaxy.io:

1. Install the engine with `pip install gitgalaxy`.
2. Scan your repository with `gitgalaxy scan /path/to/your/repo`.
3. Drop the resulting `<repo>_galaxy_gpu.json` onto [gitgalaxy.io](https://gitgalaxy.io).

To run the viewer on your own machine instead, serve this folder with any static HTTP server:

```bash
cd site
python3 -m http.server 8000
```

Then open `http://localhost:8000/index.html`. The page loads three.js and its fonts from `vendor/`, so it contacts no third party.

`app.py` is the gitgalaxy.io Flask server (poster checkout through Stripe and Printify). It needs `flask`, `requests`, `stripe` and `python-dotenv` plus their credentials, and serves on port 5000.
