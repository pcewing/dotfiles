# AGENTS.md

## Project Overview

A dotfiles management system with a hybrid provisioning approach:

- `bootstrap.sh` — plain Bash. Installs the minimum needed to run the `dot`
  CLI and installs the `dot` package editable with pipx.
- `dot provision` — Python provisioners that install everything else
  (apt packages, pip tools, Docker, version-tracked binaries, system config,
  and dotfile links).

It supports Linux host types (desktop, server, WSL) plus a Windows bootstrap
path. App configs live in `config/` and are linked into the home directory by
the `links` provisioner from `links.json`, or copied (marked read-only) on
Windows.

There is no test suite, so "run a single test" does not apply.

## Common Commands

### Fresh Install

```bash
./bootstrap.sh
dot provision --host <host-name>
# e.g. dot provision --host personal-desktop
```

Host names and their tags come from `hosts.json`. `DOT_HOST` may be set in
`~/.localrc` to avoid passing `--host`.

### Apply Config Changes

```bash
dot provision links        # only re-create symlinks
```

### Deprovision a Nix Host

```bash
./deprovision-nix.sh
```

Removes the Home Manager generated files and replaces store symlinks with links
into this repository. See `provision_analysis.md` for the migration analysis.

### Python CLI (`dot`)

`bootstrap.sh` installs the package editable with its `dev` extras using pipx
(`pipx install --force --editable ".[dev]"`), so `dot` is on `PATH` in
`~/.local/bin` without a virtualenv to activate. On Windows it is installed into
the global Python with `python -m pip install -e ".[dev]"`. Subcommands:

- `dot provision [components]` — run provisioners (`--dry-run`, `--host`, `-t/--tags`, `--upgrade`, `--no-update`, `--no-version-cache`)
- `dot links <init|clean|diff|backport>` — manage dotfile links from `links.json`; `diff`/`backport` are Windows-only
- `dot tidy [PATH...]` — format Python (ruff: import sorting, unused-import removal, formatting); `-d/--dry-run`
- `dot lint [PATH...]` — lint Python (ruff format check, ruff check, mypy); accepts files or directories; exits non-zero on findings
- `dot git-sync` — sync the current repo with a remote (`-d/--dry-run`, `-v`)
- `dot status` — print dotfile repo status
- `dot fd <choose|add|edit|update|remove|prune>` — fzf directory registry
- Global `-l/--log-level debug|info|warn|error|crit`

### Type Checking / Formatting

```bash
make mypy      # type-check all Python files
make fmt-lua   # format all Lua files with stylua
make bootstrap # run ./bootstrap.sh
make provision # run dot provision
.github/scripts/dotfiles_lint.sh # check Lua formatting and run `dot lint` (no make needed)
```

The whole repo is expected to be `dot lint`-clean, and
`.github/scripts/dotfiles_lint.sh` enforces it.

Python is formatted and linted with ruff; its configuration lives in
`[tool.ruff]` in `pyproject.toml`. Run `dot lint` as the pre-commit check for
Python changes (and `dot tidy` to fix imports and formatting). Type hints are
encouraged; validate with `make mypy`.

Lua (`config/nvim/`, `config/wezterm.lua`) is formatted with stylua using
`.stylua.toml` (4 spaces, 120 columns, single quotes preferred) — run
`make fmt-lua` before committing Lua changes. Hand-aligned columns are not
preserved, so don't align code by hand.

## Architecture

### Bootstrap (`bootstrap.sh`)

Installs the prerequisite apt packages (Python, pipx, build tools, download
tools), then installs the `dot` package editable with pipx. Keep this list
small; everything else belongs in a provisioner. Options: `--dir`,
`--no-update`, `--provision`.

The `pip` provisioner re-installs the `dot` package into whichever Python runs
the CLI (the pipx virtualenv). Python packages needed outside it, such as
`pynvim`, come from apt (`python3-*`) so they are installed globally.

### Provisioners (`src/dot/lib/provision/`)

- `provisioner.py` — `ProvisionerArgs` and the provisioner interfaces.
- `tag.py` — `x11`, `wsl`, and `gaming` tags plus auto-detection.
- `system_provisioner.py` — component registry and ordered execution.
- `provisioner_*.py` — one module per component.

`dot provision` runs components in registry order, so dependencies are honored:
`apt` first (installs packages other components need), then `pip`, `pipx`, development
toolchains, version-tracked tools (including `stylua`), `links`, `dot` completion,
`wsl`, `system` (sets `update-alternatives` for the `neovim`/`kitty` binaries),
`docker`, and `win32yank`.

Components use the shared helpers in `src/dot/lib/common/` (`apt.py`,
`pip.py`, `pipx.py`, `github.py`, `archive.py`, `shell.py`, `alternatives.py`,
`version_cache.py`, etc.). The version-tracked components cache the latest
release in `version_cache.yaml` (gitignored) so GitHub lookups are not
repeated on every run.

To add a component: create `provisioner_<name>.py` implementing
`IComponentProvisioner`, then register it in `_COMPONENT_PROVISIONERS` in
`system_provisioner.py`.

### Host profiles (`hosts.json`)

Maps each machine name to a list of tags. `dot provision --host <name>` (or
`DOT_HOST`) resolves those tags; `-t/--tags` overrides them, and with neither
the tags are auto-detected.

### Dotfile links (`links.json`)

Source of truth for mapping `config/` files into the home directory. The
`links` provisioner and `dot links init/clean` both use it. Add new dotfiles
here and run `dot provision links`.

### Config files (`config/`)

Application configs that get linked into the home directory: `bash/`, `nvim/`,
`i3`, `sway`, `kitty.conf`, `wezterm.lua`, `alacritty/`, `flavours/` (base16
schemes and templates). The names here map to destinations in `links.json`.

### Python CLI (`src/dot/`)

`cli/cli.py` is the argparse entry point (`dot = "dot.cli.cli:main"` in
`pyproject.toml`) and registers each subcommand. Each subcommand is a module or
subpackage in `src/dot/cli/` exposing `add_<name>_parser(subparsers)` that sets
a `func` default. Shared logic lives in `src/dot/lib/common/`.

### Utility scripts (`bin/`)

Standalone scripts not managed by provisioning: `set-theme`, `i3-util.sh`,
`startup.sh`, `fuzzy-fm`, and assorted helpers. Some are Python.

### Docs

- `doc/` — `setup_ubuntu.md`, `setup_windows.md`, `theme.md`, `todo.md`.
- `provision_analysis.md` — inventory and analysis of the former Nix/Home
  Manager setup (historical reference for the migration).
