# Windows build verification

The public source preview uses GitHub Actions to verify Windows x64 compilation from the common source tree. Open **Actions → FTRS Windows build verification → Run workflow** to start a manual run on main. Changes to the workflow, source, requirements, or template also trigger it on main.

The job installs the established Python 3.13.12, PySide6 6.10.2, openpyxl 3.1.5 and PyInstaller 6.22.3 versions, checks the source and exact spreadsheet headers, tests a fictional GEDCOM and constructs the Welcome window offscreen. It then compiles a temporary one-directory Windows application and copies in the mandatory blank research spreadsheet template. The log records installed dependencies and the generated executable hash.

This is a compilation check, not a binary distribution or full functional acceptance test. No executable artifact is uploaded or released. Native blank database templates, third-party switch artwork and the native Legacy runtime are not bundled in this public preview. Complete Windows acceptance, dependency/source redistribution review, and the outstanding Microsoft security investigation remain separate release gates. The earlier Q10W executable is not rebuilt or replaced by this workflow.

Code signing is planned, not approved. SignPath integration, immutable action/dependency pinning, version metadata, signing policy, release approval controls and complete corresponding-source packaging must be addressed before signed public releases. No signing secrets or family data are used here.

The authoritative application development workspace remains separate from the public repository. This workflow does not edit application files.
