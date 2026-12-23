#!/bin/bash
# run.sh NAME...: proves each package of examples/ with the compiler package on the build machine, once as written and once
# with the deliberate fault in NAME/broken/ (the changed files, same paths). Output goes to out/NAME/{proved,broken}.txt:
# the output of `cargo-rattle prove`, then `exit N`, `seconds S`, and for a proved program its own output after `---run`.
# Needs the box examples1-box (the compiler package is in /pkg there). Not meant to be run by hand twice at once.
export MSYS_NO_PATHCONV=1
here="$(cd "$(dirname "$0")" && pwd)"
DOCK="${DOCKSH:-$here/../../vm/docker.sh}"
dock() { bash "$DOCK" "$@"; }
dock exec -i examples1-box bash -c "cat > /w/box-prove.sh" < "$here/box-prove.sh"
for n in "$@"; do
  n=${n%/}; mkdir -p "$here/out/$n"
  for kind in proved broken; do
    [ $kind = broken ] && [ ! -d "$here/$n/broken" ] && continue
    ( cd "$here/$n" && tar --exclude=./broken --exclude=./target -cf - . ) | dock exec -i examples1-box bash -c "rm -rf /w/run/$n && mkdir -p /w/run/$n && cd /w/run/$n && tar xf -"
    [ $kind = broken ] && ( cd "$here/$n/broken" && tar -cf - . ) | dock exec -i examples1-box bash -c "cd /w/run/$n && tar xf -"
    dock exec -i examples1-box bash /w/box-prove.sh "$n" > "$here/out/$n/$kind.txt" 2>&1
    echo "$n $kind: $(grep -E '^(exit|seconds)' "$here/out/$n/$kind.txt" | tr '\n' ' ')"
  done
done
