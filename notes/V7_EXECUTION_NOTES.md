# V7 execution notes

- Restored the full v3 package and overlaid the v5 and v6 patches in order.
- Reproduced 143 baseline tests and 180 v6 audit checks before editing.
- Rebuilt a common baseline/half/full pair cache for six recordings.
- Fixed the v6 trajectory-frame duplication bug and regenerated complete frame logs.
- The initial all-seed H=10 teacher implementation exceeded the execution limit twice. The contract was changed to a canonical physical run (label seed 11, sampler 101), consistent with not treating label/sampler repetitions as independent environments. H=3 and H=5 remain exact; H=10 uses beam width 16.
- External TUM downloads were attempted from official and webshare hosts, but DNS/download access failed. No observed recording was renamed as blind data.
- Native BA/loop-closure integration was not executed because the preregistered blind-data and pre-gate compute criteria were not met.
