# ScreenAnnotator

Fast, lightweight Windows screen annotation and study overlay with instant freeze-frame, animated pens, shapes, and quick AI web dock.

![Windows 10/11](https://img.shields.io/badge/Windows-10%20%2F%2011-0078D6?style=flat-square&logo=windows)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![MIT License](https://img.shields.io/badge/License-MIT-22C55E?style=flat-square)

---

## One-Line Install (PowerShell)

```powershell
irm https://raw.githubusercontent.com/nodal-zip/ScreenAnnotator/main/install.ps1 | iex
```

Plays the animated terminal installer, checks/installs Python 3.12 via `winget` if missing, sets up an isolated `.venv`, enables Auto-Start on Windows boot, and launches silently in the system tray. Re-running the same command updates the app while preserving `config.json`, `Captures/`, and custom `favicons/`.

## One-Line Uninstall (PowerShell)

```powershell
irm https://raw.githubusercontent.com/nodal-zip/ScreenAnnotator/main/uninstall.ps1 | iex
```

---

## Features

- **6 Pen Modes:** `Pen`, `Sketch`, `Highlighter`, `Glow Pen`, `Pulse Glow` (animated dim/bright shimmer), and `Laser` (temporary fading trail).
- **48-Shade Color Palette:** Curated 6x8 grid with recent colors and an inline zero-lag HSV/Hex color picker.
- **8 Inbuilt Shapes + Auto-Shape:** `Line`, `Arrow`, `Rectangle`, `Rounded Rect`, `Circle`, `Triangle`, `Diamond`, and `Callout`, Hold-to-Snap Auto-Shape Recognizer, and Shape Fill (`None` / `Soft 25%` / `Solid`).
- **Text Box & Redaction:** `Text Box` (multi-line typing with shortcut isolation), plus `Blur`, `Pixelate`, and `Solid Redact`.
- **Capture & Themes:** `Region Crop & Copy`, Auto-Save to `Captures/`, Undo/Redo/Clear, and Light (default) and Dark themes.
- **Website Quick-Launch Dock:** `Gemini`, `Google AI Mode`, `Google Lens`, and `ChatGPT` with auto-copy + new-tab launch, custom site addition, and manual icon upload.

---

## Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+Shift+A` | Open / dismiss freeze-frame overlay globally |
| `Esc` | Cancel active text box / crop / flyout, or close overlay |
| `Ctrl+Z` / `Ctrl+Y` | Undo / Redo |
| `C` | Clear canvas |
| `Ctrl+C` | Copy annotated full screen to clipboard |
| `Shift` (hold) | Straight highlighter line / constrain shape proportions |
| `1` - `8` | Switch tools (`Pen`, `Sketch`, `Highlighter`, `Glow Pen`, `Pulse Glow`, `Laser`, `Eraser`, `Shapes`) |
| `T` | Activate `Text Box` tool |

---

## Repository Structure

```text
ScreenAnnotator/
├── main.pyw
├── overlay.py
├── tools.py
├── shapes.py
├── toolbar.py
├── storage.py
├── setup_autostart.py
├── config.json
├── requirements.txt
├── install.ps1
├── uninstall.ps1
├── .gitignore
├── LICENSE
├── README.md
└── favicons/
    ├── chatgpt.com_da02af4f.png
    ├── gemini.google.com_e6e550ec.png
    ├── lens.google.com_ae971d7f.png
    └── www.google.com_4b22a441.png
```

---

## Quick Notes & Troubleshooting

- **Windows 10/11 & `winget` Fallback:** Tested on Windows 10 and 11. On older Windows 10 machines without `winget`, install Python 3.12 manually from [python.org](https://www.python.org/downloads/) (check "Add python.exe to PATH") and re-run the installer.
- **Changing the Default Hotkey:** Open `%LOCALAPPDATA%\ScreenAnnotator\config.json` and update `"hotkey"` (default `"ctrl+shift+a"`), then restart ScreenAnnotator from the system tray.
- **Custom Website Icons:** Right-click any icon in the Web Dock, choose `Edit Site`, select `Upload Custom Icon...`, and pick a `.png`, `.svg`, `.ico`, or `.jpg` file.
- **Privacy:** Runs locally on your PC with no telemetry or accounts.

---

## License & Credit

Licensed under the [MIT License](LICENSE). Built by **Ritik Mishra** ([github.com/nodal-zip/ScreenAnnotator](https://github.com/nodal-zip/ScreenAnnotator)).
