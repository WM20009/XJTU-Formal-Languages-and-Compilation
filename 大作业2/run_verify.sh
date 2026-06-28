#!/usr/bin/env bash
set -u

echo "=== uname -a ==="
uname -a
echo

echo "=== arch ==="
uname -m
echo

echo "=== tools ==="
command -v python3
python3 --version
command -v as
as --version | head -n 1
command -v ld
ld --version | head -n 1
echo

echo "=== regenerate ==="
python3 qcompiler.py qsort.ql -o .
echo "regenerate_exit:$?"
echo

echo "=== assemble opt ==="
as -o qsort.o qsort_opt.s
echo "assemble_exit:$?"
echo

echo "=== link ==="
ld -o qsort qsort.o
echo "link_exit:$?"
echo

echo "=== run ==="
./qsort
code=$?
echo "exit_code:$code"
echo

echo "=== file ==="
file qsort qsort.o
