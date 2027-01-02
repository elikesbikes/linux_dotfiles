#!/bin/bash
#
# ------------------------------------------------------------
# Git, Docker, and SSH Helper Functions
# ------------------------------------------------------------
# This file defines a set of interactive shell functions used for:
#
# - Git workflows (add / commit / pull / push)
# - Repository-specific wrappers (dotfiles, tutorials)
# - Optional Git tagging during commits
# - Docker container shell access
# - SSH convenience wrappers using kitty +kitten
#
# These functions are intended to be *sourced* into an interactive
# shell (e.g., from ~/.bashrc or ~/.bash_functions), not executed
# directly as a script.
# ------------------------------------------------------------


# ------------------------------------------------------------
# colormap
# ------------------------------------------------------------
# Prints a 256-color palette to the terminal.
# Useful for testing terminal color support and themes.
# ------------------------------------------------------------
function colormap() {
  for i in {0..255}; do
    print -Pn "%K{$i}  %k%F{$i}${(l:3::0:)i}%f " \
      ${${(M)$((i%6)):#3}:+$'\n'}
  done
}


# ------------------------------------------------------------
# dockerent
# ------------------------------------------------------------
# Opens an interactive Bash shell inside a running Docker container.
#
# Usage:
#   dockerent <container_name_or_id>
# ------------------------------------------------------------
function dockerent() {
  sudo docker exec -it "$1" /bin/bash
}


# ------------------------------------------------------------
# dockerents
# ------------------------------------------------------------
# Opens an interactive SH shell inside a running Docker container.
# Useful for minimal containers that do not include bash.
#
# Usage:
#   dockerents <container_name_or_id>
# ------------------------------------------------------------
function dockerents() {
  sudo docker exec -it "$1" /bin/sh
}


# ------------------------------------------------------------
# _sync_repo_to_remotes
# ------------------------------------------------------------
# Pulls the latest changes for a given repo path on rocky and
# hailmary via SSH. Warns but does not fail if a host is down.
#
# Usage:
#   _sync_repo_to_remotes "/home/ecloaiza/devops/github/adastra"
# ------------------------------------------------------------
_sync_repo_to_remotes() {
  local REPO_PATH="$1"
  local REPO_NAME
  REPO_NAME=$(basename "$REPO_PATH")

  for HOST in rocky hailmary; do
    echo "--> Syncing $REPO_NAME on $HOST..."
    ssh -o ConnectTimeout=5 "$HOST" "cd $REPO_PATH && git pull --ff-only origin main" 2>&1 || {
      echo "WARNING: Failed to sync $REPO_NAME on $HOST (host may be down)."
    }
  done
}


# ------------------------------------------------------------
# gacp
# ------------------------------------------------------------
# Performs a standard Git workflow:
#   1. git add .
#   2. git commit -m "<message>"
#   3. git push -u origin main
#
# This is the core primitive used by other wrapper functions.
#
# Usage:
#   gacp "Commit message"
# ------------------------------------------------------------
# Refuse to commit into a repo that is mid-rebase/merge or on a detached HEAD. On 2026-10-06 a failed
# 'git pull --rebase' left the adastra checkout half-rebased; hooks kept committing onto the detached HEAD
# for a week and nothing was pushed. Reports to stderr and Graylog (tag gacp, GIT_STUCK).
_gacp_report() {
    echo "ERROR: $1" >&2
    logger -n 192.168.5.25 -P 514 --udp -t gacp -p local0.warning \
        "GIT_STUCK: repo=$(basename "$(git rev-parse --show-toplevel 2>/dev/null)") host=$(hostname -s) $1" 2>/dev/null || true
}

_gacp_repo_ok() {
    local gd
    gd="$(git rev-parse --git-dir 2>/dev/null)" || { echo "ERROR: not a git repository" >&2; return 1; }
    if [ -d "$gd/rebase-merge" ] || [ -d "$gd/rebase-apply" ]; then
        _gacp_report "a rebase is in progress; finish it ('git rebase --continue') or abort it ('git rebase --abort') first"
        return 1
    fi
    if [ -f "$gd/MERGE_HEAD" ]; then
        _gacp_report "a merge is in progress; finish or abort it first"
        return 1
    fi
    if ! git symbolic-ref -q HEAD >/dev/null; then
        _gacp_report "HEAD is detached (not on a branch); check out main first"
        return 1
    fi
}

# Pull with rebase; on failure abort the rebase so the repo stays on its branch (local commit kept, unpushed).
_gacp_pull_rebase() {
    git pull --rebase "$@" && return 0
    git rebase --abort 2>/dev/null || true
    _gacp_report "'git pull --rebase $*' failed (conflict?); rebase aborted, local commit kept but NOT pushed. Resolve manually: git pull --rebase $*"
    return 1
}

gacp() {
    if [ -z "$1" ]; then
        echo "Error: You must provide a commit message."
        echo "Usage: gacp \"Your descriptive message\""
        return 1
    fi

    _gacp_repo_ok || return 1

    echo "--> Running: git add ."
    git add . || return 1

    local MESSAGE="$1"
    echo "--> Running: git commit -m \"$MESSAGE\""
    git commit -m "$MESSAGE" || return 1

    echo "--> Running: git pull --rebase origin main"
    _gacp_pull_rebase origin main || return 1

    # Some repos (e.g. linux_dotfiles) mirror to GitLab via a second
    # pushurl on 'origin' rather than a separately-named 'gitlab' remote.
    # 'git pull origin' only ever fetches origin's primary fetch URL, so
    # any commits pushed straight to that second URL from elsewhere never
    # get pulled here — the next push then silently fails non-fast-forward
    # on GitLab while still succeeding on GitHub. Pull every configured
    # origin pushurl that differs from the fetch URL before pushing.
    local FETCH_URL PUSH_URL
    FETCH_URL="$(git remote get-url origin 2>/dev/null)"
    while IFS= read -r PUSH_URL; do
        [ -z "$PUSH_URL" ] && continue
        [ "$PUSH_URL" = "$FETCH_URL" ] && continue
        echo "--> Running: git pull --rebase $PUSH_URL main"
        _gacp_pull_rebase "$PUSH_URL" main || return 1
    done < <(git remote get-url --all origin 2>/dev/null)

    if git remote get-url gitlab &>/dev/null; then
        echo "--> Running: git pull --rebase gitlab main"
        _gacp_pull_rebase gitlab main || return 1
    fi

    echo "--> Running: git push -u origin main"
    git push -u origin main || return 1

    echo "SUCCESS: Changes committed and pushed to main."
}

# ------------------------------------------------------------
# gpull
# ------------------------------------------------------------
# Pulls the latest changes from the remote tracking branch
# into the current branch.
#
# Usage:
#   gpull
# ------------------------------------------------------------
gpull() {
    echo "--> Running: git pull"
    git pull || {
      echo "Error: Pull failed. Resolve conflicts if needed."
      return 1
    }
    echo "SUCCESS: Local copy refreshed with remote changes."
}


# ------------------------------------------------------------
# gpull_force
# ------------------------------------------------------------
# Makes the current branch match origin exactly: fetches, then
# hard-resets to origin/<current branch>. DISCARDS local commits
# and uncommitted changes to tracked files (untracked files stay).
# Replaced the old `repopullforce` alias (v1.7.0).
#
# Usage:
#   gpull_force
# ------------------------------------------------------------
gpull_force() {
    local branch
    branch=$(git rev-parse --abbrev-ref HEAD 2>/dev/null) || {
      echo "Error: Not inside a git repository."
      return 1
    }
    if [ "$branch" = "HEAD" ]; then
      echo "Error: Detached HEAD; check out a branch first."
      return 1
    fi

    echo "--> Running: git fetch --all"
    git fetch --all || return 1

    echo "--> Running: git reset --hard origin/$branch"
    git reset --hard "origin/$branch" || return 1

    echo "--> Running: git pull"
    git pull || return 1

    echo "SUCCESS: $branch now matches origin/$branch."
}


# ------------------------------------------------------------
# gcap
# ------------------------------------------------------------
# Commits local changes and then pulls remote changes.
# Useful when you want to save work before syncing.
#
# Usage:
#   gcap "Commit message"
# ------------------------------------------------------------
gcap() {
    if [ -z "$1" ]; then
        echo "Error: You must provide a commit message."
        return 1
    fi

    _gacp_repo_ok || return 1

    echo "--> Running: git add ."
    git add . || return 1

    local MESSAGE="$1"
    echo "--> Running: git commit -m \"$MESSAGE\""
    git commit -m "$MESSAGE" || return 1

    echo "--> Running: git pull"
    git pull || return 1

    echo "SUCCESS: Commit and pull complete."
}


# ------------------------------------------------------------
# gacp_tutorials
# ------------------------------------------------------------
# Runs the standard gacp workflow inside the tutorials repository,
# while preserving the caller’s original directory.
#
# Usage:
#   gacp_tutorials "Commit message"
# ------------------------------------------------------------
gacp_tutorials() {
  pushd $HOME/devops/github/tutorials > /dev/null || return 1
  gacp "$@"
  popd > /dev/null
}


# ------------------------------------------------------------
# gacp_mcc
# ------------------------------------------------------------
# Runs the standard gacp workflow inside the mcc repository.
#
# TARS is the source of truth for mcc: code is edited on tars and
# deployed byte-identically to rocky (dev, auto-deploy on push) and
# hailmary (prod, manual promote). Commit and push from tars.
#
# Usage:
#   gacp_mcc "Commit message"
# ------------------------------------------------------------
gacp_mcc() {
  pushd $HOME/devops/projects/mcc > /dev/null || return 1
  gacp "$@"
  popd > /dev/null
}


# ------------------------------------------------------------
# gacp_worktree / gacp_worktree_done
# ------------------------------------------------------------
# Two Claude sessions in one checkout share the same files and the same
# branch, so they overwrite each other's edits. Each session gets its own
# git worktree (own folder, own branch wt/<name>) instead. The mcc repo's
# PreToolUse hook (.claude/hooks/require-worktree.sh) blocks Edit/Write in
# the main checkout and points back here.
#
# gacp() cannot be used from a worktree: it pushes 'origin main'. Land the
# work with gacp_worktree_done instead.
#
# Env overrides (for testing against a scratch repo):
#   GACP_WORKTREE_REPO   main checkout (default ~/devops/projects/mcc)
#   GACP_WORKTREE_ROOT   where worktrees live (default <repo>-worktrees)
#
# Usage:
#   gacp_worktree [name] [claude args...]   create (or resume) and launch Claude in it
#   gacp_worktree_done [--keep] ["message"]
#                                           commit, merge main in, push the branch and open a
#                                           GitLab merge request (scripts/gitlab/mr); nothing reaches
#                                           main until the owner clicks Merge. Run it again after the
#                                           merge to update the main checkout and remove the worktree.
#                                           A Claude session may run this form (it deploys nothing).
#   gacp_worktree_merge                     OWNER ONLY: merge this worktree's MR (green tests, y/N),
#                                           which deploys, then clean up as above. Blocked for Claude.
#   gacp_worktree_done --direct [-y] [--keep] ["message"]
#                                           the old way, hotfixes only: push straight to main
#                                           (auto-deploys to rocky) after a y/N prompt; owner only,
#                                           -y is blocked for Claude by block-landing-yes.sh.
#                                           --keep lands but leaves the worktree, branch and a
#                                           running Claude session in place, so you can see the
#                                           change live and iterate: run it from a second terminal,
#                                           then run it again (without --keep) when the feature is done.
# ------------------------------------------------------------

# Gitignored files the project needs to run tests; linked, never copied (no second copy of .env).
_gwt_links() {
    printf '%s\n' .env .venv runner/cooper/node_modules runner/dashboard/node_modules .claude/settings.local.json
}

_gwt_log() {
    logger -n 192.168.5.25 -P 514 --udp -t gacp -p local0.info \
        "$1: repo=$(basename "${2:-unknown}") host=$(hostname -s) ${3:-}" 2>/dev/null || true
}

gacp_worktree() {
    local repo root name wt branch rel src dst behind exclude
    repo="${GACP_WORKTREE_REPO:-$HOME/devops/projects/mcc}"
    root="${GACP_WORKTREE_ROOT:-${repo}-worktrees}"

    if [ -n "$1" ] && [[ "$1" != -* ]]; then
        name="$1"; shift
    else
        name="wt-$(date +%m%d-%H%M)"
    fi
    if ! [[ "$name" =~ ^[a-z0-9][a-z0-9._-]*$ ]]; then
        echo "ERROR: worktree name '$name' must be lowercase letters, digits, '.', '_' or '-'" >&2
        return 1
    fi
    git -C "$repo" rev-parse --git-dir >/dev/null 2>&1 || { echo "ERROR: $repo is not a git repository" >&2; return 1; }

    wt="$root/$name"
    branch="wt/$name"

    if [ -d "$wt" ]; then
        echo "--> Worktree exists, resuming: $wt"
    else
        echo "--> Running: git fetch origin main"
        git -C "$repo" fetch -q origin main || echo "WARN: fetch failed; starting from local main" >&2
        behind="$(git -C "$repo" rev-list --count main..origin/main 2>/dev/null)"
        if [ "${behind:-0}" -gt 0 ]; then
            echo "WARN: local main is $behind commit(s) behind origin/main; the worktree starts from local main (gacp_worktree_done merges origin/main in)" >&2
        fi
        git -C "$repo" worktree prune
        mkdir -p "$root" || return 1
        if git -C "$repo" show-ref --verify --quiet "refs/heads/$branch"; then
            echo "--> Running: git worktree add $wt $branch (existing branch)"
            git -C "$repo" worktree add -q "$wt" "$branch" || return 1
        else
            echo "--> Running: git worktree add -b $branch $wt main"
            git -C "$repo" worktree add -q -b "$branch" "$wt" main || return 1
        fi
        _gwt_log WORKTREE_CREATE "$repo" "name=$name"
    fi

    # Keep the links out of 'git status' / 'git add .' (info/exclude is shared by all worktrees of the repo).
    exclude="$(git -C "$repo" rev-parse --path-format=absolute --git-path info/exclude)"
    mkdir -p "$(dirname "$exclude")"
    while IFS= read -r rel; do
        grep -qxF "/$rel" "$exclude" 2>/dev/null || echo "/$rel" >> "$exclude"
        src="$repo/$rel"; dst="$wt/$rel"
        [ -e "$src" ] || continue
        [ -e "$dst" ] || [ -L "$dst" ] && continue
        mkdir -p "$(dirname "$dst")" && ln -s "$src" "$dst"
    done < <(_gwt_links)

    # cd in the caller's shell (not a subshell) so that after Claude exits you are already in the
    # worktree and can run gacp_worktree_done straight away.
    echo "--> Launching Claude in $wt (branch $branch)"
    cd "$wt" || return 1
    claudepowerlocal "$name" "$@"
}

gacp_worktree_done() {
    local yes=0 keep=0 direct=0 msg="" top gd common main_repo branch rel unmerged ahead ans mrout title
    while [ $# -gt 0 ]; do
        case "$1" in
            -y|--yes) yes=1 ;;
            --keep) keep=1 ;;
            --direct) direct=1 ;;
            *) msg="$1" ;;
        esac
        shift
    done

    top="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "ERROR: not in a git repository" >&2; return 1; }
    gd="$(cd "$(git rev-parse --absolute-git-dir)" && pwd -P)"
    common="$(cd "$(git rev-parse --path-format=absolute --git-common-dir)" && pwd -P)"
    if [ "$gd" = "$common" ]; then
        echo "ERROR: this is the main checkout, not a worktree. Run gacp_worktree_done from inside a worktree." >&2
        return 1
    fi
    main_repo="$(dirname "$common")"
    branch="$(git symbolic-ref -q --short HEAD)"
    case "$branch" in
        wt/*) ;;
        *) echo "ERROR: worktree branch is '${branch:-detached}', expected wt/<name>" >&2; return 1 ;;
    esac

    # Resuming after a conflict: the merge is still open; finish it once nothing is unmerged.
    if [ -f "$gd/MERGE_HEAD" ]; then
        unmerged="$(git diff --name-only --diff-filter=U)"
        if [ -n "$unmerged" ]; then
            echo "ERROR: merge conflicts still unresolved in:" >&2
            echo "$unmerged" | sed 's/^/    /' >&2
            return 1
        fi
        echo "--> Running: git commit --no-edit (completing the merge)"
        git add -A && git commit --no-edit || return 1
    fi

    _gacp_repo_ok || return 1

    if [ -n "$(git status --porcelain)" ]; then
        if [ -z "$msg" ]; then
            echo "ERROR: uncommitted changes; pass a commit message: gacp_worktree_done \"message\"" >&2
            return 1
        fi
        echo "--> Running: git add ."
        git add . || return 1
        echo "--> Running: git commit -m \"$msg\""
        git commit -m "$msg" || return 1
    fi

    echo "--> Running: git fetch origin main"
    git fetch -q origin main || { _gacp_report "git fetch origin main failed; nothing pushed"; return 1; }

    echo "--> Running: git merge origin/main"
    if ! git merge --no-edit origin/main; then
        echo "" >&2
        echo "CONFLICT: main moved under this branch and the same lines changed. Files:" >&2
        git diff --name-only --diff-filter=U | sed 's/^/    /' >&2
        echo "Nothing was pushed. Review them, have Claude resolve them in this worktree, then rerun gacp_worktree_done." >&2
        _gwt_log WORKTREE_CONFLICT "$main_repo" "branch=$branch"
        return 1
    fi

    ahead="$(git rev-list --count origin/main..HEAD)"
    if [ "$ahead" -gt 0 ] && [ "$direct" != 1 ]; then
        # Merge request mode (default since v1.19.0): push the branch, open or refresh its MR, stop.
        # Nothing reaches main until the owner clicks Merge in GitLab; run this again afterwards
        # and the ahead=0 path below cleans up.
        echo ""
        git log --oneline origin/main..HEAD
        git diff --stat origin/main HEAD
        echo ""
        echo "--> Running: git push -u origin $branch"
        git push -q -u origin "HEAD:refs/heads/$branch" || { _gacp_report "push of $branch failed; no MR opened"; return 1; }
        title="$(printf '%s\n' "${msg:-$(git log -1 --no-merges --format=%s)}" | head -n 1)"  # first line only
        mrout="$("$HOME/scripts/gitlab/mr" open "$branch" "$title")" || { _gacp_report "branch $branch pushed but the MR could not be opened"; return 1; }
        echo "$mrout"
        _gwt_log WORKTREE_MR "$main_repo" "branch=$branch commits=$ahead"
        echo ""
        echo "SUCCESS: merge request ready (tests run on the branch). Open the link, wait for the pipeline, click Merge."
        echo "         Merging deploys the way a push to main does. Then run gacp_worktree_done again here to clean up."
        return 0
    fi
    if [ "$ahead" -eq 0 ] && [ "$direct" != 1 ]; then
        mrout="$("$HOME/scripts/gitlab/mr" status "$branch" 2>/dev/null)"
        case "$mrout" in
            merged\ *) echo "--> Merge request merged: ${mrout#merged }" ;;
        esac
    fi
    if [ "$ahead" -gt 0 ]; then
        echo ""
        git log --oneline origin/main..HEAD
        git diff --stat origin/main HEAD
        echo ""
        if [ "$yes" != 1 ]; then
            if [ ! -t 0 ]; then
                echo "ERROR: no terminal to confirm on; refusing to push to main without -y" >&2
                return 1
            fi
            read -r -p "Push $ahead commit(s) to main (auto-deploys to rocky)? [y/N] " ans
            case "$ans" in
                y|Y) ;;
                *) echo "Not pushed. Branch and worktree kept; rerun gacp_worktree_done to retry."; return 1 ;;
            esac
        fi

        echo "--> Running: git push origin HEAD:main"
        if ! git push origin HEAD:main; then
            echo "--> Push rejected (main moved); merging origin/main once more"
            git fetch -q origin main && git merge --no-edit origin/main || {
                echo "CONFLICT on retry; nothing pushed. Resolve and rerun gacp_worktree_done." >&2
                return 1
            }
            git push origin HEAD:main || { _gacp_report "push to main rejected twice; nothing pushed, worktree kept"; return 1; }
        fi
    else
        echo "--> Nothing to land (branch has no commits beyond origin/main)."
    fi

    # Bring the main checkout up to date, then (unless --keep) remove this worktree and its branch.
    if [ "$(git -C "$main_repo" symbolic-ref -q --short HEAD)" = "main" ]; then
        git -C "$main_repo" fetch -q origin main
        git -C "$main_repo" merge --ff-only origin/main || echo "WARN: could not fast-forward the main checkout (local changes in the way?); do it once it is clean" >&2
    else
        echo "WARN: main checkout is not on 'main'; left it alone" >&2
    fi
    if [ "$keep" = 1 ]; then
        _gwt_log WORKTREE_LANDED "$main_repo" "branch=$branch commits=$ahead"
        echo "SUCCESS: $branch landed on main ($ahead commit(s)). Worktree kept: keep working here, then run gacp_worktree_done again (add --keep to stay open again)."
        return 0
    fi
    cd "$main_repo" || return 1
    while IFS= read -r rel; do
        [ -L "$top/$rel" ] && rm -f "$top/$rel"
    done < <(_gwt_links)
    git worktree remove "$top" || { echo "WARN: worktree not removed (untracked files left in $top?); remove it by hand once checked" >&2; return 1; }
    # GitLab deletes the source branch on merge, but the local origin/<branch> copy stays and is behind
    # the branch (cleanup merged main into it), so `branch -d` refused. Prune first; it then checks HEAD.
    git fetch -q --prune origin 2>/dev/null
    git branch -d "$branch" || echo "WARN: branch $branch kept (not fully merged into local main)" >&2

    _gwt_log WORKTREE_DONE "$main_repo" "branch=$branch commits=$ahead"
    echo "SUCCESS: $branch landed on main; worktree removed. You are now in $main_repo"
}

# gacp_worktree_merge: OWNER ONLY, run in your own shell inside the worktree.
# Merges this worktree's open MR (scripts/gitlab/mr merge: tests must be green, y/N on the terminal),
# which deploys like a push to main, then cleans up via gacp_worktree_done (update main, remove the
# worktree and branch). Claude sessions are refused by ~/.claude/hooks/block-owner-merge.sh.
gacp_worktree_merge() {
    local gd common branch local_sha remote_sha
    gd="$(git rev-parse --absolute-git-dir 2>/dev/null)" || { echo "ERROR: not in a git repository" >&2; return 1; }
    gd="$(cd "$gd" && pwd -P)"
    common="$(cd "$(git rev-parse --path-format=absolute --git-common-dir)" && pwd -P)"
    if [ "$gd" = "$common" ]; then
        echo "ERROR: this is the main checkout, not a worktree. cd into the worktree whose MR you want to merge." >&2
        return 1
    fi
    branch="$(git symbolic-ref -q --short HEAD)"
    case "$branch" in
        wt/*) ;;
        *) echo "ERROR: worktree branch is '${branch:-detached}', expected wt/<name>" >&2; return 1 ;;
    esac
    # Merge only what the MR shows: no local edits or commits that never reached GitLab.
    if [ -n "$(git status --porcelain)" ]; then
        echo "ERROR: uncommitted changes here; run gacp_worktree_done \"message\" to add them to the MR first" >&2
        return 1
    fi
    git fetch -q origin "$branch" 2>/dev/null
    local_sha="$(git rev-parse HEAD)"
    remote_sha="$(git rev-parse -q --verify "origin/$branch" 2>/dev/null)"
    if [ "$local_sha" != "$remote_sha" ]; then
        echo "ERROR: this worktree is not what GitLab has for $branch; run gacp_worktree_done to update the MR first" >&2
        return 1
    fi
    "$HOME/scripts/gitlab/mr" merge "$branch" || return 1
    _gwt_log WORKTREE_MERGED "$(dirname "$common")" "branch=$branch"
    echo "--> Cleaning up"
    gacp_worktree_done
}


# ------------------------------------------------------------
# gacp_branch / gacp_branch_done / gacp_branch_merge   (v1.21.0, linux_dotfiles#29)
# ------------------------------------------------------------
# Merge requests for repos with one session at a time (the iOS apps, reviere, groceries):
# a plain branch br/<name> in the normal checkout, no worktree. Same three steps as mcc:
#   gacp_branch <name>          switch to br/<name>, made from the latest origin/main (or resume it)
#   gacp_branch_done ["msg"]    commit, merge origin/main in, push the branch, open/refresh the MR.
#                               Deploys nothing; a Claude session may run it. Run it again after
#                               a Merge-button click to go back to main and delete the branch.
#   gacp_branch_merge           merge the MR once its tests are green (mr merge --wait), which deploys
#                               like a push to main (iOS: TestFlight), then clean up as above. The owner
#                               gets a y/N on a terminal; a Claude session MAY run it (owner 2026-11-22,
#                               these repos only: mr's SESSION_MERGE allowlist; mcc stays owner-only).
# ~/.claude/hooks/require-branch.sh refuses Claude edits while such a repo is on main.
# ------------------------------------------------------------

_gbr_check() {  # sets top, branch; refuses worktrees (mcc has its own commands)
    top="$(git rev-parse --show-toplevel 2>/dev/null)" || { echo "ERROR: not in a git repository" >&2; return 1; }
    local gd common
    gd="$(cd "$(git rev-parse --absolute-git-dir)" && pwd -P)"
    common="$(cd "$(git rev-parse --path-format=absolute --git-common-dir)" && pwd -P)"
    if [ "$gd" != "$common" ]; then
        echo "ERROR: this is a worktree; use gacp_worktree_done here" >&2
        return 1
    fi
    branch="$(git symbolic-ref -q --short HEAD)"
}

gacp_branch() {
    local top branch name new
    name="$1"
    if ! [[ "$name" =~ ^[a-z0-9][a-z0-9._-]*$ ]]; then
        echo "Usage: gacp_branch <name>   (lowercase letters, digits, '.', '_' or '-')" >&2
        return 1
    fi
    _gbr_check || return 1
    new="br/$name"
    if [ "$branch" = "$new" ]; then
        echo "--> Already on $new"
        return 0
    fi
    if [ "$branch" != "main" ]; then
        echo "ERROR: on '$branch', not main. Finish it first (gacp_branch_done) or switch back to main." >&2
        return 1
    fi
    if [ -n "$(git status --porcelain)" ]; then
        echo "ERROR: uncommitted changes on main; commit or stash them before starting a branch" >&2
        git status --short >&2
        return 1
    fi
    echo "--> Running: git fetch origin main && git merge --ff-only origin/main"
    git fetch -q origin main || { echo "ERROR: git fetch failed" >&2; return 1; }
    git merge -q --ff-only origin/main || { echo "ERROR: local main has commits origin/main does not; push or fix main first" >&2; return 1; }
    if git show-ref --verify --quiet "refs/heads/$new"; then
        echo "--> Running: git switch $new (existing branch)"
        git switch -q "$new" || return 1
    else
        echo "--> Running: git switch -c $new"
        git switch -q -c "$new" || return 1
    fi
    _gwt_log BRANCH_CREATE "$top" "branch=$new"
    echo "SUCCESS: on $new in $top. Edit, then gacp_branch_done \"message\" opens the merge request."
}

# iOS apps whose build number is committed (no `build-base` file; the old gacp_<app> or the session bumped it on
# every push): if this branch still has main's exact MARKETING_VERSION and CURRENT_PROJECT_VERSION lines, add one
# commit with CURRENT_PROJECT_VERSION + 1. Otherwise TestFlight skips the merge as a duplicate build. Idempotent:
# a rerun or a branch that set its own version/build is left alone. build-base apps (sshtars, ntfytars) are skipped:
# CI computes theirs.
_gbr_ios_build() {
    local pbx cur next
    pbx="$(ls -1 ./*.xcodeproj/project.pbxproj 2>/dev/null)"
    [ -n "$pbx" ] && [ "$(printf '%s\n' "$pbx" | wc -l)" -eq 1 ] || return 0
    [ -f build-base ] && return 0
    pbx="${pbx#./}"
    _gbr_vlines() { grep -oE '(MARKETING_VERSION|CURRENT_PROJECT_VERSION) = [^;]*' | sort; }
    [ "$(git show "origin/main:$pbx" 2>/dev/null | _gbr_vlines)" = "$(_gbr_vlines < "$pbx")" ] || return 0
    cur="$(grep -m1 -oE 'CURRENT_PROJECT_VERSION = [0-9]+' "$pbx" | grep -oE '[0-9]+$')"
    [ -n "$cur" ] || return 0
    next=$(( cur + 1 ))
    sed -i -E "s/CURRENT_PROJECT_VERSION = [0-9]+;/CURRENT_PROJECT_VERSION = $next;/g" "$pbx"
    echo "--> Build number: $cur -> $next (committed-build app; main had the same version and build)"
    git add "$pbx" && git commit -q -m "build $next" || return 1
}

gacp_branch_done() {
    local top branch msg="$1" ahead title mrout
    _gbr_check || return 1
    case "$branch" in
        br/*) ;;
        *) echo "ERROR: on '${branch:-detached}', expected br/<name>; start with gacp_branch <name>" >&2; return 1 ;;
    esac
    if [ -f "$(git rev-parse --git-dir)/MERGE_HEAD" ]; then
        if [ -n "$(git diff --name-only --diff-filter=U)" ]; then
            echo "ERROR: merge conflicts still unresolved:" >&2
            git diff --name-only --diff-filter=U | sed 's/^/    /' >&2
            return 1
        fi
        git add -A && git commit -q --no-edit || return 1
    fi
    if [ -n "$(git status --porcelain)" ]; then
        if [ -z "$msg" ]; then
            echo "ERROR: uncommitted changes; pass a commit message: gacp_branch_done \"message\"" >&2
            return 1
        fi
        echo "--> Running: git add . && git commit"
        git add . && git commit -q -m "$msg" || return 1
    fi
    echo "--> Running: git fetch origin main && git merge origin/main"
    git fetch -q origin main || { _gacp_report "git fetch origin main failed; nothing pushed"; return 1; }
    if ! git merge -q --no-edit origin/main; then
        echo "CONFLICT: main moved under this branch and the same lines changed. Files:" >&2
        git diff --name-only --diff-filter=U | sed 's/^/    /' >&2
        echo "Nothing was pushed. Resolve them on this branch, then rerun gacp_branch_done." >&2
        return 1
    fi
    ahead="$(git rev-list --count origin/main..HEAD)"
    if [ "$ahead" -gt 0 ]; then
        title="$(printf '%s\n' "${msg:-$(git log -1 --no-merges --format=%s)}" | head -n 1)"
        _gbr_ios_build || { _gacp_report "build-number bump failed; nothing pushed"; return 1; }
        echo ""
        git log --oneline origin/main..HEAD
        git diff --stat origin/main HEAD
        echo ""
        echo "--> Running: git push -u origin $branch"
        git push -q -u origin "HEAD:refs/heads/$branch" || { _gacp_report "push of $branch failed; no MR opened"; return 1; }
        mrout="$("$HOME/scripts/gitlab/mr" open "$branch" "$title")" || { _gacp_report "branch $branch pushed but the MR could not be opened"; return 1; }
        echo "$mrout"
        _gwt_log BRANCH_MR "$top" "branch=$branch commits=$ahead"
        echo ""
        echo "SUCCESS: merge request ready (the branch pipeline runs the tests). Merge it with"
        echo "         gacp_branch_merge here (waits for green), or the Merge button (then gacp_branch_done again cleans up)."
        return 0
    fi
    mrout="$("$HOME/scripts/gitlab/mr" status "$branch" 2>/dev/null)"
    case "$mrout" in
        merged\ *) echo "--> Merge request merged: ${mrout#merged }" ;;
        *) echo "--> Nothing new on $branch and no merged MR (${mrout:-none}); staying on it." ; return 0 ;;
    esac
    echo "--> Running: git switch main && git merge --ff-only origin/main"
    git switch -q main || return 1
    git merge -q --ff-only origin/main || echo "WARN: could not fast-forward main; do it once it is clean" >&2
    # GitLab deleted the source branch; prune the stale origin copy so branch -d checks main (linux_dotfiles#28).
    git fetch -q --prune origin 2>/dev/null
    git branch -d "$branch" || echo "WARN: branch $branch kept (not fully merged into local main)" >&2
    _gwt_log BRANCH_DONE "$top" "branch=$branch"
    echo "SUCCESS: $branch merged; back on main ($(git log -1 --format=%h))."
}

gacp_branch_merge() {
    local top branch local_sha remote_sha
    _gbr_check || return 1
    case "$branch" in
        br/*) ;;
        *) echo "ERROR: on '${branch:-detached}', expected br/<name>" >&2; return 1 ;;
    esac
    if [ -n "$(git status --porcelain)" ]; then
        echo "ERROR: uncommitted changes; run gacp_branch_done \"message\" to add them to the MR first" >&2
        return 1
    fi
    git fetch -q origin "$branch" 2>/dev/null
    local_sha="$(git rev-parse HEAD)"
    remote_sha="$(git rev-parse -q --verify "origin/$branch" 2>/dev/null)"
    if [ "$local_sha" != "$remote_sha" ]; then
        echo "ERROR: this branch is not what GitLab has for $branch; run gacp_branch_done to update the MR first" >&2
        return 1
    fi
    "$HOME/scripts/gitlab/mr" merge --wait "$branch" || return 1
    _gwt_log BRANCH_MERGED "$top" "branch=$branch"
    echo "--> Cleaning up"
    gacp_branch_done
}


# ------------------------------------------------------------
# gacp_groceries
# ------------------------------------------------------------
# Runs the standard gacp workflow inside the groceries project.
#
# Usage:
#   gacp_groceries "Commit message"
# ------------------------------------------------------------
gacp_groceries() {
  pushd $HOME/devops/projects/groceries > /dev/null || return 1
  gacp "$@"
  popd > /dev/null
}

# ------------------------------------------------------------
# gacp_comp666
# ------------------------------------------------------------
# Runs the standard gacp workflow inside the COMP 666 coursework
# repo (private, GitLab only).
#
# Usage:
#   gacp_comp666 "Commit message"
# ------------------------------------------------------------
gacp_comp666() {
  pushd $HOME/devops/projects/school/comp666 > /dev/null || return 1
  gacp "$@"
  popd > /dev/null
}


# ------------------------------------------------------------
# syncn
# ------------------------------------------------------------
# Syncs devops/github directory structure to Obsidian, runs
# unison obsidian_sync, and cleans up empty directories.
# ------------------------------------------------------------
syncn() {
  # Only runs on hosts with a local Obsidian vault (tars)
  [ -d "$HOME/Documents/Obsidian/Loaiza" ] || return 0
  cd ~ || return 1
  rsync -a --exclude=".git" --include="*/" --exclude="*" \
    $HOME/devops/github/ \
    $HOME/Documents/Obsidian/Loaiza/IT/github/ \
  && rsync -a --exclude=".git" --include="*/" --exclude="*" \
    $HOME/Documents/Obsidian/Loaiza/IT/github/ \
    $HOME/devops/github/ \
  && unison obsidian_sync
}


