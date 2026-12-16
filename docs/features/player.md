# Player

While text is read, the Overview tab follows it sentence by sentence with
elapsed and remaining time, and offers pause, stop and a live speed control.
The same controls exist on the command line.

## Sub-features

- `player-state` reports status, text, progress and capabilities as JSON.
- `player-pause` pauses and resumes mpv playback.
- `player-rate` changes speed live, or saves it for the next reading.
- `player-stop` stops speech, including preparation and OCR.
- `player-panel` shows the highlighted sentence, `N of M`, `Paused` and
  `applies now` on the Overview tab.

## How to get to it (user POV)

- Overview tab: Play, Pause/Resume, Stop, the `−`/`+` buttons and the slider.
- `speak --pause`, `--resume`, `--toggle-pause`, `--live-rate N`, `--stop`,
  `--now-playing`, `--status`.
- The Stop shortcut (`SUPER+ALT+X`) and the optional Pause / resume shortcut.

## Driving it with verify-tts

Preconditions:

- The skill's scratch tree exists. Idle recipes need nothing else.
- Live recipes need a provider that pipes PCM to `play_raw` (see the skill's
  panel section) and an `mpv` shim that adds `--ao=null`, so nothing is heard.

- **Idle state.** Run `speak '' --now-playing`. Exit 0; JSON has
  `"status": "idle"`, `"canPause": false`. `speak '' --status` prints `idle`.
- **Idle controls.** `speak '' --pause`, `--resume` and `--toggle-pause` exit
  0 and change nothing. `speak '' --stop` exits 0.
- **Next-reading speed.** Run `speak '' --live-rate 1.25`. Stdout is
  `{"rate": 1.25, "applied": "next"}` and `config.json` has `"rate": 1.25`.
  `fails '' --live-rate 9` passes; speak exits 1 with `invalid rate`.
- **Live playback.** Start a reading in the background and keep its PID
  (`speak "$text" --provider <pcm-fixture> & pid=$!`), then poll
  `--now-playing` until `"status": "speaking"` with numeric `elapsed` and
  `"canPause": true`. `--pause` makes it `"paused"`; `--resume` makes it
  `"speaking"`; `--live-rate 1.25` prints `"applied": "live"`. `--stop`
  returns it to `idle`; then `wait "$pid"`.
- **Panel.** In the nested session, press Play, `+` twice, Pause, Resume,
  Stop. Screenshots show `1 of 4` moving on, `1.20×` with `applies now`,
  `Paused`, then the sample text again.

## Gotchas

- Without mpv, playback falls back to pw-cat or aplay: no pause, no live speed
  and null progress. That is by design, not a failure.
- Duration is an estimate of 15 characters a second, so the remaining time
  can jump when the reading ends.
- The open panel does not notice a speed set by another process; the label
  keeps the old value until it re-reads settings. Use the panel's own controls
  when proving the panel.
- When a reading ends by itself the panel shows `Getting the text ready…` for
  about a second before returning to idle.
