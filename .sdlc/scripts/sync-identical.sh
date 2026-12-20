#!/usr/bin/env bash
# Is a sync PR exactly the framework release it says it is? (#233)
#
# Usage: .sdlc/scripts/sync-identical.sh [--all] <base> <head>
#   base   the tree the PR merges into (origin/main), head the PR's tree (any tree-ish)
#   --all  also list the files that are identical
#
# Env:
#   SDLC_SOURCE         local path or URL to clone instead of the framework repo (tests)
#   SDLC_REPO           the framework repo, only when base has no .sdlc/version (a first sync)
#   SDLC_IDENTICAL_FW   a checkout of the framework to use instead of cloning it (the sync passes
#                       the one it already has)
#
# It sorts every file the PR changes against the release in head's .sdlc/version:
#   identical to the release (content and executable bit); removed because the release dropped
#   it; an earlier local edit, merged in correctly (base's file, the old release's and the new
#   release's merge to head's); differs; or not part of the release (a Makefile edit, an added
#   workflow). It also reports framework files that are missing, local edits already on base,
#   .sdlc-local/ overrides of files the release changed, and a .sdlc/version or .sdlc/files that
#   doesn't match the release.
#
# Trust: the framework repo is named by base's .sdlc/version, never the PR's, and the file list
# is this script's own copy (.sdlc/sync-paths.txt beside it), so a root a new release adds shows
# as not part of the release. Nothing from the PR is run: it is read as git objects only.
#
# Exit: 0 proven identical, 1 not proven (the first line says why), 2 could not check.
set -euo pipefail
export LC_ALL=C

