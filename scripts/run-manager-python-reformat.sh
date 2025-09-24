#!/usr/bin/env bash

# Run type checking on manager Python files

SCRIPT_DIR=$( cd -- "$( dirname -- "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )
FSIM_DIR=$SCRIPT_DIR/..

CHECK_FLAG=""
WRITE_2TO3="-w -n"
FLYNT_CHECK=""

while [ $# -gt 0 ]; do
    case "$1" in
        --check)
            CHECK_FLAG=$1
            WRITE_2TO3=""
            FLYNT_CHECK="-d"
            ;;
        *)
            echo "Invalid Argument: $1"
            exit 1
            ;;
    esac
    shift
done

set -ex

2to3 $WRITE_2TO3 \
    -p -e -v \
    --nofix=future \
    --nofix=import \
    $FSIM_DIR/deploy
flynt $FLYNT_CHECK \
    $FSIM_DIR/deploy
autoflake $CHECK_FLAG \
    --ignore-pass-after-docstring \
    --remove-duplicate-keys \
    --remove-unused-variables \
    -i \
    -r \
    $FSIM_DIR/deploy
black $CHECK_FLAG \
    $FSIM_DIR/deploy
