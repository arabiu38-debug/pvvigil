#!/usr/bin/env bash
# Build the pvvigil image and run the program in a container.
#
# Usage: ./run-docker.sh [options] [command] [args...]
#
# Commands:
#   all [--provisional]        tests, then the whole pipeline (default)
#   pipeline [--provisional]   code/00-05 in order
#   test [pytest args]         the test suite only
#   step NN [args]             one pipeline script, e.g. "step 02"
#   shell                      an interactive shell in the container
#   build                      build the image and stop
#   <other>                    run any command, e.g. "python -c ..."
#
# Options:
#   --isolated   don't mount this checkout. The container runs on the copy
#                baked into the image and its outputs are discarded: a
#                clean check that leaves the repository untouched.
#   --no-build   skip the (cached, quick) image build before running.
#   --image NAME image tag to build and run (default: pvvigil).
#   -h, --help   show this help.
#
# By default this checkout is mounted at /app and the container runs as
# your user, so regenerated outputs (data/processed, paper/,
# hardware/spice, hardware/bom) land in the repository, as if you had run
# the scripts locally.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
image="pvvigil"
isolated=0
build=1

usage() { sed -n '2,/^set -euo/{/^set -euo/d;s/^# \{0,1\}//;p;}' "${BASH_SOURCE[0]}"; }

while [ $# -gt 0 ]; do
    case "$1" in
        --isolated) isolated=1; shift ;;
        --no-build) build=0; shift ;;
        --image)    [ $# -ge 2 ] || { echo "--image needs a name" >&2; exit 2; }
                    image="$2"; shift 2 ;;
        -h|--help)  usage; exit 0 ;;
        --)         shift; break ;;
        -*)         echo "unknown option: $1 (see --help)" >&2; exit 2 ;;
        *)          break ;;
    esac
done

command -v docker >/dev/null 2>&1 || { echo "docker is not installed or not on the PATH" >&2; exit 1; }
docker info >/dev/null 2>&1 || { echo "the Docker daemon is not running" >&2; exit 1; }

cmd="${1:-all}"
[ $# -gt 0 ] && shift

if [ "$cmd" = "build" ] || [ "$build" -eq 1 ]; then
    echo "Building image '$image' ..." >&2
    docker build -q -t "$image" "$here" >/dev/null
    [ "$cmd" = "build" ] && { echo "Built '$image'." >&2; exit 0; }
fi

if ! docker image inspect "$image" >/dev/null 2>&1; then
    echo "image '$image' not found; run without --no-build or use: $0 build" >&2
    exit 1
fi

run_args=(--rm)
[ -t 0 ] && [ -t 1 ] && run_args+=(-it)

if [ "$isolated" -eq 0 ]; then
    run_args+=(-v "$here:/app" --user "$(id -u):$(id -g)")
fi

[ "$cmd" = "shell" ] && cmd="bash"

exec docker run "${run_args[@]}" "$image" "$cmd" "$@"
