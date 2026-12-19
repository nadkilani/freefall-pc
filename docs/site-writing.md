# Writing about Jump Master

Jump Master's public copy should feel like a precision commercial product: confident, direct, scannable, and backed by real numbers. Lead with what the user gets in the first five seconds, put proof right under the fold, and keep technical caveats accurate without burying the product in apologies.

## Ten leading product pages we learned from

| Product | Commercial craft we adopted | Where we applied it |
| --- | --- | --- |
| [Linear](https://linear.app/) | Surgical dark/light surface hierarchy, hairline grids, real UI screenshots over abstract art. | Flight Deck web palette (`#0D0F12` / `#F5F5F0` + `#FF9F10`), real `home-live.png` hero. |
| [Raycast](https://www.raycast.com/windows) | Instant download clarity, crisp keyboard affordances, compact floating-bar showcase. | Hero MSI/ZIP actions, `Ctrl+Space` & `Esc×2` callouts, 58 px companion feature card. |
| [Cursor](https://www.cursor.com/) | Confident headline, tight product reel showing real workflows immediately. | 20-second Flight Deck product reel paired with the raw 45-second Windows recording. |
| [Superhuman](https://superhuman.com/) | Concrete speed metrics as a headline moat, not buried in footnotes. | 4-column telemetry proof strip (`0.9 s`, `19–31 ms`, `291 / 300`, `$0`). |
| [Wispr Flow](https://wisprflow.ai/) | Clear voice-first promise: speak naturally across every app you already use. | Hero headline ("Talk to your Windows PC. Watch it work.") and Live voice pillar. |
| [Stripe](https://stripe.com/) | Technical authority through crisp comparison tables and transparent security facts. | Head-to-head Skydive table and 5-point safety architecture list. |
| [Obsidian](https://obsidian.md/) | Local ownership and zero lock-in pitched as a core advantage. | "Your keys, your models, your PC" pillar, DPAPI encryption, zero telemetry. |
| [Vercel](https://vercel.com/) | High-contrast monochrome + one electric signal accent, zero wasted vertical space. | Monochrome canvas with Aviation Signal Amber reserved for live status and primary CTA. |
| [Teenage Engineering](https://teenage.engineering/) | Hardware-instrument pride: tabular numerals, machined borders, real controls as hero. | Tabular telemetry strip, tactile secondary buttons, Flight Deck visual identity. |
| [Loom](https://www.loom.com/) | Proof on the first screen with one click to watch the product in action. | Dual-clip video modal (20 s polished product overview + 45 s raw Excel & Word recording). |

## Voice rules

- **Lead with outcome, not disclaimer.** Put what Jump Master does and how fast it does it first; put SmartScreen / checksum steps inside Setup and FAQ where people installing expect them.
- **Concrete numbers over vague adjectives.** Write `0.9 s voice to first action`, `19–31 ms click dispatch`, `up to 5 parallel browsers`, and `291 / 300 on Gemini Live` — always linked to `docs/benchmarks.md`.
- **No hedging, no hype.** Never invent claims or hide limits, and never open a product pitch by telling visitors to use a competitor.
- **Stay current with `main`.** Remove fixed-bug warnings (such as the old File Explorer partial-name issue) and keep release tags, screenshots, and `docs/llms.txt` in sync with the latest release.

## Before publishing a release

1. Verify every download and checksum link points to the latest public release tag.
2. Confirm `docs/assets/home-live.png`, `docs/assets/companion-live.png`, `docs/assets/share.png`, `docs/og.png`, and `pc/screenshots/` match the current UI.
3. Test `docs/index.html` on desktop and mobile viewports: video modal switcher (both clips + captions), interactive browser sandbox, and both dark and light color schemes.
4. Keep `docs/llms.txt`, `README.md`, `docs/index.html`, and `docs/openai-skydive-alternative-windows/index.html` consistent on version number and benchmarks.
