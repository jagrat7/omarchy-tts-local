<h1 align="center">Omarchy TTS Local</h1>

<p align="center">
  <a href="https://github.com/jagrat7/omarchy-tts-local/pulls?q=is%3Apr+is%3Amerged"><img src="https://img.shields.io/github/manifest-json/v/jagrat7/omarchy-tts-local?style=flat-square&label=version&labelColor=1c1d25&color=34c8cb" alt="Version"></a>
  <a href="https://omarchy.org/"><img src="https://img.shields.io/badge/Omarchy-Quattro-34c8cb?style=flat-square&labelColor=1c1d25&logo=archlinux&logoColor=white" alt="Omarchy Quattro"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/jagrat7/omarchy-tts-local?style=flat-square&labelColor=1c1d25&color=34c8cb" alt="MIT license"></a>
</p>

An Omarchy bar plugin that reads text aloud on a hotkey: the selection, the
clipboard, a copied image, the focused window, the whole monitor, or a region
you drag. Speech (Kokoro or Piper) and OCR (Tesseract or EasyOCR) run locally.

<p align="center">
  <img src="preview.png" alt="Overview tab: the sample text, play, speed slider and voice picker" width="420">
</p>

## Features

<table>
  <tr>
    <td width="33%" valign="top"><b>A player</b><br>Follows the text sentence by sentence, with pause and live speed.<br><br><img src="docs/screenshots/overview.png" width="260" alt="Overview reading a passage, sentence 3 of 4"></td>
    <td width="33%" valign="top"><b>Local voices</b><br>Kokoro on the CPU by default, Piper for slower PCs. No accounts.<br><br><img src="docs/screenshots/providers.png" width="260" alt="Providers: Kokoro ready on the CPU, Tesseract ready"></td>
    <td width="33%" valign="top"><b>Clean text</b><br>Strips markdown and terminal codes, shortens URLs, with a live preview.<br><br><img src="docs/screenshots/preferences.png" width="260" alt="Preferences: text rules, length limit and confidence floor"></td>
  </tr>
  <tr>
    <td width="33%" valign="top"><b>Screen reading</b><br>Tesseract or EasyOCR, recognition languages and a confidence floor.<br><br><img src="docs/screenshots/languages.png" width="260" alt="Languages for Tesseract"></td>
    <td width="33%" valign="top"><b>Your own keys</b><br>Rebind every shortcut; changes roll back if Hyprland rejects them.<br><br><img src="docs/screenshots/keys.png" width="260" alt="Keys: managed keybindings"></td>
    <td width="33%" valign="top"><b>Reads anything</b><br>Selection, clipboard, copied image, window, monitor or a dragged region.<br><br><b>Scriptable</b><br><code>speak</code> plays, pauses and changes speed from the command line.</td>
  </tr>
</table>

## Install

```bash
omarchy plugin add https://github.com/jagrat7/omarchy-tts-local.git --enable
```

Click the speaker icon in the bar and choose a speech provider. The first-run
screen shows download sizes and CPU or GPU options where available. Setup
starts when you press Install. If setup fails, you can retry or pick another
provider. Use the Keys tab to set up shortcuts and the Providers tab to switch
engines later.

## Uninstall

Remove the shortcuts from the Keys tab. In Providers, use **Uninstall** to
remove downloaded engines and **Remove older Kokoro installs** to reclaim
space used by previous versions. Then run

```bash
omarchy plugin remove io.github.jagrat7.omarchy-tts-local
```

Downloaded data stays in `~/.local/share/omarchy-tts-local`,
`~/.config/omarchy-tts-local` and `~/.cache/omarchy-tts-local`.

## Keys

| Key | Action |
|-----|--------|
| `SUPER+ALT+E` | Speak the selection (again to stop) |
| `SUPER+ALT+A` | Speak the clipboard, text or image |
| `SUPER+ALT+X` | Stop |
| `SUPER+ALT+R` | Drag a region and read it |
| `SUPER+ALT+W` | Read the focused window |
| `SUPER+ALT+SHIFT+R` | Read the focused monitor |

All of them can be changed on the Keys tab. Right-click the bar icon to speak
the selection or stop.

## Providers

| Provider | Installed size | Notes |
|----------|----------------|-------|
| Kokoro | ~345 MB on x86-64 | **Default and recommended.** 41 voices across English (US and UK), Spanish, French, Hindi, Italian and Brazilian Portuguese |
| Piper | ~230 MB, ~60 MB per extra voice | Lighter fallback with 170+ voices in 50+ languages |

Kokoro uses audio.cpp and a quantized GGUF model. The CPU and GPU options share
one install (257 MB download on x86-64). GPU mode uses system Vulkan and falls
back to CPU if Vulkan cannot start. The audio.cpp packages target Linux
x86-64 and ARM64 with glibc 2.28 or later. Managed Piper and EasyOCR installs
require x86-64 with SSE4.2.

