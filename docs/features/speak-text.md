# Speak text

A user hands text to `speak`, from an argument, stdin, the selection or a
hotkey, and the configured provider reads the cleaned text aloud.

## Sub-features

- `speak-arg` speaks its arguments.
- `speak-stdin` speaks stdin when there are no arguments.
- `speak-provider` uses `--provider` for one run, or the saved `.provider`.
- `speak-limit` cuts long input near `-m N` characters, at a sentence or word.
- `speak-raw` skips the sanitizer with `--raw`.
- `speak-verify` marks a provider ready only after `--verify` makes it speak.

## How to get to it (user POV)

- `speak "hello world"`, or `cat notes.md | speak`.
- The Speak shortcut (`SUPER+ALT+E` by default), or right-click the bar icon.
- Play on the panel's Overview tab, which runs `speak --stdin-json`.

## Driving it with verify-tts

Preconditions:

- The skill's scratch tree and `capture` provider exist.

- **Argument.** Run `speak '' --provider capture 'Hello from argv'`. Exit 0;
  `captured.txt` holds `Hello from argv`.
- **Stdin.** Run `speak 'from stdin' --provider capture`. Exit 0;
  `captured.txt` holds `from stdin`.
- **Saved provider.** Run `speak '' --set .provider capture`, then
  `speak '' --current-provider` prints `capture`, and `speak 'Hi'` with no
  `--provider` reaches the fixture.
- **Length limit.** Run `speak 'One two three four five six seven eight nine ten.' --provider capture -m 20`.
  `captured.txt` holds `One two three four.`
- **Raw.** Run `speak '**raw** https://example.com' --provider capture --raw`.
  `captured.txt` holds the input unchanged.
- **Verify.** Run `speak '' --verify capture`; it prints `capture  ok`, and
  `speak '' --info` lists `capture` with `"status": "ready"`.
- **Errors.** `speak '' --provider nonesuch hi` exits 1 with
  `no such provider: nonesuch (try --list)`. Plain `speak '' hi` on the fresh
  tree exits 1 because Kokoro is not installed.

## Gotchas

- `--selection`, `--clipboard`, `--snip`, `--window` and `--screen` need a
  Wayland session; the isolated env has none, so they are not reachable in
  the smoke. Report them as unverified instead of substituting stdin.
- A provider only gets a status of `ready` from a passing `--verify` or a real
  utterance; `untested` is normal for a new one.
- Speech runs in its own session and `speak` waits for the provider, so the
  captured file is complete when the command returns.
