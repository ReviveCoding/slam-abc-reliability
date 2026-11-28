#!/usr/bin/env bash
set -euo pipefail

REPOSITORY="${1:-ReviveCoding/slam-abc-reliability}"
TAG="${2:-v0.9.0-alpha.2}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

command -v git >/dev/null || { echo "git is required" >&2; exit 1; }
command -v gh >/dev/null || { echo "GitHub CLI is required" >&2; exit 1; }
gh auth status --hostname github.com

if [[ ! -d .git ]]; then
  git init -b main
fi
git config user.name >/dev/null 2>&1 || git config user.name "Jinwoo Bae"
git config user.email >/dev/null 2>&1 || git config user.email "71413722+ReviveCoding@users.noreply.github.com"

git add --all
if ! git rev-parse --verify HEAD >/dev/null 2>&1; then
  git commit -m "Private research preview v0.9.0-alpha.2"
elif ! git diff --cached --quiet; then
  git commit -m "Update private research preview v0.9.0-alpha.2"
fi

if ! gh repo view "$REPOSITORY" >/dev/null 2>&1; then
  gh repo create "$REPOSITORY" --private \
    --description "Private research repository for reliability-conditioned RGB-D pose estimation" \
    --source . --remote origin --push
else
  visibility="$(gh repo view "$REPOSITORY" --json visibility --jq .visibility)"
  if [[ "$visibility" != "PRIVATE" ]]; then
    gh repo edit "$REPOSITORY" --visibility private --accept-visibility-change-consequences
  fi
  expected="https://github.com/${REPOSITORY}.git"
  if git remote get-url origin >/dev/null 2>&1; then
    current="$(git remote get-url origin)"
    if [[ "$current" != "$expected" && "$current" != "git@github.com:${REPOSITORY}.git" ]]; then
      git remote set-url origin "$expected"
    fi
  else
    git remote add origin "$expected"
  fi
  git branch -M main
  git push -u origin main
fi

if ! git ls-remote --exit-code --tags origin "refs/tags/$TAG" >/dev/null 2>&1; then
  git tag -a "$TAG" -m "SLAM-ABC private research preview $TAG"
  git push origin "$TAG"
fi

notes="release/RELEASE_NOTES_v0.9.0-alpha.2.md"
assets=(
  "release/assets/SLAM_ABC_v0.9.0-alpha.2_Reproducibility_Bundle.zip"
  "release/assets/SLAM_ABC_v0.9.0-alpha.2_Analysis_KO.md"
  "release/assets/SLAM_ABC_v0.9.0-alpha.2_SHA256.txt"
)
for asset in "${assets[@]}"; do
  [[ -f "$asset" ]] || { echo "Missing release asset: $asset" >&2; exit 1; }
done

if gh release view "$TAG" --repo "$REPOSITORY" >/dev/null 2>&1; then
  gh release edit "$TAG" --repo "$REPOSITORY" \
    --title "SLAM-ABC v0.9 Research Preview" --notes-file "$notes" --prerelease
  gh release upload "$TAG" "${assets[@]}" --repo "$REPOSITORY" --clobber
else
  gh release create "$TAG" "${assets[@]}" --repo "$REPOSITORY" \
    --title "SLAM-ABC v0.9 Research Preview" --notes-file "$notes" --prerelease
fi

gh release view "$TAG" --repo "$REPOSITORY" --json url --jq .url
