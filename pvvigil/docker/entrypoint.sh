#!/bin/sh
# Container entrypoint. Runs inside the image, from /app (the project root).
#
#   all [--provisional]        tests, then the pipeline (default)
#   pipeline [--provisional]   code/00-05 in order
#   test [pytest args]         the test suite
#   step NN [args]             one pipeline script, e.g. "step 02"
#   anything else              run as a command, e.g. "bash" or "python"
set -eu

cd /app

run_step() {
    nn=$1; shift
    case "$nn" in [0-9]) nn="0$nn" ;; esac
    script=$(ls code/"$nn"_* 2>/dev/null | head -n 1 || true)
    if [ -z "$script" ]; then
        echo "no pipeline script code/${nn}_*" >&2
        exit 2
    fi
    echo
    echo "=== $script $*"
    case "$script" in
        *.js) node "$script" "$@" ;;
        *)    python "$script" "$@" ;;
    esac
}

pipeline() {
    flag=""
    [ "${1:-}" = "--provisional" ] && flag="--provisional"
    run_step 00
    run_step 01
    run_step 02
    run_step 03
    run_step 04 $flag
    run_step 05 $flag
    echo
    echo "Pipeline finished. QA report: data/processed/qa_report.txt"
}

tests() {
    echo "=== pytest"
    python -m pytest -q -p no:cacheprovider tests "$@"
}

cmd=${1:-all}
[ $# -gt 0 ] && shift

case "$cmd" in
    all)      tests; pipeline "$@" ;;
    pipeline) pipeline "$@" ;;
    test)     tests "$@" ;;
    step)
        [ $# -ge 1 ] || { echo "usage: step NN [args]" >&2; exit 2; }
        nn=$1; shift
        run_step "$nn" "$@" ;;
    *)        exec "$cmd" "$@" ;;
esac
