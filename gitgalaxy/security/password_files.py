# ==============================================================================
# GitGalaxy
# Copyright (c) 2026 Joe Esquibel
#
# This source code is licensed under the PolyForm Noncommercial License 1.0.0.
# ==============================================================================
"""Files whose job is to hold passwords: `.env` and its variants, `.netrc`, cloud and Terraform credentials and the like.

A scan does not open them unless the user passes `--read-env-files` (owner, 2027-01-01: reading them needs permission).
The name alone decides, so nothing has to be read to find out.

On the list: a file whose own tool keeps credentials in it and whose docs say to keep it out of git, and a file that holds a
private key. Not on it: a file teams commit and review, such as a Kubernetes `secrets.yaml`, which `--fail-on-secrets` has to
check; and a `.crt`, `.cer` or `.pub`, which is the public half.
"""

import re

READ_ENV_FILES = "READ_ENV_FILES"  # the key in APERTURE_CONFIG that `--read-env-files` sets

_PASSWORD_FILE = re.compile(
    r"(?:\A|[/\\])(?:\.env(?:rc)?(?:[._~-][^/\\]*)?|[^/\\]+\.env"
    r"|(?:\.netrc|_netrc|\.pgpass|pgpass\.conf|\.npmrc|\.pypirc|\.my\.cnf|\.htpasswd|\.git-credentials"
    # private keys and key stores; a `.pem` can be a public certificate, but only its text tells
    r"|[^/\\]+\.(?:pem|key|ovpn|p12|pfx|jks|keystore|kdbx)"
    # private SSH keys; `id_rsa.pub` is the public half
    r"|id_(?:rsa|dsa|(?:ecdsa|ed25519)(?:_sk)?)|[^/\\]+\.ppk"
    # Terraform: variable values, state (it holds every secret in plain text), the CLI's tokens
    r"|[^/\\]+\.tfvars(?:\.json)?|[^/\\]+\.tfstate|\.terraformrc|terraform\.rc|credentials\.tfrc\.json"
    # cloud, container and package tools
    r"|\.aws[/\\]credentials|\.boto|\.s3cfg|application_default_credentials\.json"
    r"|(?:[^/\\]+[-_.])?service[-_]?account(?:[-_]?(?:key|creds?|credentials))?\.json"
    r"|\.docker[/\\]config\.json|\.dockercfg|\.dockerconfigjson|\.kube[/\\]config|kubeconfig|[^/\\]+\.kubeconfig"
    r"|\.(?:cargo|gem)[/\\]credentials(?:\.toml)?|\.m2[/\\]settings(?:-security)?\.xml"
    # secret stores and local settings of frameworks
    r"|\.vault-token|\.vault_pass(?:\.txt)?|rclone\.conf|\.streamlit[/\\]secrets\.toml|\.dev\.vars|local\.settings\.json)"
    r"(?:\.(?:bak|backup|old|orig|save)|~)*)\Z",
    re.I,
)

# Named like a key, but often public: a certificate, a repository's signing key, a VPN profile without a key in it.
_MAY_BE_PUBLIC = frozenset({".pem", ".key", ".ovpn"})


def may_be_public(extension: str) -> bool:
    """A closed file with this extension is left out with a warning; any other key store is reported by its name alone."""
    return extension.lower() in _MAY_BE_PUBLIC


def is_password_file(name: str) -> bool:
    """`name`: a path, or a bare file name. Pass the path when there is one: `config.json` is private only in `.docker`."""
    return _PASSWORD_FILE.search(name) is not None
