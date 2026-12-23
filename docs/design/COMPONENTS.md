# Components

The [component reference](references/components.svg) illustrates focus, values
and rectangular controls. Use the theme's foreground, surface, border and
selected tokens rather than application-specific colors.

| Component | Appearance and behavior |
|---|---|
| Application tile | Equal-sized sharp rectangles in a grid. On home, place the icon at the upper left and label near the lower left. In the denser launcher, place the label beside the icon. Directional focus inverts the entire tile. OK opens the app. |
| List row | Left-aligned label with optional right-aligned value, unit or chevron. Focus inverts the row. A chevron indicates a real destination. |
| Button | Sharp rectangle. High contrast for primary actions, thin outline for secondary. Use a concrete verb and apply the same visible focus as elsewhere. |
| Toggle | Rectangular control with explicit On/Off text. Direction keys move focus between controls, and OK changes the setting. |
| Slider | Thin track and rectangular handle with the value and unit shown. Left/right adjust by a meaningful step when the slider owns focus. |
| Progress | Simple horizontal fill with a percentage when measurable. For unknown totals, describe the ongoing operation. |
| Dialog | Rectangular surface with heading, consequence and explicit actions. Start destructive confirmations on Cancel or the equivalent safe action. |
| Context menu | Compact ordered list relevant to the focused object. Back dismisses it and restores the prior focus. |
| Notification | Clear title with source and timestamp when useful. Only show an action or read state when it has meaning. |
| Metric | Large number, explicit label and units. Optional simple bar with a known scale. Show unavailable data explicitly instead of displaying zero. |
| Text field | Rectangular field with visible focus and insertion point. State the input purpose and show errors adjacent to it. |
| Empty state | Explain what is unavailable and offer a relevant action if present. Keep illustrations out of the layout. |

## Icons

Use recognizable monochrome geometries at roughly 13–14 px and an approximately
1 px stroke. Use solid shapes or simple outlines with enough clearance between strokes at 1:1. Keep detail, bounding
boxes and visual weight consistent across light, dark and focused contexts.
The [icon sheet](references/icons.svg) carries the four core shapes. Their
forms are also used on the home screen and launcher.
