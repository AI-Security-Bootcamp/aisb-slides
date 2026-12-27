#!/usr/bin/env bash
# Compile day<N>-<topic>/main.tex decks with latexmk and report pass/fail.
# Builds run in parallel (4 workers). Build artefacts land in a temp dir so
# the repo stays clean. Mirrors CI's latexmk invocation closely enough to
# catch the same failures locally before pushing.
#
# Usage:  ./check-builds.sh [--present | --both] [DECK_DIR ...]
#   default     build in handout mode (\HANDOUT=1)
#   --present   build in presentation mode (\HANDOUT=0)
#   --both      build both modes (what CI checks)
#   DECK_DIR    only build these decks, e.g. day4-training-data-security;
#               default is every deck
# Stops at the first failed build: kills the builds still running, prints
# the failing log, and exits 1. Exit code 0 if every build compiles.

set -uo pipefail

WORKERS=4

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() { echo "usage: $0 [--present | --both] [DECK_DIR ...]" >&2; exit 2; }

modes=(1)
wanted=()
while (( $# )); do
    case "$1" in
        --present)   modes=(0) ;;
        --both)      modes=(1 0) ;;
        -h|--help)   sed -n '2,14p' "$0"; exit 0 ;;
        -*)          usage ;;
        *)           wanted+=("${1%/}") ;;
    esac
    shift
done

if (( ${#wanted[@]} )); then
    decks=()
    for d in "${wanted[@]}"; do
        [[ -f "$repo_root/$d/main.tex" ]] || { echo "no deck at $d/main.tex" >&2; exit 2; }
        decks+=("$repo_root/$d/main.tex")
    done
else
    mapfile -t decks < <(find "$repo_root" -mindepth 2 -maxdepth 2 -path "$repo_root/day[0-9]*-*/main.tex" | sort)
fi

if [[ ${#decks[@]} -eq 0 ]]; then
    echo "no decks found under day<N>-<topic>/main.tex"
    exit 0
fi

# Job control puts each background build in its own process group, so a
# failure can kill a whole latexmk -> pdflatex tree, not just the subshell.
set -m
pids=()
tmp=$(mktemp -d)
cleanup() {
    for p in "${pids[@]}"; do kill -- "-$p" 2>/dev/null; done
    wait 2>/dev/null
    rm -rf "$tmp"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

# Prints one result line; on failure also the tail of the log. The exit
# status is what the main loop's `wait -n` sees.
build_one() {
    local tex="$1" label="$2" mode="$3" outdir="$4"
    if latexmk -pdf -cd -file-line-error -halt-on-error -interaction=nonstopmode \
               -usepretex="\\def\\HANDOUT{$mode}" \
               -outdir="$outdir" \
               "$tex" >"$outdir/latexmk.log" 2>&1; then
        printf '  [OK]   %s\n' "$label"
    else
        printf '  [FAIL] %s\n' "$label"
        echo "---- $label: last 30 lines of latexmk.log ----"
        tail -n 30 "$outdir/latexmk.log" | sed 's/^/  /'
        echo "---- end ----"
        return 1
    fi
}

abort() {
    echo
    echo "Build failed; stopped the remaining builds."
    exit 1
}

# biber unpacks itself into /tmp on first use; two cold runs at once corrupt
# that cache, so warm it before the parallel workers start.
command -v biber >/dev/null && biber --version >/dev/null 2>&1

njobs=$(( ${#decks[@]} * ${#modes[@]} ))
echo "Building $njobs deck/mode combination(s) with $WORKERS parallel workers..."
active=0
for tex in "${decks[@]}"; do
    rel="${tex#"$repo_root"/}"
    for mode in "${modes[@]}"; do
        if [[ $mode == 1 ]]; then name=handout; else name=present; fi
        label="$rel ($name)"
        outdir="$tmp/${rel//\//_}_$name"
        mkdir -p "$outdir"

        build_one "$tex" "$label" "$mode" "$outdir" &
        pids+=($!)
        active=$((active + 1))
        if (( active >= WORKERS )); then
            wait -n || abort
            active=$((active - 1))
        fi
    done
done
while (( active > 0 )); do
    wait -n || abort
    active=$((active - 1))
done

echo
echo "All $njobs build(s) compiled."
exit 0
