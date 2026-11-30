# Appendix D Source identity and model lineage

## D.1 Version and input identity

The maintenance/document snapshot is a0db363bc224c85f5f11264005bf0d9595554b61. The scientific release v0.11.0-alpha.1 points to f1ceb0d38db01d1b342a8fe56ef578de1a9a5521. The historical baseline freeze is 7ddbc1d8b0fb96c6739591c1ffdd60dcb78168d5. The head protocol was fixed at fa8710f before fitting. These identifiers refer to different evidence layers. [E16][E17][E19][E30][E31]

Sealed split SHA-256:

63ae668b8a4cf50f8e2d3ede15d57e175eb5c47628e3f22339ddbfd48f8dc3cd

Dependency lock SHA-256:

e318062fd2d7e7ca283a8a371a7512b9cf3dd1ef100e707f9e575eafa97f920e

The raw-data split and acquisition receipts contain every recording's archive, selected-image, subset, and content identity. A matching hash establishes received-content identity; it does not independently authenticate an official publisher checksum or validate the scientific measurement. [E20][E21]

## D.2 Initial correction coefficients and current frozen arrays

The original archive SHA-256 is:

f9794cbc7287640ca9db76c38278848ac25d1421de9bf0f73be0a95362e8af37

The archive member slam_reliability_pilot/results/rgbd_c_frozen_models.json has SHA-256:

304696bbe168e9542339914aef8a487089f06c040919211538e62438a6849d3d

For each preserved seed, the robust_linear coefficient matrix has shape 5 by 2. Replacing only its first row with (0,0), preserving rows 1 through 4, and serializing as contiguous row-major little-endian float64 bytes gives the same array hash as beta_functional_nominal in the corresponding current NPZ. File-container hashes and coefficient-array hashes are separate checks. [E09][E32][E49]

### Seed 11

Coefficient-array SHA-256:

bb8acc85fdeaabae21b5abd538dbcba557e2f87d9282d1ee09514e6f9ac6694e

Current NPZ SHA-256:

c68c52e8de10ac99989ddbd8434c2f06aa4284492c1428b531e6c729a9d28718

### Seed 23

Coefficient-array SHA-256:

cce02882373d96ca3cc4547dede76dc55b6ebdf01d8804d6fce9a6c694cb575d

Current NPZ SHA-256:

36001674a18dab05eefe5a85f36ec791925d780a1758ac540d4cb00b5242bca3

### Seed 37

Coefficient-array SHA-256:

2cac83dc33f2b045fd5e6aedea444c4a1c61072f05e8331cdd1852bbca224a9b

Current NPZ SHA-256:

ec6cd3edcc14a8a265d1ec677bcba0c3848b1729b40da21a54e582ad7a80dace

### Seed 53

Coefficient-array SHA-256:

23b70b250e95e1201006293fb489477b0fde22de4884b808a97671a223e38275

Current NPZ SHA-256:

f4c35e4c55be04568da385e61065bb5c715af25a0dd798eb4e6ba33322da554c

### Seed 71

Coefficient-array SHA-256:

9cdd99248be2547f1a0e34dd7c18b1d00ab586a90a24a891faf36e0527b7d1b9

Current NPZ SHA-256:

3661adadd626e6511f8d9a2e5fe4e8c6e6308c47db4979a482998657b4c0eb3b

All five arrays match. This verifies the saved coefficient lineage; it does not rerun the original estimation procedure or independently refit the current risk and value models.

## D.3 Linking a claim to an experimental row

A reproducible join uses recording identity, physical pair, label seed, sampler seed, action, validation design, and horizon as appropriate. Reference availability and input hash must also agree. Candidate transforms feed offline targets; risk and value predictions feed dispatch; chronological decisions feed rolling evaluation; recording summaries feed the advancement checks. A matching filename alone is insufficient evidence of the same experiment. [E23–E30]
