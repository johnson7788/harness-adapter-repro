#!/bin/bash
mkdir -p /logs/verifier
cd /app
python3 /tests/test_solution.py > /logs/verifier/test.out 2>&1
rc=$?
if [ $rc -eq 0 ]; then echo 1 > /logs/verifier/reward.txt; else echo 0 > /logs/verifier/reward.txt; fi
cat /logs/verifier/test.out
exit 0
