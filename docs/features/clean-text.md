# Clean text

Before anything is spoken, `lib/sanitize.py` strips markdown, terminal codes
and box drawing and shortens URLs, paths and units, so the voice reads words
instead of symbols. The Preferences tab shows a live preview of the result.

## Sub-features

- `clean-markdown` drops headings, emphasis and code marks.
- `clean-ansi` removes terminal colour codes.
- `clean-urls` reads a URL as its domain (default) or as `link`.
- `clean-units` expands units such as `2s` to `2 seconds`.
- `clean-preview` prints exactly what would be spoken.
- `clean-settings` turns rules on and off with `--set .sanitizer.*`.

## How to get to it (user POV)

- The Text rules on the panel's Preferences tab, with its preview box.
- `speak --preview` on stdin, or `speak --set .sanitizer.<rule> <value>`.

## Driving it with verify-tts

Preconditions:

- The skill's scratch tree and `capture` provider exist, with default
  sanitizer settings.

- **Markdown, code and colours.** Run the command below. Stdout is
  `Notes. Bold and code at github.com red`.

  ```bash
  speak $'## Notes\n**Bold** and `code` at https://github.com/foo/bar/pull/12 \e[31mred\e[0m\n' --preview
  ```
- **Domain URLs.** Run `speak 'See https://example.com/a/b in 2s' --preview`.
  Stdout is `See example.com in 2 seconds`.
- **Link URLs.** Run `speak '' --set .sanitizer.urls link`, then
  `speak 'See https://example.com in 2s' --preview` prints
  `See link in 2 seconds`, and `--provider capture` with the same input puts
  that same line in `captured.txt`.
- **Rule off.** Run `speak '' --set .sanitizer.stripMarkdown false`, then
  `speak '**Bold** text' --preview` prints `**Bold** text`. Set it back to
  `true`.
- **Bad value.** `fails '' --set .sanitizer.urls full` passes; speak exits 1 with
  `could not write .sanitizer.urls`; `config.json` is unchanged.
- **Nothing speakable.** `fails '────' --preview` passes; speak exits 1 with empty stdout.

## Gotchas

- `.sanitizer.urls` accepts only `domain` and `link`.
- The preview and speech share one sanitizer and the saved settings, so a
  mismatch between `--preview` and `captured.txt` is a real bug.
- `--raw` bypasses every rule; use it only for the raw-mode recipe.
