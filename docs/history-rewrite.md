# History rewrite of 2026-12-06

On 2026-12-06 the history of this repository was rewritten and the GitHub repository was
recreated. The goal was to remove the names of private projects from old files and commit
messages; see "Public repositories" in the README for the rule that now keeps them out.

- Tag names and release versions did not change. The files at each tag are the same as before,
  except for those names.
- Every commit from the first changed one onward has a new id. The old ids no longer exist on
  GitHub.
- The releases were recreated, and their wheels and sdists were rebuilt from the new tags.

## Am I affected?

| You have | What to do |
|---|---|
| An install pinned to a tag: `...projectbrain@v0.16.0`, `...@hub-embed-v0.5.0#subdirectory=packages/hub-embed` | Nothing. Installing again works. |
| An install or lock file pinned to a commit id | Pin the tag instead. To see the new ids, run `git ls-remote https://github.com/nhonhoa/projectbrain`. |
| hub-embed before 0.5.0 with the SSO SDK adapter | The rewrite renamed the SDK that those tags import, so they no longer work with a real SDK. Move to `hub-embed-v0.5.0`, which reads the SDK from settings (see its README). |
| A clone, including an editable install (`pip install -e`) | Run the script below, or clone again. |

## A clone made before the rewrite

Do not push anything from such a clone until it is moved to the new history. A push of any branch
built on the old history would upload the old history again. That is also true of a new branch name.

### With the script (keeps local work)

Run this in Git Bash on Windows, or in any POSIX shell, from the main folder of the clone:

```bash
git fetch origin --no-tags
git show origin/main:scripts/resync-rewritten-history.sh > ../resync.sh
bash ../resync.sh --dry-run    # shows the branches, tags and local commits it found
bash ../resync.sh
rm ../resync.sh
```

[`scripts/resync-rewritten-history.sh`](../scripts/resync-rewritten-history.sh) stops if `origin`
is not this repository, if a merge, rebase, cherry-pick, revert or bisect is in progress, or if
the clone has linked worktrees. Save the work in a linked worktree and remove it first. Then the
script:

1. Saves everything to a folder next to the clone, `<clone>-old-history-<time>`:
   - a bundle of every ref, plus every local commit that no ref holds;
   - one patch per local commit, that is, every commit the remote never had. Commits on a branch
     go to `patches/<branch>`. Commits on no branch (a detached HEAD, a local tag, `ORIG_HEAD`,
     or only in a reflog) go to `patches-unbranched`. `local-commits.txt` lists them all. A local
     tag counts as local work through its commits, even when it has the name of a remote tag;
   - the uncommitted diff;
   - each stash.
2. Points `main` at `origin/main`.
3. Deletes the branches, tags and stashes built on the old history.
4. Fetches the new tags.
5. Leaves untracked files such as `pbrain.local.toml` and `.venv` alone. It pushes nothing.

What happens next depends on what the script found:

- **No local work.** The script removes the old objects and the backup folder, and you are done.
  Running it again prints "Already on the new history". If a ref the script does not touch
  (notes, a custom ref such as `refs/original/...`) still points into the old history, the script
  names it: the purge cannot remove the old objects until you delete that ref and purge again.
- **Local work.** The script keeps the old objects and the backup folder, then prints the commands
  to replay the work:
  1. Replay each branch's commits with `git am --3way`.
  2. Apply that branch's uncommitted diff with `git apply --3way`. The diff was taken on top of
     those commits, so it goes in after them.
  3. Review the result, then remove the old objects with
     `git reflog expire --expire=now --all && git gc --prune=now`.
  4. Delete the backup folder. It holds the old history: never push it or share it.

### By cloning again (no local work to keep)

1. Rename the old folder.
2. Clone `https://github.com/nhonhoa/projectbrain` into the old name.
3. Copy back the untracked files you need, such as `pbrain.local.toml`.
4. Recreate the virtual environment.
5. Delete the old folder.

### Afterwards

- Set up the private terms before the first commit, so that the hooks can refuse private names.
  See "Public repositories" in the README.
- Local package caches may still hold wheels built from the old tags. They never leave the machine.
  To remove them, run `pip cache purge` or `uv cache clean`.
