# Site content QA

Checked locally on 2026-11-27. No browser, server, network request, model, scorer, Git operation, or publication action was used. Scientific data and site code were not changed.

## Archived Qwen article

Result: **no blocking issue found in `archive/qwen-20261120/`.**

- All **18 files** listed in `SNAPSHOT.json` exist and match their recorded SHA256 values.
- All **27 internal HTML asset/anchor references** in the archived page resolve locally. The relative `data.json` and `code.json` fetch targets also exist inside the archive directory.
- The four entries in `code.json` point to existing source files. Their source hashes and stated line excerpts match those files.
- The reproduction ZIP passes its CRC check. Its entries use relative paths without traversal components.
- The archived page, supporting text/code/data files, and text entries inside the reproduction ZIP contain no detected private application materials, private feedback transcripts, credential strings, local machine/scratch paths, or spending-authorization conversation.

The archive README links to the earlier public article and a public source snapshot. Those external URLs were inspected as text only; their live availability was not tested.

## Completed research hub and registry

The final integration check includes the new root hub and `data/research_registry.json`.

- Both HTML files parse locally. All **51 local HTML path/anchor references** resolve, including the archive entry and the hub's figure assets.
- The registry contains **33 study records and 83 study links**. All 83 resolve to existing local target files; referenced Markdown heading anchors also resolve.
- The registry fetch target exists. `node --check app.js` passes; this checks JavaScript syntax without executing the site.
- The archive's 18 recorded file hashes remain unchanged after hub integration.
- No concrete private-content or credential hit was found in public text/code/data files or text entries inside the reproduction ZIPs. Generic matches were manually classified: provenance/export documentation states which private categories were excluded; `app.js` contains generic machine-path rejection guards; one design schema name retains `budget-screen`. These are not private conversations, actual machine paths, credential values, or funding-authorization records.

Result: **no blocking local path, syntax, archive-integrity, or private-content issue found in this snapshot.**

This is a static path/content check, not a browser-rendering, external-URL availability, code-execution, or scientific-claims audit. It does not establish that a later concurrent edit is covered.

## Original research note content update

The root note now retains the original article style and all existing Qwen controls. Its stylesheet is byte-identical to the previous personal-site page. All original anchors and scientific chart functions are retained; the initialization completion handler now restores a linked section after asynchronous chart layout. Latest policy, reference and forecast results appear separately, with their own evidence links. The full study hub is retained at `research.html`; its static UI check reads `research.js`. See `NOTE_CONTENT_CHECK.json` for the content-update checks. Earlier counts above refer to the preceding site snapshot.

## Unified article style and shorter narrative

Both public entries now load the original article stylesheet. Browser inspection found the same Times typography, 21px body and 704px article column. The research registry uses only small functional CSS additions. The note leads with the completed policy comparison; repeated narrative is replaced, and additional measurement diagnostics remain available in an existing expandable block. All prior anchors and interactive controls are preserved. Scientific data, figures and analysis code are unchanged. The current checks are recorded in `NOTE_CONTENT_CHECK.json`.