# ------------------------------------------------------------
# gacp_adastra
# ------------------------------------------------------------
# Runs the standard gacp workflow inside the adastra repository,
# then syncs markdown to Obsidian via syncn.
#
# Usage:
#   gacp_adastra "Commit message"
# ------------------------------------------------------------
gacp_adastra() {
  pushd $HOME/devops/github/adastra > /dev/null || return 1
  gacp "$@" || { popd > /dev/null; return 1; }
  popd > /dev/null
  syncn
}


# ------------------------------------------------------------
# gacp_reviere-ios
# ------------------------------------------------------------
# Runs the standard gacp workflow inside the reviere-ios repository.
#
# Usage:
#   gacp_reviere-ios "Commit message"
# ------------------------------------------------------------
gacp_reviere-ios() {
  pushd $HOME/devops/projects/ios/reviere > /dev/null || return 1
  gacp "$@"
  popd > /dev/null
}
gacp_reviere_ios() { gacp_reviere-ios "$@"; }


# ------------------------------------------------------------
# gacp_cooper
# ------------------------------------------------------------
# Runs the standard gacp workflow inside the cooper-ios repository.
#
# Usage:
#   gacp_cooper "Commit message"
# ------------------------------------------------------------
gacp_cooper() {
  pushd $HOME/devops/projects/ios/cooper > /dev/null || return 1
  gacp "$@"
  popd > /dev/null
}


