# One-shot prompt to give Codex with this folder

Work inside this repository. Read `AGENTS.md` first and obey it as a hard constraint. Then read `CODEX_START_HERE.md`, `tasks/IMPLEMENTATION_ROADMAP.yaml`, and the architecture docs.

Goal: implement the pipeline phase-by-phase without fabricating any solver or medical results. Start with P0 and P1. Run the existing tests first. Preserve the 48 locked inputs and the V01–V06 seal. If external assets (VIVA+, LS-DYNA/license, validated football model, FEBio brain model) are absent, implement/test only the controller, discovery, dry-run, schemas, manifests, adapters and mock pipeline, then stop with an explicit blocker list. Never guess model part IDs, material constants, neck activation values or future MRI findings.

Before any real solver execution, require a resolved and hashed `configs/model_lock.locked.json`. Before validation runs, freeze and hash surrogate predictions for V01–V06. Before Monte Carlo PPIM, require the validation gate to pass. Keep the Clinical Holdout inaccessible until the formal unblinding phase.

Primary PPIM must remain independent of future dMRI abnormality locations. Subject-specific dMRI fibre projection is secondary only.

At the end of each phase: run tests, update provenance, write a concise `PHASE_<id>_REPORT.md`, and list unresolved blockers. Do not move to a later gate if acceptance criteria fail.
