# Stage-A discovery and deck contract v1.2

## Locked external model
Primary candidate is VIVA+ v2.0.1, 50M-standing. The package does **not** assume the local file layout until the official archive is downloaded and hashed.

Official VIVA+ documentation states:
- models are LS-DYNA explicit and use mm–ms–kg;
- `vivaplus-90-outputs-nodes.k` defines history nodes and local coordinate systems, including `HE-Head-CoG-Local`;
- `vivaplus-91-output-settings.k` defines output intervals and database cards;
- `vivaplus-92-outputs-elements.k` defines element history sets;
- postprocess definitions include `00_vivaplus_IDs.def`, `10_head.def`, and `91_kinematics.def`.

## Discovery workflow
1. Run `tools/acquire_assets.py vivaplus-2.0.1 --allow-network --extract` on a networked machine.
2. Run `tools/inspect_vivaplus.py external_models/vivaplus-v2.0.1`.
3. Review `manifests/vivaplus_inspection.json` manually.
4. Resolve and lock:
   - exact main key path;
   - archive and mesh hashes;
   - head-CoG output mapping;
   - facial contact surface/set mapping;
   - recommended control-card include;
   - collision-free custom ID range.
5. Do not execute a real Stage-A case until those fields are signed off.

## Football adapter contract
The validated football model must expose an explicit per-case parameter interface for mass, internal pressure and initial velocity components, or provide a deterministic builder that rewrites the ball include. The FEM-PPIM controller never guesses LS-DYNA material or pressure cards.

## Deck generation rule
`src/femppim/lsdyna_case.py` intentionally builds only a deterministic wrapper over already locked external includes. Solver-specific football injection/contact details must come from the locked adapter contract.