# ------------------------------------------------------------
# gacp_sshtars
# ------------------------------------------------------------
# Runs the standard gacp workflow inside the sshtars-ios repository.
#
# Usage:
#   gacp_sshtars "Commit message"
# ------------------------------------------------------------
gacp_sshtars() {
  pushd $HOME/devops/projects/ios/sshtars > /dev/null || return 1
  gacp "$@"
  popd > /dev/null
}


# ------------------------------------------------------------
# gacp_gittars
# ------------------------------------------------------------
# Runs the standard gacp workflow inside the gittars-ios repository
# (GitLab ecloaiza/gittars-ios, project id 16). Also called by the
# Claude Code auto-commit hook (settings.json).
#
# Usage:
#   gacp_gittars "Commit message"
# ------------------------------------------------------------
gacp_gittars() {
  pushd $HOME/devops/projects/ios/gittars > /dev/null || return 1
  # Every push bumps the build number (CURRENT_PROJECT_VERSION, both configs) in the
  # committed project, so each TestFlight upload is a new build and the pipeline
  # archives exactly what the repo says. Only when there is something to commit.
  if [ -n "$(git status --porcelain)" ]; then
    local PBX="GitTars.xcodeproj/project.pbxproj" CUR NEXT
    CUR=$(grep -m1 -oE 'CURRENT_PROJECT_VERSION = [0-9]+' "$PBX" | grep -oE '[0-9]+$')
    NEXT=$(( ${CUR:-0} + 1 ))
    sed -i -E "s/CURRENT_PROJECT_VERSION = [0-9]+;/CURRENT_PROJECT_VERSION = $NEXT;/g" "$PBX"
    echo "--> Build number: ${CUR:-0} -> $NEXT"
  fi
  gacp "$@"
  popd > /dev/null
}


