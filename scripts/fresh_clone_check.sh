#!/bin/sh
# The fresh-clone test (N3): clone, one command, the dashboard appears.
#
#   scripts/fresh_clone_check.sh [repository]   # default: this checkout's committed HEAD
#
# Clones into a temporary folder, runs `docker compose up` there (synthetic
# data → pipeline → marts → Evidence → nginx), waits for the dashboard on
# http://127.0.0.1:3000 and checks its title, then removes the containers,
# volumes and the clone. Heavy (Docker builds, npm installs): run it alone.
set -eu

source_repo="${1:-$(git rev-parse --show-toplevel)}"
project="ava-fresh-clone-check"
clone="$(mktemp -d)/ava"
dashboard_url="http://127.0.0.1:3000/"
expected_title="Ava, every morning"
wait_seconds=900

show_failure() {
    echo "FAILED: $1" >&2
    docker compose -p "$project" ps -a >&2
    docker compose -p "$project" logs --tail 40 >&2
    exit 1
}

cleanup() {
    (cd "$clone" 2>/dev/null && docker compose -p "$project" down -v --remove-orphans >/dev/null 2>&1) || true
    rm -rf "$(dirname "$clone")"
}
trap cleanup EXIT

git clone --quiet "$source_repo" "$clone"
cd "$clone"
echo "Cloned $(git rev-parse --short HEAD) into $clone; starting the stack..."
docker compose -p "$project" up -d --build || show_failure "the stack didn't start"

deadline=$(( $(date +%s) + wait_seconds ))
until curl -fsS "$dashboard_url" 2>/dev/null | grep -q "$expected_title"; do
    if [ "$(date +%s)" -gt "$deadline" ]; then
        show_failure "no dashboard at $dashboard_url after ${wait_seconds}s"
    fi
    sleep 10
done
echo "PASSED: a fresh clone shows the dashboard at $dashboard_url"
