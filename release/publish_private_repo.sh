#!/usr/bin/env bash
set -euo pipefail

REPOSITORY="${1:-ReviveCoding/slam-abc-reliability}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
TAG="${2:-v$(tr -d '\r\n' < VERSION)}"
BRANCH="$(git branch --show-current)"
[[ -n "$BRANCH" ]] || { echo "Publish from a named branch" >&2; exit 1; }

command -v git >/dev/null || { echo "git is required" >&2; exit 1; }
command -v gh >/dev/null || { echo "GitHub CLI is required" >&2; exit 1; }
gh auth status --hostname github.com

git config user.name >/dev/null 2>&1 || git config user.name "Jinwoo Bae"
git config user.email >/dev/null 2>&1 || git config user.email "71413722+ReviveCoding@users.noreply.github.com"

git add --all
if ! git diff --cached --quiet; then
  git commit -m "Private research preview $TAG"
fi

if ! gh repo view "$REPOSITORY" >/dev/null 2>&1; then
  gh repo create "$REPOSITORY" --private \
    --description "Private research repository for reliability-conditioned RGB-D pose estimation" \
    --source . --remote origin --push
else
  visibility="$(gh repo view "$REPOSITORY" --json visibility --jq .visibility)"
  [[ "$visibility" == "PRIVATE" ]] || \
    gh repo edit "$REPOSITORY" --visibility private --accept-visibility-change-consequences
  expected="https://github.com/${REPOSITORY}.git"
  if git remote get-url origin >/dev/null 2>&1; then
    current="$(git remote get-url origin)"
    if [[ "$current" != "$expected" && "$current" != "git@github.com:${REPOSITORY}.git" ]]; then
      git remote set-url origin "$expected"
    fi
  else
    git remote add origin "$expected"
  fi
  git push -u origin "$BRANCH"
fi

if ! git ls-remote --exit-code --tags origin "refs/tags/$TAG" >/dev/null 2>&1; then
  git tag -a "$TAG" -m "SLAM-ABC private research preview $TAG"
  git push origin "$TAG"
fi

notes="release/RELEASE_NOTES_${TAG}.md"
full="release/assets/SLAM_ABC_${TAG}_Full_Results.zip"
reproduction="release/assets/SLAM_ABC_${TAG}_Reproducibility_Bundle.zip"
if [[ -f "$full" ]]; then primary="$full"; else primary="$reproduction"; fi
assets=(
  "$primary"
  "release/assets/SLAM_ABC_${TAG}_Analysis_KO.md"
  "release/assets/SLAM_ABC_${TAG}_SHA256.txt"
)
for file in "$notes" "${assets[@]}"; do
  [[ -f "$file" ]] || { echo "Missing release file: $file" >&2; exit 1; }
done

title="SLAM-ABC $TAG Private Research Preview"
if gh release view "$TAG" --repo "$REPOSITORY" >/dev/null 2>&1; then
  gh release edit "$TAG" --repo "$REPOSITORY" --title "$title" --notes-file "$notes" --prerelease
  gh release upload "$TAG" "${assets[@]}" --repo "$REPOSITORY" --clobber
else
  gh release create "$TAG" "${assets[@]}" --repo "$REPOSITORY" \
    --title "$title" --notes-file "$notes" --prerelease
fi

gh release view "$TAG" --repo "$REPOSITORY" --json url --jq .url
