#!/usr/bin/env bash
# 通用构建脚本：x86_64 Linux 原生构建
# 用法: ./scripts/build.sh [build_dir] [cmake_args...]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BUILD_DIR="${1:-build}"
shift || true

cmake -S "$ROOT" -B "$BUILD_DIR" -DCMAKE_BUILD_TYPE=Release "$@"
cmake --build "$BUILD_DIR" -j"$(nproc)"
echo "Built: $BUILD_DIR/bin/opencv_edge_vision"
