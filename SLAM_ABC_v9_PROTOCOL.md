# SLAM-ABC v9 Protocol

v9 is a frozen blind-validation and native-accuracy-integration protocol. The primary Balanced policy and the Conservative/Gain sensitivity profiles are copied from v8 without threshold changes. Previously observed development recordings cannot be renamed as calibration or blind data.

## Required sequence

1. Acquire at least 10 independent, previously unused RGB-D recordings.
2. Seal 4 calibration and at least 6 blind recordings by source-recording ID.
3. Run the frozen pairwise and trajectory evaluation.
4. Enter local BA accuracy integration only if the Balanced blind gate passes.
5. Enter real-time deployment work only if the independent Pre-gate efficiency gate also passes.

## Frozen primary

- Translation disagreement: 7.0 mm maximum
- Rotation disagreement: 0.262 degrees maximum
- Temporal cosine: 0.9 minimum
- Full entry: three consecutive qualifying frames
- Half return: two consecutive non-qualifying frames
- EMA beta: 0.8
- Half correction: 0.5 strength with 3 px / 4 px hysteresis

## Prohibited online inputs

- Remaining episode fraction
- Total future sequence length
- Future termination time
- Reference pose
- Future loss
- Future mode

The machine-readable source of truth is `protocol_v9.json`.