# ------------------------------------------------------------
# gacp_proxmoxtars
# ------------------------------------------------------------
# gacp workflow inside the proxmoxtars iOS repo (GitLab only: ecloaiza/proxmoxtars-ios).
# Bumps the committed build number before every push, exactly like gacp_gittars.
# Also called by the Claude Code auto-commit hook (settings.json).
#
# Usage:
#   gacp_proxmoxtars "Commit message"
# ------------------------------------------------------------
gacp_proxmoxtars() {
  pushd $HOME/devops/projects/ios/proxmoxtars > /dev/null || return 1
  if [ -n "$(git status --porcelain)" ]; then
    local PBX="ProxmoxTars.xcodeproj/project.pbxproj" CUR NEXT
    CUR=$(grep -m1 -oE 'CURRENT_PROJECT_VERSION = [0-9]+' "$PBX" | grep -oE '[0-9]+$')
    NEXT=$(( ${CUR:-0} + 1 ))
    sed -i -E "s/CURRENT_PROJECT_VERSION = [0-9]+;/CURRENT_PROJECT_VERSION = $NEXT;/g" "$PBX"
    echo "--> Build number: ${CUR:-0} -> $NEXT"
  fi
  gacp "$@"
  popd > /dev/null
}


# ------------------------------------------------------------
# gacp_checkmktars
# ------------------------------------------------------------
# gacp workflow inside the checkmktars iOS repo (GitLab only: ecloaiza/checkmktars-ios).
# Bumps the committed build number before every push, exactly like gacp_proxmoxtars.
# Also called by the Claude Code auto-commit hook (settings.json).
#
# Usage:
#   gacp_checkmktars "Commit message"
# ------------------------------------------------------------
gacp_checkmktars() {
  pushd $HOME/devops/projects/ios/checkmktars > /dev/null || return 1
  if [ -n "$(git status --porcelain)" ]; then
    local PBX="CheckmkTars.xcodeproj/project.pbxproj" CUR NEXT
    CUR=$(grep -m1 -oE 'CURRENT_PROJECT_VERSION = [0-9]+' "$PBX" | grep -oE '[0-9]+$')
    NEXT=$(( ${CUR:-0} + 1 ))
    sed -i -E "s/CURRENT_PROJECT_VERSION = [0-9]+;/CURRENT_PROJECT_VERSION = $NEXT;/g" "$PBX"
    echo "--> Build number: ${CUR:-0} -> $NEXT"
  fi
  gacp "$@"
  popd > /dev/null
}

