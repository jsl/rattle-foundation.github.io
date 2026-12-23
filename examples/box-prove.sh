#!/bin/bash
# On the build machine, in the box: box-prove.sh NAME. Proves /w/run/NAME and writes everything to stdout.
export PATH=/pkg/rattle-x86_64-linux:$PATH
n=$1; cd /w/run/$n || exit 2
s=$(date +%s%N); cargo-rattle prove > /w/run/$n.out 2>&1; x=$?; e=$(date +%s%N)
echo "exit $x" >> /w/run/$n.out
echo "seconds $(( (e - s) / 100000000 / 10 )).$(( (e - s) / 100000000 % 10 ))" >> /w/run/$n.out
if [ $x = 0 ] && [ -x target/prove/bin/$n ]; then echo ---run >> /w/run/$n.out; target/prove/bin/$n >> /w/run/$n.out 2>&1; fi
if [ $x = 0 ]; then echo ---status >> /w/run/$n.out; cargo-rattle status >> /w/run/$n.out 2>&1; fi
cat /w/run/$n.out