main() {
  local all=0
  [[ "${1:-}" == --all ]] && { all=1; shift; }
  local base="${1:-}" head="${2:-}"
  if [[ -z "$base" || -z "$head" ]]; then
    echo "usage: sync-identical.sh [--all] <base> <head>" >&2
    return 2
  fi
  local here
  here="$(cd "$(dirname "$0")" && pwd)"
  cd "$(git rev-parse --show-toplevel)"
  local tmp
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' RETURN
  cant() { echo "sync check: could not run: $*"; return 2; }

  # The release: the repo from base's record (never head's), the ref and commit from head's.
  local vfile=".sdlc/version" repo ref sha base_sha="" line
  git cat-file -e "$head:$vfile" 2>/dev/null || { cant "head has no $vfile"; return; }
  git cat-file -e "$base^{tree}" 2>/dev/null || { cant "base '$base' is not a tree"; return; }
  line="$(git show "$head:$vfile" | sed -n 1p)"
  [[ "$line" == *@* ]] || { cant "$vfile has no repo@ref line"; return; }
  ref="${line#*@}"
  sha="$(git show "$head:$vfile" | sed -n 2p)"
  if git cat-file -e "$base:$vfile" 2>/dev/null; then
    line="$(git show "$base:$vfile" | sed -n 1p)"
    repo="${line%%@*}"
    base_sha="$(git show "$base:$vfile" | sed -n 2p)"
  else
    repo="${SDLC_REPO:-stickleprojects/claude-sdlc}"
  fi

  local fw="${SDLC_IDENTICAL_FW:-}"
  if [[ -z "$fw" ]]; then
    fw="$tmp/fw"
    if [[ -n "${SDLC_SOURCE:-}" ]]; then
      git clone --quiet "$SDLC_SOURCE" "$fw" 2>/dev/null || { cant "cannot clone $SDLC_SOURCE"; return; }
    else
      gh repo clone "$repo" "$fw" -- --quiet 2>/dev/null || { cant "cannot clone $repo"; return; }
    fi
  fi
  local fwgit=(git -C "$fw")
  "${fwgit[@]}" -c advice.detachedHead=false checkout --quiet "$ref" 2>/dev/null \
    || { cant "$repo has no $ref"; return; }
  local fw_sha
  fw_sha="$("${fwgit[@]}" rev-parse HEAD)"

  # The manifest, from beside this script. Parsed into path and skip lines.
  local manifest="$here/../sync-paths.txt" kind a1 a2 paths=() skips=()
  [[ -f "$manifest" ]] || { cant "no file list beside this script"; return; }
  while read -r kind a1 a2; do
    case "$kind" in
      path) paths+=("$a1:$a2") ;;
      skip) skips+=("$a1 $a2") ;;
    esac
  done < <(grep -vE '^[[:space:]]*(#|$)' "$manifest")

  head_tree() { git -c core.quotepath=off ls-tree -r --full-tree "$1" | awk -F'\t' '{ split($1, a, " "); print $2 "\t" a[1] "\t" a[3] }' | sort; }
  head_tree "$base" > "$tmp/base.tsv"
  head_tree "$head" > "$tmp/head.tsv"
  "${fwgit[@]}" -c core.quotepath=off ls-tree -r --full-tree HEAD \
    | awk -F'\t' '{ split($1, a, " "); print $2 "\t" a[1] "\t" a[3] }' | sort > "$tmp/fw.tsv"

  is_skipped() {  # <root> <file under it>
    local s
    for s in ${skips[@]+"${skips[@]}"}; do
      [[ "${s%% *}" == "$1" ]] || continue
      [[ "$2" == "${s#* }" || "$2" == "${s#* }"/* ]] && return 0
    done
    return 1
  }
  # What the release installs: "<consumer path> <framework path> <mode> <blob>"
  local pair src dst fpath fmode fblob rel
  : > "$tmp/exp.tsv"
  while IFS=$'\t' read -r fpath fmode fblob; do
    [[ "$fpath" == *__pycache__* ]] && continue
    for pair in "${paths[@]}"; do
      src="${pair%%:*}" dst="${pair#*:}"
      if [[ "$fpath" == "$src" ]]; then
        printf '%s\t%s\t%s\t%s\n' "$dst" "$fpath" "$fmode" "$fblob"
      elif [[ "$fpath" == "$src/"* ]]; then
        rel="${fpath#"$src"/}"
        is_skipped "$src" "$rel" && continue
        printf '%s\t%s\t%s\t%s\n' "$dst/$rel" "$fpath" "$fmode" "$fblob"
      fi
    done
  done < "$tmp/fw.tsv" | sort -u > "$tmp/exp.tsv"
  src_of() {  # <consumer path>: the framework path it comes from
    awk -F'\t' -v p="$1" '$1 == p { print $2; exit }' "$tmp/exp.tsv"
  }
  old_src() {  # <consumer path>: the same, by the manifest alone (for a file the release dropped)
    local p from to
    for p in "${paths[@]}"; do
      from="${p%%:*}" to="${p#*:}"
      [[ "$1" == "$to" ]] && { echo "$from"; return; }
      [[ "$1" == "$to/"* ]] && { echo "$from/${1#"$to/"}"; return; }
    done
    return 0
  }

  # Every path the PR changes: "path bmode bblob hmode hblob", ABSENT where there is none.
  join -t $'\t' -a1 -a2 -e ABSENT -o 0,1.2,1.3,2.2,2.3 "$tmp/base.tsv" "$tmp/head.tsv" \
    | awk -F'\t' '$2 != $4 || $3 != $5' > "$tmp/changed.tsv"

  local identical=() removed=() merged=() differs=() notpart=() missing=() localmain=()
  local overrides=() problems=() notes=() recorded=0
  local p bm bb hm hb fs fm fb
  local base_files=""
  git cat-file -e "$base:.sdlc/files" 2>/dev/null && base_files="$(git show "$base:.sdlc/files")"
  while IFS=$'\t' read -r p bm bb hm hb; do
    if [[ "$p" == .sdlc/version || "$p" == .sdlc/files ]]; then
      recorded=$((recorded + 1))
      continue
    fi
    fs="$(src_of "$p")"
    if [[ "$hm" == ABSENT ]]; then
      [[ -n "$fs" ]] && continue  # the release has it: counted under missing below
      # Gone from the release. It's the release's doing when the sync had installed it and the
      # consumer hadn't changed it; a deletion of something else is a hand edit.
      if grep -qxF -- "$p" <<<"$base_files"; then
        local from
        from="$(old_src "$p")"
        if [[ -n "$base_sha" && -n "$from" ]] && "${fwgit[@]}" cat-file -e "$base_sha:$from" 2>/dev/null \
          && [[ "$("${fwgit[@]}" rev-parse "$base_sha:$from")" != "$bb" ]]; then
          differs+=("$p (deleted, but it had a local edit the sync keeps)")
        else
          removed+=("$p")
        fi
      else
        notpart+=("$p (deleted; the release never installed it)")
      fi
      continue
    fi
    if [[ -z "$fs" ]]; then
      notpart+=("$p")
      continue
    fi
    fm="$(awk -F'\t' -v p="$p" '$1 == p { print $3; exit }' "$tmp/exp.tsv")"
    fb="$(awk -F'\t' -v p="$p" '$1 == p { print $4; exit }' "$tmp/exp.tsv")"
    if [[ "$hm" == "$fm" && "$hb" == "$fb" ]]; then
      identical+=("$p")
      continue
    fi
    # Not the release's file. An earlier local edit that the sync merged in correctly is the
    # result of merging base's file, the old release's and the new release's.
    local ok=0 ob
    if [[ "$bm" != ABSENT && -n "$base_sha" && "$hb" != ABSENT ]] \
      && { [[ "$hm" == "$fm" ]] || [[ "$hm" == "$bm" ]]; } \
      && ob="$("${fwgit[@]}" rev-parse -q --verify "$base_sha:$fs" 2>/dev/null)" && [[ "$ob" != "$bb" ]]; then
      git cat-file blob "$bb" > "$tmp/m.base-file"
      "${fwgit[@]}" cat-file blob "$ob" > "$tmp/m.old"
      "${fwgit[@]}" cat-file blob "$fb" > "$tmp/m.new"
      if git merge-file -p "$tmp/m.base-file" "$tmp/m.old" "$tmp/m.new" > "$tmp/m.out" 2>/dev/null \
        && [[ "$(git hash-object "$tmp/m.out")" == "$hb" ]]; then
        ok=1
      fi
    fi
    if ((ok)); then merged+=("$p"); else differs+=("$p"); fi
  done < "$tmp/changed.tsv"

  # The whole tree against the release: files missing, and local edits that were already on base.
  local changed_paths
  changed_paths="$(cut -f1 "$tmp/changed.tsv")"
  while IFS=$'\t' read -r p fs fm fb; do
    local row
    row="$(awk -F'\t' -v p="$p" '$1 == p { print $2 "\t" $3; exit }' "$tmp/head.tsv")"
    if [[ -z "$row" ]]; then
      missing+=("$p")
    elif ! grep -qxF -- "$p" <<<"$changed_paths" && [[ "$row" != "$fm"$'\t'"$fb" ]]; then
      localmain+=("$p")
    fi
  done < "$tmp/exp.tsv"

  # .sdlc-local/ overrides of files the release changed (hooks and local.mk aren't overrides).
  while IFS=$'\t' read -r p _; do
    [[ "$p" == .sdlc-local/* ]] || continue
    rel="${p#.sdlc-local/}"
    [[ "$rel" != hooks/* && "$rel" != local.mk ]] || continue
    grep -qxF -- ".sdlc/$rel" <<<"$changed_paths" && overrides+=("$p")
  done < "$tmp/head.tsv"

  # The records the sync writes.
  if [[ "$fw_sha" != "$sha" ]]; then
    problems+=(".sdlc/version names ${sha:-no commit} but $ref in $repo is $fw_sha")
  fi
  local head_repo
  head_repo="$(git show "$head:$vfile" | sed -n 1p)"
  head_repo="${head_repo%%@*}"
  [[ "$head_repo" == "$repo" ]] || problems+=(".sdlc/version names the repo $head_repo, not $repo (base's)")
  if git cat-file -e "$head:.sdlc/files" 2>/dev/null; then
    cut -f1 "$tmp/exp.tsv" | sort > "$tmp/files.expected"
    git show "$head:.sdlc/files" | sort > "$tmp/files.head"
    if ! cmp -s "$tmp/files.expected" "$tmp/files.head"; then
      problems+=(".sdlc/files differs from the release's file list ($(comm -3 "$tmp/files.expected" "$tmp/files.head" | wc -l | tr -d ' ') lines)")
    fi
  else
    problems+=(".sdlc/files is missing")
  fi
  [[ "$ref" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || notes+=("$ref is not a release tag, so this proves only that the PR matches that ref")
  if "${fwgit[@]}" cat-file -e "HEAD:.sdlc/sync-paths.txt" 2>/dev/null \
    && ! "${fwgit[@]}" show "HEAD:.sdlc/sync-paths.txt" | cmp -s - "$manifest"; then
    notes+=("the release's file list differs from this checker's: a root it adds shows as not part of the release")
  fi

  local n_problem=$(( ${#differs[@]} + ${#notpart[@]} + ${#missing[@]} + ${#problems[@]} ))
  local total=$(( ${#identical[@]} + ${#removed[@]} + ${#merged[@]} + ${#differs[@]} + ${#notpart[@]} ))
  local why=()
  ((${#differs[@]})) && why+=("${#differs[@]} differ from the release")
  ((${#notpart[@]})) && why+=("${#notpart[@]} not part of the release")
  ((${#missing[@]})) && why+=("${#missing[@]} framework files missing")
  ((${#problems[@]})) && why+=("${#problems[@]} problems with the version records")
  local ok_parts="${#identical[@]} identical"
  ((${#removed[@]})) && ok_parts+=", ${#removed[@]} removed by the release"
  ((${#merged[@]})) && ok_parts+=", ${#merged[@]} earlier local edits merged correctly"
  if ((n_problem == 0)); then
    echo "sync check: identical to $ref ($total changed files: $ok_parts)"
  else
    local joined="" w
    for w in "${why[@]}"; do joined+="${joined:+, }$w"; done
    echo "sync check: NOT proven identical to $ref: $joined"
  fi
  list() {  # <title> <items...>
    local title="$1" i; shift
    (($#)) || return 0
    echo "$title"
    for i in "$@"; do echo "  $i"; done
  }
  list "differ from the release:" ${differs[@]+"${differs[@]}"}
  list "not part of the release (changed by this PR):" ${notpart[@]+"${notpart[@]}"}
  list "framework files missing:" ${missing[@]+"${missing[@]}"}
  list "version records:" ${problems[@]+"${problems[@]}"}
  list "earlier local edits, merged in correctly:" ${merged[@]+"${merged[@]}"}
  list "removed because the release dropped them:" ${removed[@]+"${removed[@]}"}
  list "local edits already on the base branch (the PR does not touch them):" ${localmain[@]+"${localmain[@]}"}
  list "overrides in .sdlc-local/ of files the release changed (check each still fits):" ${overrides[@]+"${overrides[@]}"}
  list "notes:" ${notes[@]+"${notes[@]}"}
  ((all)) && list "identical to the release:" ${identical[@]+"${identical[@]}"}
  ((n_problem == 0))
}

main "$@"; exit $?
