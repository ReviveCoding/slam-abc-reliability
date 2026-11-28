# Private repository policy

Repository visibility must remain private until the owner explicitly approves a public
release. GitHub releases created from this repository are private to authorized
collaborators.

Allowed contents in Git history:

- source code
- tests
- frozen configuration and policy receipts
- compact experiment summaries
- reproducibility manifests and hashes
- synthetic or licensed small fixtures

Contents that belong in private GitHub Release assets or external authorized storage:

- full reproducibility bundles
- large caches and raw experiment archives
- downloaded RGB-D datasets
- generated raw recordings

Do not invite collaborators without the owner's approval. Do not change repository
visibility through automation unless the command explicitly requests private visibility.
