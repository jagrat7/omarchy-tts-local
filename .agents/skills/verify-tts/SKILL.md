---
name: verify-tts
description: "Verify Text to Speech Local (the Omarchy TTS bar plugin) the way a user drives it: run the real bin/speak CLI in an isolated, silent, offline home with a capture provider, check the panel, and keep the evidence. Use for /verify-tts, before opening a PR, or to prove a speech, text-cleanup, playback or panel change works."
---

# Verify Text to Speech Local

The public surface is `bin/speak` (speech, settings, playback control) and the
QML panel that drives it (`components/TtsController.qml` runs the same CLI).
Prove a change through the CLI first; check the panel when QML changed.

Rules for every run:

- Never touch the user's desktop, audio, clipboard or data. Everything runs in
  a scratch tree under `${TMPDIR:-/tmp}` with `env -i`, so `HOME`, every XDG
  dir, `TTS_DATA_DIR`, `PIPER_VOICES_DIR`, `WAYLAND_DISPLAY`, DBus and the
  Hyprland socket are all fresh or absent.
- Speech goes to a capture provider at the existing user-provider boundary
  (`$XDG_CONFIG_HOME/omarchy-tts-local/providers/`). It records the text it
  is handed and plays nothing. Never install or call Kokoro or Piper for a
  smoke; they download hundreds of MB.
- Evidence lives outside the repo in a private `mktemp -d` directory,
  `${TMPDIR:-/tmp}/verify-tts-evidence.XXXXXX`, printed at the end of a run.
- The feature map is [`docs/features/`](../../../docs/features/README.md).
  Pick the feature your change touches and drive its recipe as well.

## Launch

Nothing stays running: each `speak` call is short-lived and synchronous.
Launch is a scratch tree plus the capture provider, created at the top of the
drive block below. Run commands from the repository root.

## Doctor

Read-only. Run it first, and again whenever a drive surprises you.

```bash
git rev-parse --short HEAD && git status --short
for t in bash jq python3 flock setsid timeout; do command -v "$t" >/dev/null || echo "missing: $t"; done
env -i PATH=/usr/bin:/bin HOME=/nonexistent bin/speak --help | head -1   # "Usage: speak [options] [text...]"
env -i PATH=/usr/bin:/bin bash -c 'env' | grep -E '^(TTS_|PIPER_|WAYLAND_|DBUS_|HYPRLAND_)' || echo "isolated env is clean"
```

## Drive and evidence

One Bash subshell: it creates its own scratch dir with `mktemp -d`, removes
only that dir on exit (pass or fail), and always prints the evidence dir.
`PASS` prints only after every assertion and the cleanup succeed.

```bash
(
set -euo pipefail
repo=$(git rev-parse --show-toplevel)
evidence=$(mktemp -d "${TMPDIR:-/tmp}/verify-tts-evidence.XXXXXX")
scratch=$(mktemp -d "${TMPDIR:-/tmp}/verify-tts.XXXXXX")
trap 'rm -rf -- "$scratch"; echo "evidence: $evidence"' EXIT
mkdir -p "$scratch"/{home,config,data,cache,state,run} "$scratch/config/omarchy-tts-local/providers"
chmod 700 "$scratch/run"
iso=(env -i PATH=/usr/local/bin:/usr/bin:/bin LANG=C.UTF-8 HOME="$scratch/home"
  XDG_CONFIG_HOME="$scratch/config" XDG_DATA_HOME="$scratch/data" XDG_CACHE_HOME="$scratch/cache"
  XDG_STATE_HOME="$scratch/state" XDG_RUNTIME_DIR="$scratch/run")
# --verify runs providers with TTS_SILENT=1; the fixture discards that probe
# so captured.txt keeps the last real utterance.
cat > "$scratch/config/omarchy-tts-local/providers/capture" <<EOF
#!/usr/bin/env bash
# title: Capture fixture
# desc: Verification fixture. Writes the text it receives; plays nothing.
if [[ \${TTS_SILENT:-0} == 1 ]]; then cat > /dev/null; else cat > ${scratch@Q}/state/captured.txt; fi
EOF
chmod +x "$scratch/config/omarchy-tts-local/providers/capture"
log="$evidence/transcript.txt"
speak() { # speak <stdin> <args...>: logs command, stdout, stderr and exit code
  local input=$1 rc=0; shift
  printf '\n$ speak %s%s\n' "$*" "${input:+ <<< ${input@Q}}" >> "$log"
  printf '%s' "$input" | "${iso[@]}" "$repo/bin/speak" "$@" > "$scratch/out" 2>> "$log" || rc=$?
  cat "$scratch/out" >> "$log"; printf '[exit %s]\n' "$rc" >> "$log"
  cat "$scratch/out"; return "$rc"
}
fails() { # an expected failure; safe under set -e
  if speak "$@" > /dev/null; then echo "expected failure: speak ${*:2}" >&2; return 1; fi
}
status_of() { speak '' --info | jq -r --arg n "$1" '.providers[] | select(.name == $n) | .status'; }

"${iso[@]}" env | sort > "$evidence/isolated-env.txt"
test "$(status_of capture)" = untested
speak '' --set .sanitizer.urls link
preview=$(speak 'See https://example.com in 2s' --preview)
speak 'See https://example.com in 2s' --provider capture
cp "$scratch/state/captured.txt" "$evidence/captured.txt"
test "$(status_of capture)" = ready            # a successful utterance records health
speak '' --verify capture
fails '' --provider nonesuch hi
speak '' --now-playing > "$evidence/now-playing.json"
cp "$scratch/config/omarchy-tts-local/config.json" "$evidence/config.json"

test "$preview" = "See link in 2 seconds"
test "$(cat "$evidence/captured.txt")" = "$preview"
test "$(status_of capture)" = ready
test "$(speak '' --status)" = idle
jq -e '.status == "idle" and .text == "" and .elapsed == null and .canPause == false' \
  "$evidence/now-playing.json" > /dev/null
if grep -E '^(TTS_|PIPER_|WAYLAND_|DBUS_|HYPRLAND_)' "$evidence/isolated-env.txt"; then exit 1; fi

rm -rf -- "$scratch"; test ! -e "$scratch"
echo "PASS"
)
```

