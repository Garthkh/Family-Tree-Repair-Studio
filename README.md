# Family Tree Repair Studio (FTRS)

<img src="docs/screenshots/welcome.png" alt="FTRS Welcome screen" width="620">

**Proudly developed on Linux. Created for everyone.**

Family Tree Repair Studio is a free, open-source desktop application designed to complement genealogy software. Explore family trees, review and repair relationships, and bring separate research branches together in a visual working environment.

Inspired by the Ubuntu spirit of community — “I am because we are.” Friendly Tux characters and ArchiTUX’s Sandbox are intended to encourage younger users to become the family historians of tomorrow.

## Current development status

**REV011A3Q10Y2B (Gen-Y) — development source preview.** Ubuntu testing has verified the blank research environment and the new three-sheet research template. A seven-person research tree created on Ubuntu was opened in RootsMagic 11 and Legacy 10 on Windows. Packaged Windows acceptance and macOS packaging remain pending. No public executable is distributed.

## Explore the workspaces

Two visual repair workspaces allow you to work with the same database or separate working trees. Review connections, select branches, and carry out supported repair and transfer operations with undo facilities.

![Repair workspaces](docs/screenshots/repair.png)

A native RootsMagic export has been reopened in FTRS with 1,640 people and 468 families displayed in the header. The following image shows shared-workspace mode with the reopened database; it is not a claim of lossless conversion or acceptance in RootsMagic itself.

![Reopened native tree](docs/screenshots/reopened.png)

### ArchiTUX’s Sandbox

Explore and assemble independent trees, detach branches, move connected groups and transfer selected trees to Workspace 2. Large trees use a limited-generation focal view; other generations remain in the working model.

![ArchiTUX’s Sandbox](docs/screenshots/sandbox.png)

### Research spreadsheet import

[Download the blank research spreadsheet template](MAIN_DEVELOPMENT/FTRS_Research_Template.xlsx). The workbook includes Profiles, Instructions and a Fictional example. Open Blank Research Environment to work without an input database; the Sandbox Create template button exports the same blank workbook. Use it to digitise inherited handwritten charts, printed pedigrees, scans and Word or Excel family charts. Keep the `Profiles` sheet and its exact 17 headings. Existing research can be mapped into the template manually or with AI assistance; preserve uncertain evidence and never invent facts or relationships. Imported relationships require researcher review.

## Supported formats and important limits

- GEDCOM: working-tree import and export.
- RootsMagic: native reading and limited native repair-copy operations for verified schemas and supported repairs.
- Legacy Family Tree: native reading with MDB Tools. The existing experimental deletion-copy writer is restricted to one verified development reference database, not included here.
- New native output and cross-format creation require exact verified blank templates and additional dependencies. These templates are withheld pending redistribution permission; native creation is therefore not available from this source preview alone.

Always work on separately backed-up copies, never on a master database. New native and GEDCOM exports do not preserve every fact, note, citation, media item or other supplementary record. Verify every output in the intended genealogy software. Existing native output filenames cannot currently be replaced through the save workflow.

![Safety information](docs/screenshots/safety.png)

## Try the development source

Use Python 3.13 in a suitable desktop environment. From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python MAIN_DEVELOPMENT/main.py
```

Begin with a disposable GEDCOM file. Legacy reading additionally needs MDB Tools available on PATH. The native Legacy writer requires Java (`java` and `javac`) and the exact verified Jackcess and Apache Commons JARs in `DEVELOPMENT_ZIPS/LEGACY_TOOLCHAIN/`; these are not bundled here. Native blank templates and the switch artwork containing third-party platform logos are also withheld. The Save/Export controls remain text-labelled. This preview is not a standalone installer, complete binary build recipe, or corresponding source for the earlier Q10W Windows binary.

## Licence and contributions

Original application source is licensed under **GPL-3.0-or-later**. See [COPYING](MAIN_DEVELOPMENT/COPYING), [application licence](MAIN_DEVELOPMENT/FTRS_LICENSE.txt), and [release and dependency notices](MAIN_DEVELOPMENT/RELEASE_NOTICES.txt). Third-party materials retain their respective rights and terms. Original Linux Tux mascot created by Larry Ewing using GIMP. Project artwork concepts by Garth Kay-Hards with AI-assisted illustration. FTRS is independent of the named genealogy and operating-system vendors.

Constructive feedback and contributions are welcome. Please report issues with fictional or anonymised examples; do not upload private family trees or credentials. See [privacy guidance](PRIVACY.md). Public build verification is available; code signing and complete release packages are planned; no SignPath approval is claimed.
