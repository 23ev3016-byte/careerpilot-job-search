# v1.8 development candidate

- Replaced the operations navigation with a grouped dashboard. Preserved the old tracker at /classic.
- Added application planning, transition history, evidence-aware ranking, review warnings, cancelled scans, resume comparison, structured practice and activity reports.
- Strengthened DOCX validation, model grounding, private authentication and dependency hygiene. Added a non-overwriting database recovery tool.
- SQLite tables and triggers are additive. Earlier stages cannot be reconstructed. Back up before upgrade. Review TESTING.md and PROGRESS.md before release.
