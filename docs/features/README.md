# Text to Speech Local verification map

The maintained recipes for proving what a user of Text to Speech Local sees.
Read this index, then drive the matching feature file with the
[`verify-tts`](../../.agents/skills/verify-tts/SKILL.md) skill.

## Baseline preconditions

- Commands run from the repository root as `bin/speak`, inside the skill's
  isolated `env -i` scratch tree: fresh `HOME` and XDG dirs, no inherited
  `TTS_*`, `PIPER_VOICES_DIR`, `WAYLAND_DISPLAY` or DBus.
- The `capture` provider in `$XDG_CONFIG_HOME/omarchy-tts-local/providers/`
  writes what it receives to `$scratch/state/captured.txt` and plays nothing.
- No engine is installed. Kokoro is the configured default and reports that it
  needs installation; that is expected, not a failure.

## Driving conventions

- In the recipes, `speak` means the skill's logging wrapper around the
  isolated `bin/speak`, and `fails` means an expected non-zero exit.
- Pass the provider explicitly (`--provider capture`) or set it with
  `--set .provider capture`, so nothing reaches a real engine.
- Assert on what the provider received, on `--preview`, and on `--info`,
  `--status` and `--now-playing` JSON, not on log text.

## Proof and skip reporting

- CLI proof is the command, stdout, stderr and exit code, plus the resulting
  `captured.txt` or `config.json`.
- Panel proof is a screenshot of the real panel from the nested session
  described in the skill, with the action and the resulting state.
- Report an entry point you could not reach with the command tried and the
  missing precondition. Do not report it verified through another path.

## Features

- [Speak text](./speak-text.md): argument, stdin, provider choice, length limit and raw mode.
- [Clean text](./clean-text.md): the sanitizer, its settings and the live preview.
- [Player](./player.md): playback state, pause, resume, live speed and stop.
