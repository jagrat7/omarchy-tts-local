# Security policy

Please [report vulnerabilities privately](https://github.com/jagrat7/omarchy-tts-local/security/advisories/new)
through GitHub Security Advisories. Do not include selected text, clipboard
contents, or screenshots in a report. Only the latest release is supported.

## What the plugin touches

- **Your text and screen**: selections, the clipboard and captures are read
  and processed on this computer only. Text input is capped at 1 MiB and
  images at 50 MiB. The current utterance (at most 4096 characters) is kept
  in a mode 0600 file in the private runtime directory and removed on Stop or
  completion. Diagnostic output never includes spoken or selected text.
- **The network**: only for installs and downloads you start (engines,
  models, Piper voices), each pinned and verified as described below.
- **Root**: `pkexec` runs `pacman` only to install `uv` or
  `tesseract-data-*` packages, and only after an explicit click.

## Supply chain

Everything the plugin installs after the initial `omarchy plugin add` is fixed
by the reviewed commit:

- **Python engines** use the complete Piper and EasyOCR dependency closures in
  `lib/engines/<engine>.lock`. The installer applies them with
  `uv pip sync --require-hashes --only-binary :all:`. The installed lock
  digest must match this release's lock before an environment can run.
- **Kokoro** uses pinned audio.cpp release archives, eSpeak data and an
  immutable GGUF revision, each checked for size and SHA-256. Extraction
  accepts only the named members, with fixed file digests and internal library
  link targets. Setup stages the result and tests speech before committing.
  A probe compares the verified files' identities with setup's stamp. Every
  new worker also rehashes the installed bytes before loading native code.
  The warm socket stays in an owner-only runtime directory and checks the
  peer UID in both directions.
- **Models and Piper voices** use fixed sources with digests in
  `lib/engines/models.json` and `lib/piper-voices.sha256`. EasyOCR archives
  and the selected members are both verified. Piper voice pairs come from an
  immutable repository revision. Speaking and OCR use local files.
- **Privilege boundary**: `pkexec` and `pacman` are used at fixed canonical
  paths, verified root-owned and unwritable by others up to `/`, immediately
  before each call.

Residual trust roots: `uv` is used only at `/usr/bin/uv` from the
distribution's repository, runs with `--no-config` and without `UV_*`/`PIP_*`
overrides, and provides the Python 3.12 interpreter (the system's, or a
python-build-standalone build verified against checksums compiled into `uv`).
A distribution-installed `piper` on `PATH` is accepted when no managed engine
exists. PyPI, GitHub and Hugging Face can withhold a file but never substitute
one, since every artefact is bound by a digest in this repository.

`tools/pin-engines` and `tools/pin-piper-voices` regenerate these files so a
bump is a reviewable diff, and CI proves the locks apply and reproduce.
