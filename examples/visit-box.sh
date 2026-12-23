#!/bin/bash
# On the build machine, in the box: visit-box.sh DIR. DIR holds one folder per example with `steps.sh` (the commands of the page, then the
# files put in place, then run and prove). Each runs in an empty folder, with an empty home, the compiler package on the PATH and nothing
# else of ours. Writes DIR/NAME/{run.out,prove.out,status} next to the steps.
export PATH=/pkg/rattle-x86_64-linux:/usr/local/bin:/usr/bin:/bin
for d in "$1"/*/; do
  n=$(basename "$d"); w=/tmp/visit-$n; rm -rf "$w"; mkdir -p "$w/home"
  ( cd "$w" && HOME="$w/home" env -i PATH="$PATH" HOME="$w/home" bash -e "$d/steps.sh" > "$d/steps.out" 2>&1; echo $? > "$d/status" )
  for f in run.out run.err prove.out; do cp "$w"/*/$f "$d/$f" 2>/dev/null; done; cp "$w/time" "$d/time" 2>/dev/null
  echo "$n $(cat "$d/status")"
done
