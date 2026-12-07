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
# built on the old one and fetches the new tags. Only if no local work was found, it purges the
# old objects and deletes the backup. Local work is any uncommitted change, any stash, and any
# commit the remote never had that the purge would delete: on a branch, a detached HEAD, a local
# tag, ORIG_HEAD or only in a reflog. Untracked files are left alone. Nothing is pushed.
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
for op in rebase-merge rebase-apply MERGE_HEAD CHERRY_PICK_HEAD REVERT_HEAD sequencer BISECT_LOG; do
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
# pointed to (reflog) and the old main. What anything else holds beyond them is local work.
# Local tags are not public: a tag can be made or moved locally, and the old remote tags are gone,
# so a tag counts only through the commits it holds.
public=()
while read -r ref; do
    public+=("$ref")
    while read -r sha; do
        if git cat-file -e "$sha^{commit}" 2>/dev/null; then public+=("$sha"); fi
    done < <(git reflog show --format=%H "$ref" 2>/dev/null || true)
done < <(git for-each-ref --format='%(refname)' refs/remotes)
if git cat-file -e "$OLD_TIP^{commit}" 2>/dev/null; then public+=("$OLD_TIP"); fi

# Refs this script leaves in place (other branches, other tags, notes, custom refs): what they hold
# survives the purge. main is moved, the old branches and tags and the stash are deleted.
surviving=()
kept_old=()
while read -r ref; do
    case "$ref" in
        refs/remotes/* | refs/stash | refs/heads/main) continue ;;
        refs/heads/* | refs/tags/*) if is_old "$ref"; then continue; fi ;;
        *) if is_old "$ref"; then kept_old+=("$ref"); fi ;;
    esac
    surviving+=("$ref")
done < <(git for-each-ref --format='%(refname)')

# Every commit the purge would delete that the remote never had: on HEAD (detached or not), a
# branch or tag about to be deleted, a stash, ORIG_HEAD or only in a reflog.
holders=(--all --reflog HEAD)
if git rev-parse -q --verify ORIG_HEAD >/dev/null; then holders+=(ORIG_HEAD); fi
at_risk=$(git rev-list "${holders[@]}" --not "${public[@]}" "${surviving[@]}")
# Stash internals (index and untracked commits) are saved as stash patches, not as commits.
stash_parts=" "
while read -r s; do
    for p in 2 3; do
        if sha=$(git rev-parse -q --verify "$s^$p" 2>/dev/null); then stash_parts+="$sha "; fi
    done
done < <(git reflog show --format=%H refs/stash 2>/dev/null || true)
# The same commits, minus those patched per branch below and the stash internals.
other=()
old_heads=()
for b in "${old_branches[@]}"; do old_heads+=("refs/heads/$b"); done
while read -r c; do
    if [ -n "$c" ] && [[ "$stash_parts" != *" $c "* ]]; then other+=("$c"); fi
done < <(git rev-list --reverse --topo-order --no-merges "${holders[@]}" \
    --not "${public[@]}" "${surviving[@]}" "${old_heads[@]}")
if [ -n "$at_risk" ]; then
    echo "Local commits the purge would delete: $(printf '%s\n' "$at_risk" | wc -l)"
fi
echo "Local commits outside the branches: ${#other[@]}"

backup="$(dirname "$top")/$(basename "$top")-old-history-$(date +%Y%m%d-%H%M%S)"
echo "Backup folder: $backup"
local_work=0
if [ -n "$at_risk" ]; then local_work=1; fi
start=$(git symbolic-ref -q --short HEAD || echo "")
if [ "$DRY" = 0 ]; then
    mkdir -p "$backup"
    # A bundle holds refs only: name every at-risk commit that has no at-risk child, so commits
    # held by a detached HEAD, ORIG_HEAD, a reflog or an older stash entry get into it too.
    if [ -n "$at_risk" ]; then
        declare -A parent_of_risk=()
        while read -r c ps; do
            for p in $ps; do parent_of_risk[$p]=1; done
        done < <(printf '%s\n' "$at_risk" | git rev-list --stdin --no-walk --parents)
        i=0
        for c in $at_risk; do
            if [ -z "${parent_of_risk[$c]:-}" ]; then
                git update-ref "refs/resync-keep/$i" "$c"
                i=$((i + 1))
            fi
        done
        git log --no-walk --format='%H %ad %s' --date=short $at_risk >"$backup/local-commits.txt"
    fi
    git bundle create "$backup/all.bundle" --all
    git for-each-ref --format='delete %(refname)' refs/resync-keep | git update-ref --stdin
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
if [ "$DRY" = 0 ]; then
    n=1
    for c in "${other[@]}"; do
        git format-patch -q -1 --start-number "$n" -o "$backup/patches-unbranched" "$c"
        n=$((n + 1))
    done
fi
if [ ${#kept_old[@]} -gt 0 ]; then
    echo "These refs stay and keep old-history objects, so the purge cannot remove them:"
    printf '  %s
' "${kept_old[@]}"
fi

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
Commits that were on no branch (detached HEAD, a local tag, a reflog) are in patches-unbranched,
listed in local-commits.txt; any listed commit can also be fetched back from all.bundle:
  git fetch "$backup/all.bundle" 'refs/resync-keep/*:refs/recovered/*'
Check the result before you commit or push (the hooks run pbrain check), then purge the old
objects and delete the backup folder; it holds the old history, so never push or share it:
  ${purge[*]} && ${gc[*]}
EOF