# ------------------------------------------------------------
# gacp_rsstars
# ------------------------------------------------------------
# gacp workflow inside the RSSTars iOS repo (GitLab only: ecloaiza/rsstars-ios).
# Bumps the committed build number before every push, exactly like gacp_checkmktars.
# Also called by the Claude Code auto-commit hook (settings.json).
#
# Usage:
#   gacp_rsstars "Commit message"
# ------------------------------------------------------------
gacp_rsstars() {
  pushd $HOME/devops/projects/ios/rsstars > /dev/null || return 1
  if [ -n "$(git status --porcelain)" ]; then
    local PBX="RSSTars.xcodeproj/project.pbxproj" CUR NEXT
    CUR=$(grep -m1 -oE 'CURRENT_PROJECT_VERSION = [0-9]+' "$PBX" | grep -oE '[0-9]+$')
    NEXT=$(( ${CUR:-0} + 1 ))
    sed -i -E "s/CURRENT_PROJECT_VERSION = [0-9]+;/CURRENT_PROJECT_VERSION = $NEXT;/g" "$PBX"
    echo "--> Build number: ${CUR:-0} -> $NEXT"
  fi
  gacp "$@"
  popd > /dev/null
}

# ------------------------------------------------------------
# gacp_openldap
# ------------------------------------------------------------
# gacp workflow inside the LDAPTars iOS repo (GitLab only: ecloaiza/openldap-ios).
# Bumps the committed build number before every push, exactly like gacp_checkmktars.
# Also called by the Claude Code auto-commit hook (settings.json).
#
# Usage:
#   gacp_openldap "Commit message"
# ------------------------------------------------------------
gacp_openldap() {
  pushd $HOME/devops/projects/ios/openldap > /dev/null || return 1
  if [ -n "$(git status --porcelain)" ]; then
    local PBX="LDAPTars.xcodeproj/project.pbxproj" CUR NEXT
    CUR=$(grep -m1 -oE 'CURRENT_PROJECT_VERSION = [0-9]+' "$PBX" | grep -oE '[0-9]+$')
    NEXT=$(( ${CUR:-0} + 1 ))
    sed -i -E "s/CURRENT_PROJECT_VERSION = [0-9]+;/CURRENT_PROJECT_VERSION = $NEXT;/g" "$PBX"
    echo "--> Build number: ${CUR:-0} -> $NEXT"
  fi
  gacp "$@"
  popd > /dev/null
}


# ------------------------------------------------------------
# gacp_ntfytars
# ------------------------------------------------------------
# gacp workflow inside the NtfyTars iOS repo (GitLab only: ecloaiza/ntfytars-ios, project id 24).
# No build-number bump here: CI uses $CI_PIPELINE_IID minus the committed build-base (like
# gacp_sshtars). Also called by the Claude Code auto-commit hook (settings.json).
#
# Usage:
#   gacp_ntfytars "Commit message"
# ------------------------------------------------------------
gacp_ntfytars() {
  pushd $HOME/devops/projects/ios/ntfytars > /dev/null || return 1
  gacp "$@"
  local RC=$?
  popd > /dev/null
  return $RC
}

# ------------------------------------------------------------
# gacp_hermes_config
# ------------------------------------------------------------
# gacp workflow inside the PRIVATE hermes-config repo (GitLab only:
# ecloaiza/hermes-config). It holds Hermes' personal files (SOUL.md, config.yaml,
# custom skills), so two guards run before anything is committed:
#   1. the repo must have no github.com remote (it must never go public);
#   2. every changed file is scanned for secret-looking content
#      (scripts/secret-scan.sh, the same pattern list as snapshot-hermes.sh).
# Also called by the Claude Code auto-commit hook (settings.json).
#
# Usage:
#   gacp_hermes_config "Commit message"
# ------------------------------------------------------------
gacp_hermes_config() {
  local DIR="$HOME/devops/projects/hermes-config" CHANGED RC
  pushd "$DIR" > /dev/null || return 1
  if git remote -v 2>/dev/null | grep -qi 'github\.com'; then
    echo "REFUSED: hermes-config has a github.com remote; it must stay private (GitLab only)."
    popd > /dev/null; return 1
  fi
  # The scanner holds the patterns themselves, so it is the one file not scanned.
  CHANGED="$(git ls-files --modified --others --exclude-standard | grep -v '^scripts/secret-scan\.sh$')"
  if [ -n "$CHANGED" ] && ! echo "$CHANGED" | xargs -d '\n' "$DIR/scripts/secret-scan.sh"; then
    echo "REFUSED: secret-looking content in the changed files above; nothing was committed."
    popd > /dev/null; return 1
  fi
  gacp "$@"
  RC=$?
  popd > /dev/null
  return $RC
}


# ------------------------------------------------------------
# Hermes config: what is in git vs. what runs on endurance
# ------------------------------------------------------------
# hermes-config/hermes/{config.yaml,SOUL.md} are the files Hermes reads from its data folder on endurance.
# The repo marker  .deployed-sha256  records the checksums of those two files at the last moment the repo
# and endurance were known to be identical (after a snapshot or a deploy). Comparing three checksums
# (repo now, endurance now, marker) tells which side changed, so a snapshot never overwrites edits made
# in the repo, and a deploy never overwrites a change Hermes made on endurance.
_hermes_cfg_dir() { echo "$HOME/devops/projects/hermes-config"; }
_hermes_cfg_remote_dir="devops/docker/hermes/data"
_hermes_cfg_hash_local()  { ( cd "$(_hermes_cfg_dir)/hermes" && sha256sum config.yaml SOUL.md | awk '{print $1}' | paste -sd' ' ); }
_hermes_cfg_hash_remote() { ssh -o BatchMode=yes endurance "cd $_hermes_cfg_remote_dir && sha256sum config.yaml SOUL.md" | awk '{print $1}' | paste -sd' '; }
_hermes_cfg_marker()      { cat "$(_hermes_cfg_dir)/.deployed-sha256" 2>/dev/null; }


# ------------------------------------------------------------
# hermes_config_snapshot
# ------------------------------------------------------------
# Copy Hermes' own files from endurance into hermes-config (scripts/snapshot-hermes.sh,
# read-only on endurance) and commit + push when anything changed. Run daily by the
# user timer hermes-config-snapshot.timer; safe to run by hand.
# Skips (and says so) when the repo holds config.yaml/SOUL.md edits that were not deployed yet,
# because the snapshot would overwrite them with endurance's older copy.
# ------------------------------------------------------------
hermes_config_snapshot() {
  local DIR; DIR="$(_hermes_cfg_dir)"
  local L R M
  L="$(_hermes_cfg_hash_local)"; R="$(_hermes_cfg_hash_remote)"; M="$(_hermes_cfg_marker)"
  if [ -z "$R" ]; then echo "hermes-config: cannot read endurance, snapshot skipped"; logger -t hermes-config-snapshot "endurance unreadable, skipped"; return 1; fi
  if [ -n "$M" ] && [ "$L" != "$R" ] && [ "$L" != "$M" ]; then
    if [ "$R" = "$M" ]; then
      echo "hermes-config: the repo has config.yaml/SOUL.md edits not deployed yet - snapshot SKIPPED (deploy first: hermes_config_deploy)"
      logger -t hermes-config-snapshot "skipped: undeployed repo edits"; return 0
    fi
    echo "hermes-config: CONFLICT - repo and endurance both changed since the last sync; snapshot SKIPPED, resolve by hand"
    logger -t hermes-config-snapshot "CONFLICT: both sides changed, skipped"; return 1
  fi
  "$DIR/scripts/snapshot-hermes.sh" || { logger -t hermes-config-snapshot "snapshot FAILED"; return 1; }
  _hermes_cfg_hash_local > "$DIR/.deployed-sha256"
  if [ -z "$(git -C "$DIR" status --porcelain)" ]; then
    echo "hermes-config: no changes"
    logger -t hermes-config-snapshot "no changes"
    return 0
  fi
  gacp_hermes_config "hermes-config: snapshot $(date '+%Y-%m-%d %H:%M')" \
    && logger -t hermes-config-snapshot "committed and pushed" \
    || { logger -t hermes-config-snapshot "commit/push FAILED"; return 1; }
}


