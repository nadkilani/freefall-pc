# Writing and designing the Jump Master site

The site should read like a finished product from a company that cares about detail. The model is Apple's product pages: light, centred, one idea per section, large type, real pictures of the product, and short plain sentences.

## Look

- White and the app's own warm off-white (`#f5f5f0`) for sections, one black section for contrast, near-black text (`#1d1d1f`), grey secondary text, blue for links and the download button. The app's orange appears only in pictures of the app.
- The system font at large sizes with tight letter spacing. No monospace labels, no numbered cards, no pills or badges, no gradients, glass or glow.
- One headline, one sentence or two under it, then a picture or three plain columns. Leave the space empty.
- Pictures are real screenshots from the Windows test run of the current version (`docs/assets/app-live-light.png`, `companion-live-light.png`, `approval-light.png`). The Desks table on the home page is drawn in the page as an example.

## Words

- Say what it does in the words a person would use out loud. "Talk to your PC." "You stay in charge."
- The home page stays under 500 words on screen. A section is a headline and a picture or a number, with one or two sentences at most. Detail goes in the user guide.
- No hype words, no exclamation marks, no em dashes, no arrows in running text.
- A number goes in large type with a short caption, and its source goes in a numbered note at the foot of the page that links to `docs/benchmarks.md`. Name the version a score was measured on.
- State only what the app does today. Limits live in the user guide and the questions section, said once.

## Before publishing a release

1. Point every download and checksum link at the latest public release tag.
2. Replace the three screenshots from the newest Windows run if the app's look changed.
3. Open `docs/index.html` at desktop and phone widths: the film opens and both recordings play, and the three practice requests work.
4. Keep `docs/llms.txt`, `README.md`, `docs/index.html` and the comparison page on the same version and the same numbers.
