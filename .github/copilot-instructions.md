# Copilot instructions

- Explanations on the website (notes, "Cách tính", how a number is counted) are always written as "-" bullet points, one idea per point, never as one long run-on paragraph. Use `noteBox()` or `methodNote()` in `web/js/app.js`; an item `[text, [sub-points]]` nests.
- A number that is not available yet is shown as "N/A" (not "—" or an empty cell); a short note about it goes underneath in small grey text.
- Every table or group of numbers on the website says where its data comes from in a small grey "Nguồn: …" line underneath (see `nsSrc()` / `src()` in `web/js/app.js`), so visitors never have to ask.
