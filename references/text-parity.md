# Text parity

Browser preview and final MLT render must consume the same project text fields and geometry.

The 2026-08-11 failure was caused by assuming MLT `dynamictext` would wrap text. It accepts font size and geometry but does not provide automatic paragraph wrapping. The final became one small-looking line while the HTML preview wrapped normally. The pipeline now pre-wraps MLT text and preserves the configured font size.

Contract:

- Use one text value, start/end, x/y/width/height, font, size, weight, alignment, colors, background, and outline per overlay.
- Apply line wrapping once for MLT based on box width and configured size.
- Do not shrink font size to make text fit.
- Keep Hook and captions inside the portrait safe area.
- Preview mixes do not burn text; the editor overlays it once.
- Final MLT output must render the same wording, timing, geometry, and nominal size.
- Do not promise effects such as glow when the final renderer has no equivalent implementation.

Sample Hook midpoint, first caption midpoint, and longest caption midpoint. Compare rendered frames or OCR when text behavior changed. Property-level unit tests are sufficient when text behavior did not change.

MLT reference: https://www.mltframework.org/plugins/FilterDynamictext/
