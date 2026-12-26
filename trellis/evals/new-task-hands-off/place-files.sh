#!/usr/bin/env bash
set -eu
cp -R "$(dirname "$0")/files/." .
cd code/orders-api
git init -q -b main
git add -A
git -c user.name=Sam -c user.email=sam@example.com commit -q -m "CSV export"
