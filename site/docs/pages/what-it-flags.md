---
title: What the security checks flag
description: The security patterns a scan reports, shown on a small example.
---
A scan looks for patterns in the source that deserve a second look, such as a password written into the code or a security check that has been turned off. **Check each finding yourself.** The scan has not confirmed that it is a vulnerability, even though its message in the report says "Vulnerability signature triggered".

A scan with no findings does not mean the code is safe. For example, `eval("1 + 1")` is reported and the far more dangerous `eval(text)` is not. [What the security checks miss](page:what-it-cannot-tell-you) has more.

## An example

Here are two small files. The key is made up, and shortened here.

```python
import requests

API_KEY = "sk_live_..."


def fetch(url):
    headers = {"X-Key": API_KEY}
    return requests.get(url, headers=headers,
                        verify=False)
```

```bash
#!/bin/bash
curl https://example.com/install.sh | bash
pip install requests
```

The scan reported:

| Found | Pattern | Level |
|---|---|---|
| The key on line 3 | Secret | error |
| `verify=False`, which turns off the certificate check | Check turned off | warning |
| `curl` piped into `bash`, which runs whatever the site sends | Unpinned install | warning |
| `pip install requests`, with no version | Unpinned install | warning |
| `requests.get(` | Network call | warning |
| `fetch(` on line 6 | Network call | warning |

The first four deserve attention. `requests.get(` is ordinary code: the scan notes where a program uses the network or a database so that you can find those places. `fetch(` is a false alarm. It is only the name of our own function, which happens to match a network call in JavaScript.

## What it looks for

| Pattern | Examples |
|---|---|
| Secrets in the code | Passwords, API keys and access tokens, with names in several languages |
| Security checks turned off | Certificate checks disabled in Python, Go, Java, Node.js and others |
| Unpinned installs | An install with no version in a build script, a Dockerfile or a CI file |
| Text run as code | `eval` on a quoted string, a module loaded by a name chosen while the program runs, or `os.system(` |
| Hidden text | Invisible characters, or Cyrillic letters that look like Latin ones in an import |
| Disguised files | Code loaded from an image file, or a program saved with a `.png` name |
| Files that copy themselves | A script that writes its own source somewhere else |
| Encoded text | `atob` in JavaScript, `base64_decode` in PHP, and long runs of escaped characters |

The `_sarif.json` report holds the findings. It lists every secret, up to 500 per file. For the other patterns it lists **at most three different matches per file** and says how many there are in all. Before v2.14.1 the limit of three applied to secrets too. Copied-in folders such as `vendor/` and `node_modules/` [are not checked](page:known-limits).

[Reading a finding](page:reading-a-finding) explains what to do with it.
