#!/bin/sh
# Prometheus setup from Git Bash, with the options of setup.ps1: ./setup.sh [-Check [-Json]] [-Zip file] [-FromSource [-WhatIf] [-Yes]]
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    # a path given to -Zip in Git Bash's own form (/c/Users/...) is turned into the Windows form
    n=$#; zip=
    for a in "$@"; do
      if [ -n "$zip" ] && [ "${a#/}" != "$a" ]; then a=$(cygpath -w "$a"); fi
      case "$a" in -[Zz][Ii][Pp]) zip=1 ;; *) zip= ;; esac
      set -- "$@" "$a"
    done
    shift "$n"
    PROMETHEUS_SETUP_AS=./setup.sh exec powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$(cygpath -w -a "$(dirname "$0")")\setup.ps1" "$@" ;;
  *) echo "Prometheus beta v1.3 runs on 64-bit Windows only, so there is nothing to set up on this computer."; exit 1 ;;
esac
