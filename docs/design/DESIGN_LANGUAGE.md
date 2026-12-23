# LavOS design language

**Modern Monochrome Brutalism** is the official LavOS design language.
LavOS should feel like a miniature modern Linux workstation designed for
physical keys. Swiss typography and alignment, sharp geometric composition,
high contrast and deliberate negative space give it a distinct identity.

## Principles

- **Function before decoration.** Every visible element communicates, offers an action or improves usability. Leave space empty when it has no job.
- **Geometry before effects.** Build hierarchy through type, alignment, proportion, rules and contrast.
- **Linux before imitation.** Give access to real files, processes, settings and a real shell as the platform supports them.
- **Consistency before novelty.** Reuse the same controls, navigation and focus conventions. Deviations need a practical reason.
- **Hardware-aware by design.** Preserve hierarchy and responsiveness within measured display, memory and input limits.

Exclude Material Design and Material 3 Expressive, Android and iOS conventions,
and generic feature-phone menu styling. Exclude rounded cards, pills, gradients,
glassmorphism, blur, decorative shadows and excessive animations. Also exclude
decorative numbering or status indicators, fake workspaces, meaningless
technical labels, fake terminal output, fabricated statistics, redundant
headings, unnecessary branding, excessive borders and arbitrary accents.
Show a workspace indicator only when functional workspaces exist and it
helps users navigate them.

## Visual hierarchy

Obsidian is the default. Paper uses the same composition and substitutes
semantic colors. Media, including photographs, album art, video and games,
can retain its own colors. Focus uses an inverted rectangular fill; in Paper
that means a dark selection on the light background. Disabled controls and
persistent choices communicate their status independently of focus.

Use Inter for UI and JetBrains Mono for terminal content, paths and technical
values. Let bold type carry primary information. Align comparable numbers on
the right, keep most other text left-aligned, and reserve uppercase for short
metadata and actions. Use shared baselines, generous negative space and a
small number of dividers. The dark and light home SVGs establish the canonical
type rhythm and geometry. See [tokens](DESIGN_TOKENS.md).

## Canonical home

The canonical layout is composed at **128 × 160** for the firmware-reported
RGB565 panel. Coordinates in this table take precedence over general spacing.
Text positions are baselines. Files has focus. Leave a visible gap between the
tile grid and footer.

| Element | Coordinates |
|---|---|
| Canvas | x=0, y=0, w=128, h=160 |
| Geometric mark | x=6, y=5, w=9, h=9 |
| LAV wordmark | x=19, y=12 |
| Battery | Upper right |
| Clock | x=5, y=43, approximately 31 px bold |
| Main divider | x=6–122, y=49, 2 px |
| Date and connectivity | x=6 and right-aligned x=122, y=59 |
| Files and Terminal | x=6 and 65, y=65, w=57, h=36 |
| System and Settings | x=6 and 65, y=104, w=57, h=36 |
| Tile icons | 5 px from top and left |
| Tile labels | Aligned with icons, y=94 and 133 |
| Footer divider | x=6–122, y=146 |
| Soft keys | x=6 and right-aligned x=122, y=155 |

Keep icons at the upper left and bold labels at the lower left. Unfocused
home tiles use the theme background with a 1 px primary border. The focused
tile uses the selected colors. Confirm readability at one image pixel per
display pixel before relying on any reference size or tracking value.

## Standard application layout

Use a compact status area, approximately 19 px bold heading at baseline
y=33, heading divider at y=39, content from approximately y=46 and a
contextual footer divider at y=146. Give each view one clear task. Show
fewer rows with stronger labels and move secondary details behind an
explicit action. A terminal uses a compact title and minimal chrome to
maximize shell content. See [application guidelines](APPLICATION_GUIDELINES.md)
and [components](COMPONENTS.md).

## Governance

The approved identity consists of the home composition, palettes, geometric
principles and typography hierarchy. The standalone SVGs are the visual
reference. Application screens illustrate possible layouts. A proposal
should state the usability or hardware reason for a change and its cross-app
effects. Update tokens and affected SVGs together when a change is approved.
Keep visual redesigns out of unrelated tasks. UI implementation requires
authorization in the active task and follows the existing development roadmap.
