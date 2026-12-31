#!/usr/bin/env bash
# The releases of all of Retrobox at once.
#
#   dev/release.sh minor    the next x.Y of every project (v0.11.2 -> v0.12)
#   dev/release.sh major    the next stable one, X.0 (v0.12 -> v1.0)
#
# What is released is what is pushed, and a project with nothing pushed since its last
# release is left out. It shows the versions and asks; then it runs the workflow of each
# project and waits for all of them. If one fails, it says how to repeat it.
# Needs gh, logged in.
set -euo pipefail

ORG=RetroboxProject
PROJECTS=(retrobox-core retrobox-overlay retrostation retrobox-console-settings retrobox-greeter)
# MangoHud's versions are its own, and its workflow only publishes when something has changed
MANGOHUD=retrobox-mangohud
# Where the checkouts are, each one with the name of its repository: next to this one
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." >/dev/null 2>&1 && pwd -P)"

usage() { sed -n '2,/^set/p' "${BASH_SOURCE[0]}" | sed '$d; s/^# \{0,1\}//'; }
log() { printf '==> %s\n' "$*"; }
die() { printf 'release: %s\n' "$*" >&2; exit 1; }

declare -A RUNS=()

# run REPOSITORY [-f NAME=VALUE...]: starts its workflow and keeps the number of the run.
run() {
    local since id=""
    since="$(date -u -d '-5 seconds' +%FT%TZ)"
    gh workflow run build.yml --repo "${ORG}/$1" "${@:2}"
    while [[ -z "${id}" ]]; do
        sleep 3
        id="$(gh run list --repo "${ORG}/$1" --workflow build.yml --event workflow_dispatch \
            --created ">=${since}" --limit 1 --json databaseId --jq '.[0].databaseId // empty')"
    done
    RUNS["$1"]="${id}"
    log "$1: https://github.com/${ORG}/$1/actions/runs/${id}"
}

# next_version MODE VERSION: the one that follows.
next_version() {
    [[ "$2" =~ ^v([0-9]+)\.([0-9]+)(\.[0-9]+)?$ ]] || die "not a version: $2"
    if [[ "$1" == minor ]]; then
        echo "v${BASH_REMATCH[1]}.$((BASH_REMATCH[2] + 1))"
    else
        echo "v$((BASH_REMATCH[1] + 1)).0"
    fi
}

mode="${1:-}"
case "${mode}" in
    minor | major) ;;
    -h | --help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac

# unchanged REPOSITORY TAG: the tag is where the default branch is, so there is nothing to release.
unchanged() {
    local refs
    refs="$(git ls-remote "https://github.com/${ORG}/$1" HEAD "refs/tags/$2")" || die "cannot read $1"
    [[ -n "$(cut -f1 <<<"${refs}" | uniq -d)" ]]
}

declare -A versions=()
for repo in "${PROJECTS[@]}"; do
    last="$(gh release view --repo "${ORG}/${repo}" --json tagName --jq .tagName)"
    if unchanged "${repo}" "${last}"; then
        printf '%-28s %s, nothing new\n' "${repo}" "${last}"
    else
        versions["${repo}"]="$(next_version "${mode}" "${last}")"
        printf '%-28s %s -> %s\n' "${repo}" "${last}" "${versions[${repo}]}"
    fi
    if [[ -n "$(git -C "${SRC}/${repo}" log --oneline '@{upstream}..' 2>/dev/null)" ]]; then
        printf '%-28s has commits that are not pushed\n' ''
    fi
done
printf '%-28s if something has changed\n' "${MANGOHUD}"
read -r -p "Go on? [y/N] " answer
[[ "${answer}" == [yY] ]] || exit 0

for repo in "${PROJECTS[@]}"; do
    [[ -z "${versions[${repo}]:-}" ]] || run "${repo}" -f version="${versions[${repo}]}"
done
run "${MANGOHUD}"

log "Waiting for them (Ctrl+C leaves them running)"
failed=()
for repo in "${!RUNS[@]}"; do
    if gh run watch "${RUNS[${repo}]}" --repo "${ORG}/${repo}" --interval 30 --exit-status >/dev/null; then
        log "${repo}: done"
    else
        failed+=("gh run rerun ${RUNS[${repo}]} --repo ${ORG}/${repo} --failed")
    fi
done
((${#failed[@]} == 0)) || die "$(printf '%s\n' "these have failed; to repeat them:" "${failed[@]}")"