# ------------------------------------------------------------
# hermes_config_deploy
# ------------------------------------------------------------
# Put the repo's hermes/config.yaml and hermes/SOUL.md onto endurance (the repo is the source of truth).
#
#   hermes_config_deploy            PLAN: show the diff, change nothing
#   hermes_config_deploy --apply    APPLY: back up the files on endurance, copy, check, record the marker
#
# Safety: refuses when the repo has uncommitted or unpushed changes (what runs must be in git), when
# config.yaml does not parse, or when endurance changed since the last sync (run hermes_config_snapshot
# first so Hermes' own change is kept in git). The copy is atomic (temp file + rename). Hermes is NOT
# restarted: config.yaml and SOUL.md are read when a session or the gateway starts, so a new
# `hermescli` session picks them up and Discord/Open WebUI need `docker restart hermes` (a short
# interruption). The Claude Code hook never calls this function.
# ------------------------------------------------------------
hermes_config_deploy() {
  local DIR; DIR="$(_hermes_cfg_dir)"
  local MODE="${1:-plan}" L R M TS F
  case "$MODE" in plan|--apply) ;; *) echo "usage: hermes_config_deploy [--apply]"; return 2;; esac
  [ -z "$(git -C "$DIR" status --porcelain)" ] || { echo "REFUSED: hermes-config has uncommitted changes (commit them first: gacp_hermes_config)"; return 1; }
  git -C "$DIR" fetch -q origin 2>/dev/null
  [ "$(git -C "$DIR" rev-parse HEAD)" = "$(git -C "$DIR" rev-parse origin/main)" ] || { echo "REFUSED: hermes-config is not in sync with GitLab (unpushed or unpulled commits)"; return 1; }
  python3 -c "import yaml,sys; yaml.safe_load(open(sys.argv[1]))" "$DIR/hermes/config.yaml" 2>/dev/null \
    || { echo "REFUSED: hermes/config.yaml does not parse as YAML"; return 1; }
  L="$(_hermes_cfg_hash_local)"; R="$(_hermes_cfg_hash_remote)"; M="$(_hermes_cfg_marker)"
  [ -n "$R" ] || { echo "REFUSED: cannot read endurance"; return 1; }
  if [ "$L" = "$R" ]; then echo "hermes_config_deploy: endurance already matches the repo, nothing to do"; return 0; fi
  if [ "$R" != "$M" ]; then
    echo "REFUSED: endurance's config.yaml/SOUL.md changed since the last sync (Hermes or a hand edit)."
    echo "         Run hermes_config_snapshot first so that change is saved in git, then redo your edit on top of it."
    return 1
  fi
  for F in config.yaml SOUL.md; do
    echo "=== $F (- on endurance now, + in the repo)"
    diff -u --label "endurance:$F" --label "repo:$F" <(ssh -o BatchMode=yes endurance "cat $_hermes_cfg_remote_dir/$F") "$DIR/hermes/$F" || true
  done
  if [ "$MODE" = "plan" ]; then echo; echo "PLAN ONLY - nothing was written. Re-run with --apply."; return 0; fi

  TS="$(date +%Y%m%d-%H%M%S)"
  ssh -o BatchMode=yes endurance "mkdir -p $_hermes_cfg_remote_dir/.config-backups/$TS && cp -p $_hermes_cfg_remote_dir/config.yaml $_hermes_cfg_remote_dir/SOUL.md $_hermes_cfg_remote_dir/.config-backups/$TS/" \
    || { echo "FAILED: could not back up on endurance; nothing changed"; return 1; }
  for F in config.yaml SOUL.md; do
    scp -q "$DIR/hermes/$F" "endurance:$_hermes_cfg_remote_dir/.$F.new" \
      && ssh -o BatchMode=yes endurance "chmod --reference=$_hermes_cfg_remote_dir/$F $_hermes_cfg_remote_dir/.$F.new && mv $_hermes_cfg_remote_dir/.$F.new $_hermes_cfg_remote_dir/$F" \
      || { echo "FAILED copying $F; restore with: ssh endurance 'cp -p $_hermes_cfg_remote_dir/.config-backups/$TS/* $_hermes_cfg_remote_dir/'"; return 1; }
  done
  # Parse with Hermes' own loader (hermes_yaml, ruamel-based): the image has no PyYAML since 2026-10 (found 2026-10-28)
  if ! ssh -o BatchMode=yes endurance "docker exec -u hermes hermes /opt/hermes/.venv/bin/python -c 'from hermes_yaml import safe_load;safe_load(open(\"/opt/data/config.yaml\").read())'"; then
    ssh -o BatchMode=yes endurance "cp -p $_hermes_cfg_remote_dir/.config-backups/$TS/* $_hermes_cfg_remote_dir/"
    echo "FAILED: config.yaml did not parse on endurance - the backup was put back"; return 1
  fi
  _hermes_cfg_hash_remote > "$DIR/.deployed-sha256"
  logger -t hermes-config-deploy "deployed config.yaml+SOUL.md to endurance (repo $(git -C "$DIR" rev-parse --short HEAD)), backup $TS"
  gacp_hermes_config "hermes-config: deployed to endurance $(date '+%Y-%m-%d %H:%M')" >/dev/null
  echo "DEPLOYED. Backup on endurance: $_hermes_cfg_remote_dir/.config-backups/$TS"
  echo "New 'hermescli' sessions use it now. For Discord and Open WebUI:  ssh endurance 'docker restart hermes'  (a short interruption)."
  echo "Roll back:  ssh endurance 'cp -p $_hermes_cfg_remote_dir/.config-backups/$TS/* $_hermes_cfg_remote_dir/'  then restart."
}


# ------------------------------------------------------------
# gacp_dotfiles
# ------------------------------------------------------------
# Runs the gacp workflow inside the linux_dotfiles repository.
# Optionally supports creating and pushing an annotated Git tag.
#
# Usage:
#   gacp_dotfiles "Commit message"
#   gacp_dotfiles --tag v1.0.1 "Commit message"
#
# Tagging is explicit and optional.
# ------------------------------------------------------------
gacp_dotfiles() {
  local TAG=""
  local MESSAGE=""

  if [ "$1" = "--tag" ]; then
    TAG="$2"
    MESSAGE="$3"
  else
    MESSAGE="$1"
  fi

  if [ -z "$MESSAGE" ]; then
    echo "Error: Commit message is required."
    return 1
  fi

  if ! pushd $HOME/devops/github/linux_dotfiles > /dev/null; then
    echo "Error: dotfiles repo path not found."
    return 1
  fi

  gacp "$MESSAGE" || {
    popd > /dev/null
    return 1
  }

  _sync_repo_to_remotes "$HOME/devops/github/linux_dotfiles"

  if [ -n "$TAG" ]; then
    echo "--> Creating annotated tag: $TAG"
    git tag -a "$TAG" -m "$MESSAGE" || {
      popd > /dev/null
      return 1
    }

    echo "--> Pushing tag: $TAG"
    git push origin "$TAG" || {
      popd > /dev/null
      return 1
    }

    echo "SUCCESS: Tag '$TAG' created and pushed."
  fi

  popd > /dev/null
}


# ------------------------------------------------------------
# gcpp
# ------------------------------------------------------------
# Safe Git workflow:
#   1. Commit local changes
#   2. Pull remote changes
#   3. Push merged result
#
# Usage:
#   gcpp "Commit message"
# ------------------------------------------------------------
gcpp() {
    if [ -z "$1" ]; then
        echo "Error: Commit message required."
        return 1
    fi

    local MESSAGE="$1"

    git add . || return 1
    git commit -m "$MESSAGE" || return 1
    git pull || return 1
    git push -u origin main || return 1

    echo "SUCCESS: Commit, pull, and push complete."
}


# ------------------------------------------------------------
# replacerepo
# ------------------------------------------------------------
# Discards all local changes and untracked files, then pulls
# the latest from remote. Use when you want a clean repo state
# that matches the remote exactly.
#
# Usage:
#   replacerepo
# ------------------------------------------------------------
replacerepo() {
    echo "--> Running: git checkout -- ."
    git checkout -- . || return 1

    echo "--> Running: git clean -fd"
    git clean -fd || return 1

    echo "--> Running: git pull"
    git pull || return 1

    echo "SUCCESS: Repo reset to latest remote state."
}


# ------------------------------------------------------------
# sshk
# ------------------------------------------------------------
# SSH helper that optionally runs a pre-command and then
# opens a kitty +kitten ssh session.
#
# Usage:
#   sshk <username> <host> [pre_command]
# ------------------------------------------------------------
sshk() {
    if [ "$#" -lt 2 ]; then
        echo "Usage: sshk <username> <host> [pre_command]"
        return 1
    fi

    local USERNAME="$1"
    local HOST="$2"
    local PRE_COMMAND="$3"

    if [ -n "$PRE_COMMAND" ]; then
        eval "$PRE_COMMAND" || return 1
    fi

    kitty +kitten ssh "${USERNAME}@${HOST}"
}


# ------------------------------------------------------------
# gpull_dotfiles
# ------------------------------------------------------------
# Pulls the latest changes in the linux_dotfiles repository
# while preserving the caller’s current directory.
#
# Usage:
#   gpull_dotfiles
# ------------------------------------------------------------
gpull_dotfiles() {
  pushd $HOME/devops/github/linux_dotfiles > /dev/null || return 1
  gpull
  popd > /dev/null
}


# ------------------------------------------------------------
# gpull_adastra
# ------------------------------------------------------------
# Pulls the latest changes in the adastra repository
# while preserving the caller's current directory,
# then syncs markdown to Obsidian via syncn.
#
# Usage:
#   gpull_adastra
# ------------------------------------------------------------
gpull_adastra() {
  pushd $HOME/devops/github/adastra > /dev/null || return 1
  gpull
  popd > /dev/null
  syncn
}


# ------------------------------------------------------------
# sshe
# ------------------------------------------------------------
# SSH helper that always connects as user 'ecloaiza'.
# Optionally runs a pre-command before connecting.
#
# Usage:
#   sshe <host> [pre_command]
# ------------------------------------------------------------
sshe() {
    if [ "$#" -lt 1 ]; then
        echo "Usage: sshe <host> [pre_command]"
        return 1
    fi

    local HOST="$1"
    local PRE_COMMAND="$2"

    if [ -n "$PRE_COMMAND" ]; then
        eval "$PRE_COMMAND" || return 1
    fi

    kitty +kitten ssh "ecloaiza@${HOST}"
}


# ------------------------------------------------------------
# gpull_tutorials
# ------------------------------------------------------------
# Pulls the latest changes in the tutorials repository
# while preserving the caller’s current directory.
#
# Usage:
#   gpull_tutorials
# ------------------------------------------------------------
gpull_tutorials() {
  pushd $HOME/devops/github/tutorials > /dev/null || return 1
  gpull
  popd > /dev/null
}

