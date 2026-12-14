#!/usr/bin/env bash
# SacrificeFish Linux x64 Build Script
# Usage: ./scripts/build_linux.sh [ARCH] [JOBS]
# Example: ./scripts/build_linux.sh x86-64-avx2 8

set -euo pipefail

ARCH="${1:-x86-64-avx2}"
JOBS="${2:-$(nproc 2>/dev/null || echo 4)}"

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC_DIR="${REPO_ROOT}/src"

echo "Building SacrificeFish for Linux (ARCH=${ARCH}, JOBS=${JOBS})..."
cd "${SRC_DIR}"
make -j"${JOBS}" build ARCH="${ARCH}" COMP=gcc
cp -f "${SRC_DIR}/sacrificefish" "${REPO_ROOT}/sacrificefish"
chmod +x "${REPO_ROOT}/sacrificefish"
echo "Built: ${REPO_ROOT}/sacrificefish"
