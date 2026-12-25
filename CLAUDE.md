# Working in open-wiring-model

- Python package `wiremodel` (standard library only; no dependency is added without Tico's say). Test: `python -m pytest -q`. Try: `python -m wiremodel build examples/two-loggers.json out`.
- Layout: `wiremodel/quantity.py` (labelled numbers), `library.py` and `library/*.json` (modules and cables), `links.py` (one builder per link type: parameters, formulas, checks, deck, drawing content), `analyse.py` (typical and worst case), `ngspice.py`, `draw.py`, `overlay.py` (proposals), `system.py`, `build.py`, `__main__.py`.
- A new link type adds a builder to `links.BUILDERS`, a section in `docs/links-and-decks.md`, and tests of its formulas against hand calculation. Its deck and its formulas describe the same circuit, and `tests/test_wiremodel.py::test_ngspice_agrees_with_the_formulas` compares them in CI.
- Every number in a library file is a quantity with a label: documented (source and date), assumed, calculated, simulated or measured. Nothing measured on a particular rig goes in this repository's library or examples; a project keeps its own values in its own files.
- Third-party data sheets and makers' simulation models are not copied here.
- This repository is public and Tico Hannan's alone: BSD-3-Clause, copyright "Tico Hannan". Commit as Tico Hannan <327236309+ticohannan@users.noreply.github.com>, straight to main when he asks for a push. No Co-Authored-By, Claude-Session or "Generated with" lines in commits, files or comments, and no AI-use statement. Published text has no AI-workflow or chat-session talk; refer to Tico as "Tico".
- Other projects, their sponsors, vessels, places and people are not named here.