Expected: `PASS`, then `evidence: <dir>` holding `captured.txt config.json
isolated-env.txt now-playing.json transcript.txt`. A failure prints the
evidence dir too, with the failing command at the end of `transcript.txt`.
What it proves: real input went through `lib/sanitize.py` and the provider
resolver to a provider's stdin, the preview the panel shows matches what is
spoken, health moves from `untested` to `ready` on a successful utterance
(`--verify` proves the same path silently), unknown providers fail, and
nothing inherited leaked in.

To prove your own change, add `speak` or `fails` lines before the assertions,
using the recipes in `docs/features/`, and assert on what the provider
received or on `--info`/`--now-playing` JSON. Proof standards: drive the CLI
or panel, never internal functions; record the command and the resulting
state; check side effects (`config.json`, `captured.txt`) as well as stdout.
For a background reading (player recipes), keep its PID from `$!`, stop it
with `speak '' --stop`, then `wait` that PID before the assertions.

## The panel

QML changes need more than the CLI:

```bash
python3 -m unittest tests.test_qml_contract tests.test_utils -v   # static QML contracts and utils.js under node
export=$(mktemp -d); git archive HEAD | tar -x -C "$export"
omarchy plugin validate "$export"; rm -rf "$export"
```

To see the real panel without the user's desktop, run it in a nested
headless sway under the same `env -i` tree. This is how `preview.gif` was
made; the harness is scratch code, not part of the repo:

- `WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 sway -c <conf>`;
  its socket appears in the scratch `XDG_RUNTIME_DIR`.
- A scratch Quickshell config symlinks every `$OMARCHY_PATH/shell/*` except
  `shell.qml`, and its `shell.qml` creates `BarWidget.qml` in a top
  `PanelWindow` with a `PluginBarApi` as `bar`, plus an `IpcHandler` whose
  function calls the widget's `toggle()` (what a bar click calls). Open it with
  `quickshell ipc -p <config> call <target> toggle`.
- Theme: copy a shipped theme's `colors.toml` into
  `$HOME/.local/state/omarchy/current/next-theme/`, run
  `omarchy-theme-set-templates` in the isolated env, rename it to `theme`.
- Capture with `grim`. Keys need `wtype -s 350 -k <key>` lead time. Clicks need
  a `zwlr_virtual_pointer_v1` client started before Quickshell, or Qt never
  gets a pointer. Tab typed through wtype ends up inside the sample field
  rather than moving focus.
- To show playback, the fixture pipes silence to `play_raw` from `lib/play.sh`,
  and an `mpv` shim earlier on `PATH` runs `/usr/bin/mpv --ao=null "$@"`.
  `--now-playing` then reports real progress, pause and live rate with no
  sound. The panel does not re-read settings that another process writes, so
  change speed through the panel, not `--live-rate`, while it is open.

On the user's own desktop, only with their consent, use the README's
development symlink and open the bar icon.

## Repo checks

```bash
python3 -m unittest discover -s tests -v
shellcheck -x bin/speak bin/speak-voice providers/* ocr/* lib/*.sh tools/*
git diff --check
```

CI also runs Python and Bash syntax checks, the engine lock checks and the
manifest checks in `.github/workflows/ci.yml`. Everything in `tools/` is
shellchecked, so only shell scripts go there.

## Cleanup

The drive block removes its own scratch dir on exit and keeps the evidence.
If its shell is killed outright (SIGKILL), remove only the scratch dir that
run created; never glob other `verify-tts.*` dirs, which may be another run's.
For the nested panel session, record the PIDs of the sway and Quickshell you
start and stop only those. Never kill by process name (`pkill speak`,
`pkill quickshell`): that hits the user's own bar.

## Maintenance

When a feature changes, update its file in `docs/features/` in the same PR.
For a periodic audit of this skill and the map, run `/maintain-verification-skill`.
