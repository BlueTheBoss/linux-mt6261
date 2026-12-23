# Application guidelines

Expose real Linux filesystem navigation, shell access, process inspection,
system monitoring, local storage, configuration editing, application and
package management, connectivity, notifications and lifecycle behavior as
capabilities become available. Permit useful Linux operations within actual
platform constraints. These layouts are conceptual and can evolve with
usability findings, hardware evidence and separate technical designs. On the
128 × 160 canvas, prioritize a short list of visible items, retain navigation
state while scrolling, and use detail views for secondary fields.

| Reference | Primary task and expected behavior |
|---|---|
| [Home](references/home.svg) and [Paper](references/home-light.svg) | Read time and essential status, then open Files, Terminal, System or Settings. Keep the canonical coordinates and concise context footer. |
| [Launcher](references/launcher.svg) | Browse available apps in a two-column grid. Use side-by-side icons and labels in the compact launcher, and scroll when needed. Add paging indicators only when paging is functional and the indicator aids navigation. |
| [Lock screen](references/lock-screen.svg) | Show clock, date, essential status and the available unlock instruction. Confirm the key and lock behavior before implementation. |
| [Files](references/files.svg) | Show the current path, names and relevant metadata. Actions can include open, copy, move, rename, delete and inspect. Gate each action on the target and filesystem state. |
| [Terminal](references/terminal.svg) | Prioritize readable shell output and command entry, with minimal chrome and a contextual keyboard action. The reference shows the empty session state. A future implementation attaches to a real Linux shell. |
| [System](references/system.svg) | Show measured memory, CPU, storage and kernel data with clear units or scales. Omit or explicitly identify unavailable values. |
| [Processes](references/processes.svg) | Align PID, executable name and a defined resource measure. Expose actions appropriate to real processes and permissions. Confirm termination with the safe choice focused. |
| [Settings](references/settings.svg) | Group navigable entries by purpose, such as display, sound, connectivity, storage, appearance and system information. Include only supported categories. |
| [Quick settings](references/quick-settings.svg) | Expose supported brightness, volume, connectivity and theme controls where useful. Display actual values and keep Back predictable. |
| [Music](references/music.svg) | Show title, known artist, optional album art, measured playback progress and contextual controls. Omit unavailable artwork and decorative waveforms. |
| [Packages](references/packages.svg) | Identify packages, availability and installation state. Show real details and contextual install or remove actions once a package system has been designed. |
| [Notes](references/notes.svg) | Give the document most of the screen. Distinguish saved and unsaved edits, use contextual save, and guard unsaved content on exit. |
| [Notifications](references/notifications.svg) | Show real notifications with useful source and time. Navigation and dismissal must have meaningful outcomes. |
| [Power menu](references/power-menu.svg) | Present supported lock, restart and shutdown commands, plus Cancel. The initial focus is safe. Confirm disruptive actions before execution. |
