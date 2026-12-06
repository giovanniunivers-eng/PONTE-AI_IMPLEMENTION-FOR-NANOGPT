# LS-DYNA deck templates

No hard-coded VIVA+ IDs/cards are supplied here because the exact VIVA+ release, ID ranges, facial surface, head-CG history node and neck-state mechanism must be inspected and locked first.

Codex should implement a deck generator that:
1. includes the exact VIVA+ standing-male main file;
2. includes the official recommended VIVA+ control-card file unless a documented deviation is required;
3. includes a validated football submodel using non-overlapping IDs;
4. creates/locks contact between the football and the validated facial surface;
5. applies the run-specific initial football velocity vector;
6. sets run termination/output intervals;
7. preserves VIVA+ outputs / Dynasaur-compatible head kinematics;
8. writes a provenance header with run ID, hashes and lock version.

Do not guess keyword syntax or IDs. Read the exact locked LS-DYNA Rxx manuals and VIVA+ release files.
