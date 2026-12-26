#!/usr/bin/env bash
set -eu
cp -R "$(dirname "$0")/files/." .
cd code/orders-api
git init -q -b main
git -c user.name=eval -c user.email=eval@example.com add -A
git -c user.name=eval -c user.email=eval@example.com commit -qm 'CSV export'
