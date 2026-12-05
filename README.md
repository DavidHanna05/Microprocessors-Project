# Tomasulo Algorithm Simulator (CSEN 702, Winter 2026)

GUI simulator for the Tomasulo algorithm, written in Python with Tkinter.

## Run
```
python main.py
```
Requires Python 3.11+. No packages to install.

## Folder structure
| Path | What it holds | Owner |
|---|---|---|
| `main.py` | Entry point | Member 4 |
| `core/` | Simulation logic (no GUI code) | Everyone |
| `gui/` | Main window, base panel, config dialog | Members 4, 5 |
| `gui/panels/` | One display panel per member | Everyone |
| `configs/` | Saved configurations (JSON) | |
| `tests/programs/` | Test programs (.txt) | Everyone |
| `docs/` | Report and screenshots | Everyone |

## Git workflow
- Never push directly to `main`.
- Work on your branch: `feature/parser`, `feature/rs`, `feature/memory`, `feature/cache-regs`, `feature/branch`.
- Open a pull request; someone from another workstream reviews it.