Kokoro stays loaded for 10 idle minutes. Set
`speak --set .kokoro.keepWarm 0` to disable that. A provider is marked Ready
after it has produced speech on this machine. Older Kokoro installs need a
one-time setup download. The active Kokoro voice, device and speaking rate
carry over from the previous configuration.

## Screen reading

| Engine | Notes |
|---|---|
| Tesseract | Default. Fast, 120+ language packs |
| EasyOCR | Better on stylised or low-contrast text. About 6 GB, slow to load per capture |

Words below `ocr.minConfidence` (default 60) are dropped instead of read; set
it to `0` to keep everything. Copied PNG, JPEG, WebP, BMP and TIFF images are
read through OCR. Capture works over fullscreen Steam/Proton games, though
that varies by game. The engine is chosen under Screen reading on the Providers
tab, the confidence floor is under Screen on the Preferences tab, and
recognition languages have their own Languages tab.

## Command line

```bash
speak "hello world"                # speak an argument
cat notes.md | speak               # speak stdin
speak --selection                  # the selection
speak --clipboard                  # clipboard text, or OCR a copied image
speak --snip                       # drag a region
speak --window                     # the focused window
speak --screen                     # the focused monitor
speak --stop                       # stop
speak --provider kokoro            # another provider for one run
speak --verify kokoro             # check a provider works, silently
speak --set .rate 1.2              # change a setting

speak-voice kokoro                 # list bundled Kokoro voices by language
speak-voice use ef_dora            # choose a bundled Spanish voice
speak-voice available              # list downloadable Piper voices
speak-voice add en_GB-alba-medium  # download one
speak-voice use en_GB-alba-medium  # make it the default
```

Text goes through [`lib/sanitize.py`](lib/sanitize.py) first, which strips
markdown, ANSI codes and box drawing and shortens URLs, paths and hashes. The
Preferences tab previews it.

Playback controls are also available from the CLI:

```bash
speak --pause             # mpv playback only; harmless when idle
speak --resume
speak --toggle-pause
speak --live-rate 1.25    # saves the next rate; reports applied: live or next
speak --now-playing       # bounded text, status, progress, capabilities as JSON
```

Raw audio uses mpv when installed, with pw-cat/aplay fallback. Pause and live
speed are unavailable with fallback players. Progress uses a normal-rate
content timeline; duration is estimated at 15 characters/second when unknown.
The Keys tab offers an unbound “Pause / resume” shortcut.

## Custom providers

Any executable that reads text on stdin and plays it. Put it in
`~/.config/omarchy-tts-local/providers/`; a file named like a bundled provider
replaces it.

```bash
#!/usr/bin/env bash
# title: My voice
# desc: my custom voice
exec my-tts-engine --voice "${TTS_VOICE:-default}" --speed "${TTS_RATE:-1.0}"
```

Providers get `TTS_VOICE`, `TTS_RATE`, `TTS_PLUGIN_DIR`, `TTS_CONFIG`,
`TTS_DATA_DIR`, `TTS_INPUT_CHARS` and `TTS_INPUT_BYTES`. With `TTS_SILENT=1`
the provider should synthesise without playing and exit 0 on success. OCR
engines go in `~/.config/omarchy-tts-local/ocr/`, reading an image on stdin
(`TTS_OCR_IMAGE_MIME`, PNG by default) and printing text.

## Requirements

`bash`, `wl-clipboard`, `jq`, `python3`, `flock` and PipeWire or ALSA. Screen
reading also needs `tesseract`, `grim` and `slurp`; downloads use `curl`.
Pause and live speed need `mpv`. Piper and EasyOCR are built with `uv`; if it
is missing, setup installs it with `pacman` through `pkexec`, as it does
Tesseract language packs, after asking for your password. `hyprpicker`
(freezes the screen while you drag a region) and `notify-send` (error
messages) are used when present. All are in Omarchy or the Arch repos.

## Privacy and security

Nothing you read or capture is sent anywhere; the network is only used for
downloads you start. Piper and EasyOCR install from hash-pinned locks in
[`lib/engines/`](lib/engines), and Kokoro, models and voices are checked
against SHA-256 digests. See [SECURITY.md](SECURITY.md).

## Development

```bash
python3 -m unittest discover -s tests -v
shellcheck -x bin/speak bin/speak-voice providers/* ocr/* lib/*.sh tools/*
```

Symlink a clone into the plugin directory for hot reload:

```bash
git clone https://github.com/jagrat7/omarchy-tts-local.git
ln -s "$PWD/omarchy-tts-local" \
  "${XDG_CONFIG_HOME:-$HOME/.config}/omarchy/plugins/io.github.jagrat7.omarchy-tts-local"
```

Architecture notes are in [DEVELOPMENT.md](DEVELOPMENT.md).

## Credits

Fork of [hikari112/omarchy-tts](https://github.com/hikari112/omarchy-tts) by
Jesse Sanford, which this project builds on. Changes since the fork are in
the [merged pull requests](https://github.com/jagrat7/omarchy-tts-local/pulls?q=is%3Apr+is%3Amerged).
