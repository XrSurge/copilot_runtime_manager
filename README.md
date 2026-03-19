# Copilot Runtime Manager

Python-distributed repair and runtime-management helpers for GitHub Copilot CLI.

Repo home:

- `https://github.com/xrsurge/copilot_runtime_manager`

Current behavior:

- installs an admin CLI: `copilot-runtime-manager`
- stages a managed Copilot runtime under `~/.local/share/copilot_runtime_manager/runtime`
- does not replace the host `copilot` executable until explicit takeover
- on Termux `aarch64`, it manages the npm-side Copilot runtime and native assets inside that managed prefix

Prerequisites:

- Python is a user-installed prerequisite
- the wrapper does not install or upgrade Python
- on Termux, the wrapper only manages the Node/npm-side Copilot runtime and related native assets

Current commands:

- `copilot-runtime-manager detect`
- `copilot-runtime-manager doctor`
- `copilot-runtime-manager repair`
- `copilot-runtime-manager install`
- `copilot-runtime-manager update`
- `copilot-runtime-manager ensure`
- `copilot-runtime-manager activate`
- `copilot-runtime-manager run`

Termux managed runtime:

- managed prefix under `~/.local/share/copilot_runtime_manager/runtime`
- installs `@github/copilot` and `node-pty` there
- repairs Android-native assets by copying:
  - `pty.node` into `prebuilds/android-arm64/`
  - `rg` into `ripgrep/bin/android-arm64/`
- writes `~/.gyp/include.gypi` with empty Android NDK/SDK variables

Testing before takeover:

- `copilot-runtime-manager install`
- `copilot-runtime-manager doctor`
- `copilot-runtime-manager run -- --version`
- the host `copilot` command is left untouched until takeover is explicitly approved

Activating takeover:

- `copilot-runtime-manager activate`
- this removes the Termux-global npm `@github/copilot` package if present
- then it replaces the host `copilot` entrypoint with a symlink to the managed runtime

This tool intentionally copies assets instead of symlinking them because recent Copilot builds do not reliably accept symlinked native assets on Termux.
