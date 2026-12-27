#!/usr/bin/env bash
# Run a command in the lab and save its output as evidence.
# Usage: bash scripts/evidence.sh <name> <command ...>
name=$1; shift
mkdir -p evidence
out="evidence/$(date +%Y%m%d_%H%M%S)_${name}.txt"
{
  echo "# Lab evidence: $name"
  echo "date       : $(date -Iseconds)"
  echo "host       : $(hostname)   user: $(whoami)"
  echo "lab        : BITS Prayogshala VM Lab - Agentic AI (PCAMZG519)"
  echo "git commit : $(git rev-parse --short HEAD)"
  echo "python     : $(python --version 2>&1)   mcp: $(python -c 'import importlib.metadata as m; print(m.version("mcp"))')"
  echo "command    : $*"
  echo "------------------------------------------------------------"
  "$@" 2>&1 | grep -v -E "INFO|Processing request|warn|Warning|lifespan"
  rc=${PIPESTATUS[0]}
  echo "------------------------------------------------------------"
  echo "exit code  : $rc"
} | tee "$out"
echo "saved -> $out"
