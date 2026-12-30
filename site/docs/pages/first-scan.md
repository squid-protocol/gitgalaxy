---
title: Your first scan
description: Install GitGalaxy, scan a repository, and open the report that tells you where to start reading.
---
## Install

You need Python 3.11 or newer. GitGalaxy installs no other packages.

```bash
pip install gitgalaxy
export GITGALAXY_LICENSE_KEY="COMMUNITY_FREE_TIER"
```

The key above is for noncommercial use. It is the same for everyone and needs no signup. Without a key the scan still runs, after a license notice and a five-second wait. For a commercial key, write to [joe@gitgalaxy.io](mailto:joe@gitgalaxy.io).

## Scan

```bash
gitgalaxy scan path/to/repository --output reports/
```

The target can be a folder, a ZIP archive or a single file. Without `--output`, the reports go in the folder you run the command from. The scan also creates a small `.gitgalaxy/` folder inside the repository. It is a cache, so leave it out of your commits.

## Read the brief first

Open the file ending in `_galaxy_llm.md`. This is the architecture brief. It covers the repository as a whole, its most connected files, and the places that deserve a closer look.

The brief is long, about 12,000 words for a library of 75 files, and its first section is written for AI assistants. Skim the headings and read the parts you need.

The brief also works as context for an AI assistant. It quotes some comments from the code, so first run `gitgalaxy check secrets path/to/repository` to see whether they could contain a password or key. Then give the assistant the file and ask:

> Read this architecture brief, then tell me where to start reading this codebase.

If the brief is all you need, `--llm-only` skips the other reports. Despite its name, the option calls no AI model.

## Keep the scan offline

The scan runs on your computer and does not upload your code. To refuse every network call, add `--offline`.
