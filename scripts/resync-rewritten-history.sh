#!/usr/bin/env bash
# Move an existing clone of nhonhoa/projectbrain onto the history rewritten on 2026-12-06.
# Guide: docs/history-rewrite.md. Run it in Git Bash (Windows) or any POSIX shell, from the
# main worktree of the clone:
#
#   bash resync-rewritten-history.sh --dry-run   # show what it would do
#   bash resync-rewritten-history.sh
#
# It first saves everything (a bundle of every ref, one patch per local commit, the uncommitted
# diff, each stash), then points main at the new history, deletes the branches, tags and stashes
# built on the old one, fetches the new tags and purges the old objects. Untracked files are
# left alone. Nothing is pushed.
set -euo pipefail

# First commit the rewrite changed, and main when the old repository was replaced (old ids).
OLD_MARK=${OLD_MARK:-bcd83058eda88b4e4cb27c3abc2e32fd658cb120}
OLD_TIP=${OLD_TIP:-9c768048dc9fe2e4b270cd595f9ccc29c464e3de}
REMOTE_MATCH=${REMOTE_MATCH:-nhonhoa/projectbrain}

DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1
run() {
    echo "+ $*"
    if [ "$DRY" = 0 ]; then "$@"; fi
}
die() {
    echo "error: $*" >&2
    exit 1
}

top=$(git rev-parse --show-toplevel) || die "not inside a git repository"
cd "$top"
case "$(git remote get-url origin 2>/dev/null)" in
    *"$REMOTE_MATCH"*) ;;
    *) die "origin of $top is not $REMOTE_MATCH" ;;
esac
[ "$(git rev-parse --git-dir)" = "$(git rev-parse --git-common-dir)" ] \
    || die "run this from the main worktree, not a linked one"
[ "$(git worktree list | wc -l)" -eq 1 ] \
    || die "remove the other worktrees first (git worktree list), after saving their work"
gitdir=$(git rev-parse --git-dir)
for op in rebase-merge rebase-apply MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD; do
    [ -e "$gitdir/$op" ] && die "finish or abort the $op in progress first"
done

is_old() { # is_old <rev>: built on the old history?
    git cat-file -e "$OLD_MARK^{commit}" 2>/dev/null \
        && git merge-base --is-ancestor "$OLD_MARK" "$1" 2>/dev/null
}

# Tags are left out: a fetch would refuse to replace the old ones anyway.
git fetch origin --prune --no-tags
git rev-parse -q --verify refs/remotes/origin/main >/dev/null || die "origin/main not found"
is_old refs/remotes/origin/main && die "origin/main is still the old history: wrong remote?"

old_branches=()
while read -r ref; do
    if is_old "$ref"; then old_branches+=("${ref#refs/heads/}"); fi
done < <(git for-each-ref --format='%(refname)' refs/heads)
old_tags=()
while read -r ref; do
    if is_old "$ref"; then old_tags+=("${ref#refs/tags/}"); fi
done < <(git for-each-ref --format='%(refname)' refs/tags)
stashes=$(git stash list | wc -l)

if [ ${#old_branches[@]} -eq 0 ] && [ ${#old_tags[@]} -eq 0 ] && [ "$stashes" -eq 0 ] \
    && ! git cat-file -e "$OLD_MARK^{commit}" 2>/dev/null; then
    echo "Already on the new history: nothing to do."
    exit 0
fi
echo "Branches on the old history: ${old_branches[*]:-none}"
echo "Tags on the old history: ${#old_tags[@]}; stashes: $stashes"

# Commits that were public on the old history: every remote ref, everything the remote refs ever
# pointed to (reflog), the old tags and the old main. What a branch has beyond them is local work.
public=()
while read -r ref; do
    public+=("$ref")
    while read -r sha; do
        if git cat-file -e "$sha^{commit}" 2>/dev/null; then public+=("$sha"); fi
    done < <(git reflog show --format=%H "$ref" 2>/dev/null || true)
done < <(git for-each-ref --format='%(refname)' refs/remotes)
while read -r ref; do public+=("$ref"); done < <(git for-each-ref --format='%(refname)' refs/tags)
if git cat-file -e "$OLD_TIP^{commit}" 2>/dev/null; then public+=("$OLD_TIP"); fi

backup="$(dirname "$top")/$(basename "$top")-old-history-$(date +%Y%m%d-%H%M%S)"
echo "Backup folder: $backup"
local_work=0
start=$(git symbolic-ref -q --short HEAD || echo "")
if [ "$DRY" = 0 ]; then
    mkdir -p "$backup"
    git bundle create "$backup/all.bundle" --all
    git status --porcelain=v1 >"$backup/status.txt"
    if ! git diff --quiet HEAD; then
        git diff HEAD --binary >"$backup/uncommitted-${start:-detached}.patch"
        local_work=1
    fi
    for ((i = 0; i < stashes; i++)); do
        git stash show -p --binary "stash@{$i}" >"$backup/stash-$i.patch"
        local_work=1
    done
fi
for b in "${old_branches[@]}"; do
    commits=$(git rev-list --reverse --no-merges "refs/heads/$b" --not "${public[@]}")
    [ -z "$commits" ] && continue
    echo "Local commits on $b: $(echo "$commits" | wc -l)"
    local_work=1
    if [ "$DRY" = 0 ]; then
        n=1
        for c in $commits; do
            git format-patch -q -1 --start-number "$n" -o "$backup/patches/$b" "$c"
            n=$((n + 1))
        done
    fi
done

run git checkout -q -f -B main refs/remotes/origin/main
run git branch -q --set-upstream-to=origin/main main
for b in "${old_branches[@]}"; do
    [ "$b" = main ] || run git branch -q -D "$b"
done
[ ${#old_tags[@]} -eq 0 ] || run git tag -d "${old_tags[@]}"
[ "$stashes" -eq 0 ] || run git stash clear
run git fetch -q origin --tags --force

purge=(git reflog expire --expire=now --all)
gc=(git gc -q --prune=now)
if [ "$DRY" = 1 ]; then
    echo "Dry run: nothing changed besides fetching origin/main."
    exit 0
fi
if [ "$local_work" = 0 ]; then
    run "${purge[@]}"
    run "${gc[@]}"
    rm -rf "$backup"
    echo "Done: main is on the new history and no local work was found."
    exit 0
fi

cat <<EOF

Done: main is on the new history. Your local work is saved in
  $backup
Replay what you still want, branch by branch: the commits first, then that branch's
uncommitted diff (it was taken on top of them), then a stash if you want it:
  git switch -c <branch> origin/main        # for main: git switch main
  git am --3way "$backup/patches/<branch>"/*.patch
  git apply --3way "$backup/uncommitted-<branch>.patch" && git reset -q
  git apply --3way "$backup/stash-0.patch" && git reset -q
Check the result before you commit or push (the hooks run pbrain check), then purge the old
objects and delete the backup folder; it holds the old history, so never push or share it:
  ${purge[*]} && ${gc[*]}
EOF
