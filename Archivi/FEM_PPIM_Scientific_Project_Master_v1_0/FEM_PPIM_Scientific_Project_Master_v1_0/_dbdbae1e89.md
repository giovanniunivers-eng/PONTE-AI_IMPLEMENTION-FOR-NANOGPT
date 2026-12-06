# Stage-B FEBio prescribed skull-motion contract v1.2

Stage A produces normalized 6-DOF skull kinematics in `head_kinematics.csv`.

The Stage-B controller converts:
- translations to displacement relative to the first sample (mm);
- orientation quaternions to a sign-continuous relative rotation-vector series (radians).

The generated XML fragment uses FEBio rigid-body constraints:
- three `rigid_displacement` constraints (`x`, `y`, `z`);
- one `rigid_rotation_vector` constraint with three independently controlled rotation-vector components.

The fragment does **not** define the brain mesh/materials. It is inserted into a separately locked FEBio brain model whose skull boundary is represented by a rigid body or rigidly attached node/surface set.

## Critical sign/coordinate rule
Stage A and Stage B must share the protocol coordinate convention (+x anterior, +y left, +z superior) or an explicit frozen transform must be applied and unit tested. No implicit coordinate change is allowed.

## Units
The motion fragment is generated in mm–ms–radians. A Stage-B model using another unit system requires a locked conversion step before confirmatory execution.


## Automatic merge
`merge_motion_into_febio()` now parses the locked base `.feb`, finds the highest existing load-controller ID, allocates six non-colliding controllers, appends the three rigid translations and one rigid rotation-vector BC, and writes `brain_case.feb` without changing Mesh or Material sections.

This is intentionally limited to boundary/load insertion. Output variable selection and material-field extraction remain model-specific and must be locked before confirmatory execution.
