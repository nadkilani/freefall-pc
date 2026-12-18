# Native windows

In Local commands → Background, select a restored app window. Try “snap window left”, “put this app on the right”, “center window” and “undo window move”. Jump Master checks the process identity and reads back the resulting position. Undo applies only while the same window is still at the verified position. Maximized and minimized windows are excluded. This path does not use Live voice.

Try “move the window to the top right corner” to use a quarter of the available screen. The other three corners work too. Jump Master leaves the taskbar visible. Some apps enforce a minimum size, so check the result.

Select the same app and say “undo window move” once per move. Jump Master remembers up to 12 moves across apps for this session. If a window has moved since the last verified position, undo leaves it alone.

## What shaped the design

- [PowerToys Command Palette](https://learn.microsoft.com/en-us/windows/powertoys/command-palette/overview) brings common operating system commands together. Use the existing task field.
- [Launchy](https://launchy.net/) made frequent commands quick. Match a short local phrase without starting a model.
- [Flow Launcher](https://github.com/Flow-Launcher/Flow.Launcher) separates commands from the launcher. Keep parsing, layout and verification inside one dedicated handler.
