# Interaction and accessibility

## Proposed physical key map

| Input | Action |
|---|---|
| Directional keypad | Move focus |
| OK / long OK | Activate / context menu |
| Left soft key / long left | Contextual primary action / quick settings |
| Right soft key / long right | Back or cancel / recent apps |
| Numeric keypad | Text entry and configurable shortcuts |
| Power | Lock or power controls, subject to available events |

Validate the final map, long press thresholds, repeat behavior, and any
key conflicts on target hardware. A long press should consume the matching
short press. Keep core actions reachable with short presses via menus.
Display only available soft-key actions.

## Focus and navigation

- Keep one visible focus on interactive views. Use geometric directions in grids, top-to-bottom order in lists, and deterministic movement at edges. Scroll the focused item into view. Skip disabled items in ordinary navigation.
- Invert the focused control immediately, including its icon. A stored selection, pressed state or toggle value needs its own legible indicator such as `On` or `Off`. Preserve focus, scroll position and path when returning to a view.
- Back closes an overlay before leaving its screen. A modal contains focus, and closing it returns focus to its invoking control when present. For a destructive action, identify what will change and focus the non-destructive action by default.
- Provide a useful loading, empty or error state where applicable. Explain a failure and expose an available retry or back action. Keep all interactive views usable without touch, gestures, hover or color cues.

## Legibility and accessibility

Maintain strong text and focus contrast through theme changes and RGB565
conversion. Reduced emphasis must remain readable. At 128 × 160, keep labels short and use plain language. Prefer scrolling or a detail view to shrinking text. Elide long names at a meaningful boundary, keep file
extensions or other distinguishing text when possible, and provide a detail
view for the full value. Wrap prose and errors deliberately. Check longer
translations, numeric alignment and glyph coverage on the real display.
Test focus visibility and recovery using only the available hardware keys.

Focus changes and screen transitions should feel immediate. Prefer direct
cuts and truthful progress updates. Optional short transitions must aid
orientation. Avoid springs, elastic motion, loops, animated backgrounds,
complex transforms, unnecessary fades and extra framebuffers for effects.
