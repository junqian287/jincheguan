#!/usr/bin/env bash
set -euo pipefail

log() {
  printf '[gitflow] %s\n' "$*"
}

die() {
  printf '[gitflow] %s\n' "$*" >&2
  exit 1
}

usage() {
  cat <<'EOF'
Usage:
  ./scripts/gitflow-branch.sh feature <name> [--dry-run]
  ./scripts/gitflow-branch.sh release <version> [--dry-run]
  ./scripts/gitflow-branch.sh hotfix <name> [--dry-run]

Examples:
  ./scripts/gitflow-branch.sh feature stock-in-warehouse-filter
  ./scripts/gitflow-branch.sh release v1.4.0
  ./scripts/gitflow-branch.sh release 1.4.0
  ./scripts/gitflow-branch.sh hotfix login-cookie-domain

Rules:
  feature/* is created from develop
  release/* is created from develop
  hotfix/* is created from main

Notes:
  The working tree must be clean before creating a branch.
  Use --dry-run to preview the branch name and base branch.
EOF
}

require_clean_worktree() {
  if [[ -n "$(git status --porcelain)" ]]; then
    die "working tree is not clean; commit or stash your changes first"
  fi
}

require_ref() {
  local ref="$1"
  if git show-ref --verify --quiet "refs/heads/$ref"; then
    return 0
  fi
  if git show-ref --verify --quiet "refs/remotes/origin/$ref"; then
    return 0
  fi
  die "base branch '$ref' does not exist locally or on origin"
}

normalize_release_name() {
  local version="$1"
  if [[ "$version" =~ ^v?[0-9]+\.[0-9]+\.[0-9]+([.-][A-Za-z0-9._-]+)?$ ]]; then
    if [[ "$version" =~ ^v ]]; then
      printf '%s' "$version"
    else
      printf 'v%s' "$version"
    fi
    return 0
  fi

  die "release version must look like 1.4.0 or v1.4.0"
}

validate_slug() {
  local value="$1"
  if [[ "$value" =~ [[:space:]] ]]; then
    die "branch suffix cannot contain spaces"
  fi

  if [[ ! "$value" =~ ^[A-Za-z0-9._/-]+$ ]]; then
    die "branch suffix contains unsupported characters"
  fi

  if [[ "$value" =~ ^[/.] || "$value" =~ /$ || "$value" =~ \.\. || "$value" =~ //$ ]]; then
    die "branch suffix is not a valid Git ref fragment"
  fi
}

main() {
  if [[ $# -lt 2 || $# -gt 3 ]]; then
    usage
    exit 1
  fi

  local branch_type="$1"
  local raw_name="$2"
  local dry_run="${3:-}"
  local base_branch=""
  local branch_name=""
  local suffix=""

  if [[ "$dry_run" != "" && "$dry_run" != "--dry-run" ]]; then
    usage
    exit 1
  fi

  git rev-parse --is-inside-work-tree >/dev/null 2>&1 || die "not inside a Git repository"

  case "$branch_type" in
    feature)
      validate_slug "$raw_name"
      base_branch="develop"
      suffix="$raw_name"
      ;;
    release)
      base_branch="develop"
      suffix="$(normalize_release_name "$raw_name")"
      ;;
    hotfix)
      validate_slug "$raw_name"
      base_branch="main"
      suffix="$raw_name"
      ;;
    -h|--help|help)
      usage
      exit 0
      ;;
    *)
      usage
      die "unknown branch type '$branch_type'"
      ;;
  esac

  branch_name="${branch_type}/${suffix}"

  require_ref "$base_branch"

  if git show-ref --verify --quiet "refs/heads/$branch_name"; then
    die "branch '$branch_name' already exists locally"
  fi

  if git show-ref --verify --quiet "refs/remotes/origin/$branch_name"; then
    die "branch '$branch_name' already exists on origin"
  fi

  if [[ "$dry_run" == "--dry-run" ]]; then
    log "would create '$branch_name' from '$base_branch'"
    exit 0
  fi

  require_clean_worktree

  log "switching to base branch '$base_branch'"
  git switch "$base_branch" >/dev/null

  log "creating '$branch_name'"
  git switch -c "$branch_name" >/dev/null

  log "created branch '$branch_name' from '$base_branch'"
}

main "$@"