# ------------------------------------------------------------
# gacp_tutorials_wcopy
# ------------------------------------------------------------
# Copies a docker project from devops/docker into the tutorials
# repo, pushes it, and optionally triggers a GitLab deploy.
#
# Usage:
#   gacp_tutorials_wcopy <project> "Commit message" [host]
#
#   host: hailmary | rocky | endurance | nursfly-srv   (omit to push only)
#   rocky: dev deploy (deploy:rocky, added 2026-10-26); per-host differences go in docker-compose.rocky.yml.
#   hailmary: the usual prod deploy.
#   endurance: since 2026-10-05, only for hermes, honcho, open-webui, restic (2026-10-09) and house-call (2027-01-01). Plays the
#   deploy:endurance job (runner "endurance-shell" on endurance; see
#   tutorials/scripts/deploy-endurance.sh). Typing "endurance" is the approval.
#   nursfly-srv: mom's site VM (2026-12-05), only socket-proxy and authelia. Plays deploy:nursfly-srv (runner
#   "nursfly-srv-shell" on nursfly-srv; see tutorials/scripts/deploy-nursfly-srv.sh).
#   ranger0/docker-prod-1/ranger1 are retired (Project Exodus, 2026-07).
#
# Examples:
#   gacp_tutorials_wcopy restic "update config"
#   gacp_tutorials_wcopy restic "update config" hailmary
#   gacp_tutorials_wcopy open-webui "change title settings" endurance
# ------------------------------------------------------------
gacp_tutorials_wcopy() {
  local PROJECT_NAME="$1"
  local COMMIT_MSG="$2"
  local DEPLOY_HOST="${3:-}"

  if [[ -z "${PROJECT_NAME}" ]]; then
    echo "ERROR: Project name is required"
    return 1
  fi

  local SRC_PATH="$HOME/devops/docker/${PROJECT_NAME}"
  local TUTORIALS_ROOT="$HOME/devops/github/tutorials"
  local DEST_PATH="${TUTORIALS_ROOT}/docker-compose/${PROJECT_NAME}"

  if [[ ! -d "${SRC_PATH}" ]]; then
    echo "ERROR: Source project does not exist: ${SRC_PATH}"
    return 1
  fi

  # traefik is never copied or deployed through git (the hosts differ: per-host allowlists,
  # hailmary's extra mail ports). Its real configs are snapshotted instead.
  if [[ "${PROJECT_NAME}" == "traefik" ]]; then
    echo "ERROR: traefik is not deployed from git. Save a read-only snapshot instead: ~/devops/github/tutorials/scripts/snapshot-traefik.sh (see infra-snapshots/traefik/README.md)"
    return 1
  fi

  # endurance accepts only these projects (same list as scripts/deploy-endurance.sh);
  # refuse BEFORE pushing anything.
  if [[ "${DEPLOY_HOST}" == "endurance" ]]; then
    case " hermes honcho open-webui restic house-call " in
      *" ${PROJECT_NAME} "*) ;;
      *) echo "ERROR: '${PROJECT_NAME}' cannot be deployed to endurance (allowed: hermes honcho open-webui restic house-call)"; return 1 ;;
    esac
  fi

  # nursfly-srv accepts only these projects (same list as scripts/deploy-nursfly-srv.sh); refuse BEFORE pushing.
  if [[ "${DEPLOY_HOST}" == "nursfly-srv" ]]; then
    case " socket-proxy authelia " in
      *" ${PROJECT_NAME} "*) ;;
      *) echo "ERROR: '${PROJECT_NAME}' cannot be deployed to nursfly-srv (allowed: socket-proxy authelia)"; return 1 ;;
    esac
  fi

  echo "Copying filtered files (.yml, .py, .sh, .md) to destination..."

  mkdir -p "${DEST_PATH}"

  rsync -am \
    --exclude="logs/" \
    --exclude=".env" \
    --exclude="backup/" \
    --exclude="*.conf" \
    --exclude="docker-compose.override.yml" \
    --exclude="certs/" \
    --exclude="acme.json" \
    --exclude="dashboard.yaml" \
    --exclude="secrets/" \
    --exclude="*.htpasswd" \
    --exclude="data/" \
    --exclude="*_data/" \
    --exclude=".credentials*" \
    --exclude=".claude.json" \
    --include="*/" \
    --include="Dockerfile" \
    --include=".gitignore" \
    --include="*.yml" \
    --include="*.yaml" \
    --include="*.py" \
    --include="*.sh" \
    --include="*.[mM][dD]" \
    --include="*.json" \
    --include="*.example" \
    --include="honcho.env" \
    --include="*.png" \
    --include="*.txt" \
    --exclude="*" \
    "${SRC_PATH}/" \
    "${DEST_PATH}/"

  pushd "${TUTORIALS_ROOT}" > /dev/null || return 1
  gacp "${COMMIT_MSG}"
  local PUSH_STATUS=$?
  local PUSHED_SHA
  PUSHED_SHA=$(git rev-parse HEAD)
  popd > /dev/null

  if [[ $PUSH_STATUS -ne 0 ]]; then
    return $PUSH_STATUS
  fi

  if [[ -n "${DEPLOY_HOST}" ]]; then
    _gitlab_deploy_tutorials "${PROJECT_NAME}" "${DEPLOY_HOST}" "${PUSHED_SHA}"
  fi
}

# ------------------------------------------------------------
# _gitlab_deploy_tutorials  (internal helper)
# ------------------------------------------------------------
# Polls for the GitLab pipeline triggered by a push SHA, then
# plays the deploy job(s) for the requested host(s).
# Requires GITLAB_URL and GITLAB_TOKEN from ~/.secrets/gitlab
# ------------------------------------------------------------
_gitlab_deploy_tutorials() {
  local PROJECT="$1"
  local HOST="$2"
  local SHA="$3"
  local GL_URL="${GITLAB_URL:-https://gitlab.home.elikesbikes.com}"
  local GL_PROJECT="ecloaiza%2Ftutorials"
  declare -F load_gitlab >/dev/null && load_gitlab
  local TOKEN="${GITLAB_TOKEN:-}"

  if [[ -z "${TOKEN}" ]]; then
    echo "ERROR: GITLAB_TOKEN not set — run load_gitlab or set it manually"
    return 1
  fi

  local JOB_NAMES=()
  case "${HOST}" in
    hailmary) JOB_NAMES=("deploy:hailmary") ;;
    rocky)    JOB_NAMES=("deploy:rocky") ;;
    endurance) JOB_NAMES=("deploy:endurance") ;;
    nursfly-srv) JOB_NAMES=("deploy:nursfly-srv") ;;
    all)      JOB_NAMES=("deploy:hailmary") ;;
    *)
      echo "ERROR: Unknown host '${HOST}'. Use hailmary, rocky, endurance or nursfly-srv (ranger0/docker-prod-1/ranger1 retired)"
      return 1
      ;;
  esac

  echo "Waiting for pipeline (SHA ${SHA:0:8})..."
  local PIPELINE_ID=""
  local i
  for i in $(seq 1 15); do
    PIPELINE_ID=$(curl -sf "${GL_URL}/api/v4/projects/${GL_PROJECT}/pipelines?sha=${SHA}" \
      -H "PRIVATE-TOKEN: ${TOKEN}" \
      | python3 -c "import sys,json;d=json.load(sys.stdin);print(d[0]['id'] if d else '')" 2>/dev/null)
    if [[ -n "${PIPELINE_ID}" ]]; then
      echo "Pipeline #${PIPELINE_ID} created"
      break
    fi
    sleep 3
  done

  if [[ -z "${PIPELINE_ID}" ]]; then
    echo "ERROR: No pipeline appeared after 45s for SHA ${SHA}"
    return 1
  fi

  for JOB_NAME in "${JOB_NAMES[@]}"; do
    local JOB_ID=""
    for i in $(seq 1 8); do
      JOB_ID=$(curl -sf "${GL_URL}/api/v4/projects/${GL_PROJECT}/pipelines/${PIPELINE_ID}/jobs" \
        -H "PRIVATE-TOKEN: ${TOKEN}" \
        | python3 -c "
import sys,json
jobs=json.load(sys.stdin)
match=[x for x in jobs if x['name']=='${JOB_NAME}']
print(match[0]['id'] if match else '')
" 2>/dev/null)
      [[ -n "${JOB_ID}" ]] && break
      sleep 3
    done

    if [[ -z "${JOB_ID}" ]]; then
      echo "ERROR: Job '${JOB_NAME}' not found in pipeline #${PIPELINE_ID}"
      continue
    fi

    # Trigger the job. A manual deploy job reports status 'manual' from
    # the moment the pipeline is created — even while earlier stages are
    # still running — so the status field can't tell us when it's ready.
    # Playing too early returns 400 "Unplayable Job". So we just retry
    # /play until it succeeds (or an earlier stage fails the job).
    local PLAY_RESULT="" PLAYED=0
    for i in $(seq 1 20); do
      # Stop early if an earlier stage failed and skipped this job.
      local JOB_STATUS
      JOB_STATUS=$(curl -sf "${GL_URL}/api/v4/projects/${GL_PROJECT}/jobs/${JOB_ID}" \
        -H "PRIVATE-TOKEN: ${TOKEN}" \
        | python3 -c "import sys,json;print(json.load(sys.stdin).get('status',''))" 2>/dev/null)
      case "${JOB_STATUS}" in
        failed|canceled|skipped)
          echo "ERROR: ${JOB_NAME} not playable (status: ${JOB_STATUS}) — an earlier stage likely failed"
          break ;;
        pending|running|success)
          PLAYED=1; break ;;
      esac

      PLAY_RESULT=$(curl -s -X POST "${GL_URL}/api/v4/projects/${GL_PROJECT}/jobs/${JOB_ID}/play" \
        -H "PRIVATE-TOKEN: ${TOKEN}" \
        | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('status') or d.get('message') or '')" 2>/dev/null)
      case "${PLAY_RESULT}" in
        pending|running|created)
          PLAYED=1; break ;;
      esac
      sleep 3
    done

    if [[ "${PLAYED}" -eq 1 ]]; then
      echo "Triggered ${JOB_NAME} (job #${JOB_ID})"
      echo "  ${GL_URL}/ecloaiza/tutorials/-/jobs/${JOB_ID}"
    else
      echo "ERROR: Failed to trigger ${JOB_NAME} (job #${JOB_ID}) — last result: ${PLAY_RESULT:-${JOB_STATUS:-unknown}}"
      echo "  ${GL_URL}/ecloaiza/tutorials/-/jobs/${JOB_ID}"
    fi
  done
}

