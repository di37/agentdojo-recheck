# Fonts for the slides

`./run.sh pages` puts these three fonts inside `slides/agentdojo-talk.html`, so
the deck looks the same on any computer.

| File | Font | Used for | Source |
|---|---|---|---|
| `Sora[wght].ttf` | Sora | Headlines | <https://github.com/sora-xor/sora-font> |
| `PlusJakartaSans[wght].ttf` | Plus Jakarta Sans | Text | <https://github.com/tokotype/PlusJakartaSans> |
| `FiraCode-VF.ttf` | Fira Code | Code and labels | <https://github.com/tonsky/FiraCode> |

All three are published under the SIL Open Font License 1.1, which allows them
to be bundled with a project as long as the licence travels with them. Each
font's licence is in this folder, as its own project publishes it:
`OFL-Sora.txt`, `OFL-PlusJakartaSans.txt` and `OFL-FiraCode.txt`.

If a font file is missing, the deck still builds and uses the computer's own
fonts. The list of fonts is in `analysis/config/slides.json`.
