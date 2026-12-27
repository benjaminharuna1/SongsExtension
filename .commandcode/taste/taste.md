# Taste

- Prefers settings/form pages to scroll with protected minimum field widths so values stay readable, rather than compressing controls to fit a small window. Confidence: 0.55
- Expects in-app previews to render via the exact same template/rendering path as the real output, not an approximate re-implementation, so preview and actual output cannot drift; previews should also match the configured target resolution's aspect ratio and scale down proportionally when the window/panel shrinks rather than stretching or skewing. Confidence: 0.7
- Expects settings edits to take effect live in the UI/output as the user changes them, without needing to save or restart the app to see the effect. Confidence: 0.7
- Expects missing or placeholder item labels to fall back to real content (e.g., the first non-empty line of a section) instead of displaying placeholder markers like "[Section label]" or auto-generated labels like "Section N". Confidence: 0.6