# ------------------------------------------------------------
# gpull_tutorials_wcopy
# ------------------------------------------------------------
# Pulls latest changes in the tutorials repo and copies a
# docker-compose project back into the devops/docker workspace.
#
# Source:
#   tutorials/docker-compose/<project>
#
# Destination:
#   $HOME/devops/docker/<project>
#
# Usage:
#   gpull_tutorials_wcopy <project>
# ------------------------------------------------------------
gpull_tutorials_wcopy() {
  local PROJECT_NAME="$1"

  if [[ -z "${PROJECT_NAME}" ]]; then
    echo "ERROR: Project name is required"
    return 1
  fi

  local TUTORIALS_ROOT="$HOME/devops/github/tutorials"
  local SRC_PATH="${TUTORIALS_ROOT}/docker-compose/${PROJECT_NAME}"
  local DEST_PATH="$HOME/devops/docker/${PROJECT_NAME}"

  if [[ ! -d "${SRC_PATH}" ]]; then
    echo "ERROR: Source project does not exist: ${SRC_PATH}"
    return 1
  fi

  pushd "${TUTORIALS_ROOT}" > /dev/null || return 1
  # Assuming gpull is a defined alias or function in your environment
  gpull 
  popd > /dev/null

  echo "Copying filtered files (.yml, .py, .sh):"
  echo "  Source      : ${SRC_PATH}"
  echo "  Destination : ${DEST_PATH}"

  mkdir -p "${DEST_PATH}"

  # -a: archive mode
  # -m: prune empty directories (doesn't copy folders that end up empty)
  # include "*/" allows rsync to recurse into subdirectories
  rsync -am \
    --include="*/" \
    --include="*.yml" \
    --include="*.py" \
    --include="*.sh" \
    --include="*.[mM][dD]" \
    --exclude="*" \
    "${SRC_PATH}/" \
    "${DEST_PATH}/"
}

# ------------------------------------------------------------
# gacp_homelab
# ------------------------------------------------------------
# Runs the gacp workflow inside the homelab repository.
# Optionally supports creating and pushing an annotated Git tag.
#
# Usage:
#   gacp_homelab "Commit message"
#   gacp_homelab --tag v1.0.1 "Commit message"
# ------------------------------------------------------------
gacp_homelab() {
    local TAG=""
    local MESSAGE=""

    # Argument handling for optional tagging
    if [ "$1" = "--tag" ]; then
        TAG="$2"
        MESSAGE="$3"
    else
        MESSAGE="$1"
    fi

    # Validation: Ensure a message is provided
    if [ -z "$MESSAGE" ]; then
        echo "Error: Commit message is required."
        return 1
    fi

    # Navigate to the homelab directory
    if ! pushd $HOME/devops/github/homelab > /dev/null; then
        echo "Error: homelab repo path not found."
        return 1
    fi

    # Execute the core gacp workflow
    gacp "$MESSAGE" || {
        popd > /dev/null
        return 1
    }

    # Handle optional tagging logic
    if [ -n "$TAG" ]; then
        echo "--> Creating annotated tag: $TAG"
        git tag -a "$TAG" -m "$MESSAGE" && git push origin "$TAG" || {
            popd > /dev/null
            return 1
        }
    fi

    # Return to the original directory
    popd > /dev/null
}
clone_tutorials() {
    local base_dir="$HOME/devops/github"
    local tutorials_dir="$base_dir/tutorials"

    # Check if tutorials directory exists and delete it
    if [ -d "$tutorials_dir" ]; then
        echo "Tutorials directory exists. Deleting $tutorials_dir..."
        rm -rf "$tutorials_dir"
    else
        echo "Tutorials directory doesn't exist."
    fi

    # Create base directory if it doesn't exist
    if [ ! -d "$base_dir" ]; then
        echo "Creating $base_dir..."
        mkdir -p "$base_dir"
    fi

    # Change to the base directory
    cd "$base_dir" || return 1

    # Clone the repository
    echo "Cloning repository..."
    git clone https://github.com/elikesbikes/tutorials.git
}



echo "Git helper functions loaded (gacp, gcap, gcpp, dotfiles, tutorials, ssh)."


# ------------------------------------------------------------
# gacp_elikesbikes
# ------------------------------------------------------------
# Runs the standard gacp workflow inside the elikesbikes.com website repo
# (~/devops/projects/elikesbikes.com). 'origin' has two push URLs, so one
# push lands on both github.com/elikesbikes/elikesbikes.com (primary,
# Cloudflare deploys from it) and gitlab.home.elikesbikes.com/ecloaiza/
# elikesbikes.com (secondary, local copy). Added 2026-10-25.
#
# Usage:
#   gacp_elikesbikes "Commit message"
# ------------------------------------------------------------
gacp_elikesbikes() {
  pushd $HOME/devops/projects/elikesbikes.com > /dev/null || return 1
  gacp "$@"
  popd > /dev/null
}


# ------------------------------------------------------------
# Claude / Codex / Hermes launchers (moved from aliases.sh in v1.7.0)
# ------------------------------------------------------------
# Hosts that keep no Claude login on disk (murph sandbox) link ~/.local/bin/claude-proton, which loads this
# host's CLAUDE_CODE_OAUTH_TOKEN from Proton Pass and then runs the real claude. Elsewhere: plain claude.
claude() { if [[ -x "$HOME/.local/bin/claude-proton" ]]; then "$HOME/.local/bin/claude-proton" "$@"; else command claude "$@"; fi; }
# Fresh sessions get an explicit --session-id so tmux-resurrect can resume each pane's own conversation.
# With arguments (e.g. --resume, --continue) run plain claude; those already pin a session.
cc() { if (($#)); then claude "$@"; else claude --session-id "$(uuidgen)"; fi; }
claudepower() {
  # Usage: claudepower [session name] [extra claude args...]
  cd "$HOME/devops/ubuntu" || return
  claudepowerlocal "$@"
}
claudepowerlocal() {
  # Same as claudepower, but runs in the current directory.
  # Usage: claudepowerlocal [session name] [extra claude args...]
  local name=()
  if [[ -n "$1" && "$1" != -* ]]; then name=(--name "$1"); shift; fi
  if (($#)); then
    claude --enable-auto-mode --dangerously-skip-permissions "${name[@]}" "$@"
  else
    claude --enable-auto-mode --dangerously-skip-permissions --session-id "$(uuidgen)" "${name[@]}"
  fi
}
codexpower() { cd $HOME/devops/ubuntu && codex --dangerously-bypass-approvals-and-sandbox "$@"; }

# All hosts since 2026-12-11 (tars, rocky, hailmary, murph, endurance, case): ~/.claude/skills is a real
# folder, not a symlink to adastra/AI/skills. Needed on Omarchy hosts, and kept the same everywhere,
# because Omarchy's omarchy-agent-skills-link runs `ln -sfn -t ~/.claude/skills`, and -n refuses a symlinked
# folder ("Not a directory"), which fails the update. This keeps one link per adastra skill in a real folder,
# so editing a skill in adastra is still live; run it after adding or renaming a skill (on every host). Omarchy's own links
# (-> /usr/share/omarchy/default/agents/skills/*) are left to Omarchy. Safe to re-run.
relink_skills() {
  local src="$HOME/devops/github/adastra/AI/skills" dst="$HOME/.claude/skills" entry name link n=0
  [[ -d "$src" ]] || { echo "relink_skills: no $src" >&2; return 1; }
  if [[ -L "$dst" ]]; then
    rm "$dst" && mkdir -p "$dst" && echo "relink_skills: $dst was a symlink, now a folder"
  fi
  mkdir -p "$dst"
  for link in "$dst"/*; do   # drop links to adastra skills that no longer exist
    [[ -L "$link" && "$(readlink "$link")" == "$src/"* && ! -e "$link" ]] && rm "$link" && echo "removed stale ${link##*/}"
  done
  for entry in "$src"/*; do
    name=${entry##*/}
    [[ -L "$entry" && "$(readlink "$entry")" == */default/agents/skills/* ]] && continue   # Omarchy's, not ours
    link="$dst/$name"
    if [[ -e "$link" || -L "$link" ]]; then
      [[ -L "$link" && "$(readlink "$link")" == "$entry" ]] || echo "relink_skills: kept existing $link (not an adastra link)"
      continue
    fi
    ln -s "$entry" "$link" && n=$((n + 1))
  done
  echo "relink_skills: $n new link(s) in $dst"
}

# Hermes CLI on endurance, from any host. Runs as the container's hermes user (never root: root re-owns its credentials).
# Usage: hermescli [hermes args]   e.g. hermescli  |  hermescli chat  |  hermescli --continue
hermescli() {
  # Model shortcuts for this run only (config.yaml default stays Claude): hermescli --codex | --claude [more args]
  case "${1:-}" in
    --codex)  shift; set -- --provider openai-codex -m gpt-6-luna "$@" ;;
    --claude) shift; set -- --provider claude-subscription-directsdk-experimental -m claude-sonnet-5-5 "$@" ;;
  esac
  if [[ "$(hostname -s)" == "endurance" ]]; then docker exec -it -u hermes hermes hermes "$@"
  else
    # printf '%q ' with no arguments prints '' (an empty argument that Hermes rejects as a command), so quote only when there are args
    local args=""; (( $# )) && args="$(printf '%q ' "$@")"
    ssh -t endurance "docker exec -it -u hermes hermes hermes ${args}"
  fi
}


# ------------------------------------------------------------
# upgraderustdesk
# ------------------------------------------------------------
# Downloads the latest RustDesk x86_64 .deb from GitHub and
# installs it with apt (Ubuntu/Debian hosts only).
#
# Usage:
#   upgraderustdesk
# ------------------------------------------------------------
upgraderustdesk() {
    command -v apt >/dev/null || { echo "Error: apt not found; upgraderustdesk is for Ubuntu/Debian hosts."; return 1; }
    local url deb
    url=$(curl -fsSL https://api.github.com/repos/rustdesk/rustdesk/releases/latest | grep -o 'https://[^"]*x86_64\.deb' | head -1)
    [ -n "$url" ] || { echo "Error: could not find the latest RustDesk .deb on GitHub."; return 1; }
    deb=$(mktemp --suffix=.deb) || return 1
    echo "--> Downloading $url"
    wget -q -O "$deb" "$url" || { rm -f "$deb"; return 1; }
    echo "--> Installing with apt"
    sudo apt install -y "$deb"; local rc=$?
    rm -f "$deb"
    return $rc
}
