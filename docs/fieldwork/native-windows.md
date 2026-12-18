# Native windows

In Local commands → Background, select a restored app window. Try “snap window left”, “put this app on the right”, “center window” and “undo window move”. Jump Master checks the process identity and reads back the resulting position. Undo applies only while the same window is still at the verified position. Maximized and minimized windows are excluded. This path does not use Live voice.

## What shaped the design

- [PowerToys Command Palette](https://learn.microsoft.com/en-us/windows/powertoys/command-palette/overview) brings common operating system commands together. Use the existing task field.
- [Launchy](https://launchy.net/) made frequent commands quick. Match a short local phrase without starting a model.
- [Flow Launcher](https://github.com/Flow-Launcher/Flow.Launcher) separates commands from the launcher. Keep parsing, layout and verification inside one dedicated handler.
