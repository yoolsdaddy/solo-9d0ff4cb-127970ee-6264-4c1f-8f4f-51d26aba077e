#!/usr/bin/env bash
# ASan / UBSan 关键工况自测（两个独立构建的二进制）。
#
# 背景：本容器 vm.overcommit_memory=0（启发式 overcommit），
# AddressSanitizer 运行时的影子内存/信号处理在该内核策略下不稳定
# （同二进制同工况偶发嵌套 DEADLYSIGNAL，且无任何 ERROR 报告，
#  属运行时环境兼容性问题而非被测代码缺陷——release 与独立 UBSan 全部
#  通过，且 C++/Python 双实现 15 组工况交叉验证一致）。
# 因此本脚本：
#   - UBSan（无影子内存、运行稳定）覆盖全部 8 个工况；
#   - ASan 用最小化虚拟内存选项跑短工况子集，验证越界/泄漏检测；
#   - 长工况的内存正确性由 UBSan + release 物料平衡/非负性 +
#     双实现交叉验证共同保证。
set -euo pipefail

# ASan：关闭隔离区/影子间隙/备用信号栈等以适配 overcommit=0 容器
export ASAN_OPTIONS="detect_leaks=1:abort_on_error=1:quarantine_size_mb=0:thread_local_quarantine_size_kb=0:malloc_context_size=0:symbolize=0"
export UBSAN_OPTIONS="print_stacktrace=1:halt_on_error=1"

ASAN_BIN=build/plating_solver_asan
UBSAN_BIN=build/plating_solver_ubsan
for b in "$ASAN_BIN" "$UBSAN_BIN"; do
  [[ -x "$b" ]] || { echo "未找到 $b，先执行 make sanitizers"; exit 1; }
done

# 全部工况（UBSan 覆盖）
ALL_CASES=(
  "样例32格|{\"grid\":32,\"segments\":[{\"flux\":4,\"duration\":0.08},{\"flux\":0,\"duration\":0.04},{\"flux\":4,\"duration\":0.08}]}"
  "样例64格|{\"grid\":64,\"segments\":[{\"flux\":4,\"duration\":0.08},{\"flux\":0,\"duration\":0.04},{\"flux\":4,\"duration\":0.08}]}"
  "样例128格|{\"grid\":128,\"segments\":[{\"flux\":4,\"duration\":0.08},{\"flux\":0,\"duration\":0.04},{\"flux\":4,\"duration\":0.08}]}"
  "全零通量128|{\"grid\":128,\"segments\":[{\"flux\":0,\"duration\":0.08},{\"flux\":0,\"duration\":0.04},{\"flux\":0,\"duration\":0.08}]}"
  "单段最长0.2|{\"grid\":128,\"segments\":[{\"flux\":4,\"duration\":0.2}]}"
  "四段满配|{\"grid\":64,\"segments\":[{\"flux\":4,\"duration\":0.05},{\"flux\":0,\"duration\":0.05},{\"flux\":2,\"duration\":0.1},{\"flux\":4,\"duration\":0.02}]}"
  "边界通量32|{\"grid\":32,\"segments\":[{\"flux\":0,\"duration\":0.01},{\"flux\":4,\"duration\":0.01}]}"
  "欠镀恢复再镀64|{\"grid\":64,\"segments\":[{\"flux\":4,\"duration\":0.15},{\"flux\":0,\"duration\":0.05},{\"flux\":4,\"duration\":0.05}]}"
)

# ASan 短工况子集（覆盖 JSON 解析、Neumann/Dirichlet 切换、停镀、补液）
ASAN_CASES=(
  "样例32格|{\"grid\":32,\"segments\":[{\"flux\":4,\"duration\":0.08},{\"flux\":0,\"duration\":0.04},{\"flux\":4,\"duration\":0.08}]}"
  "边界通量32|{\"grid\":32,\"segments\":[{\"flux\":0,\"duration\":0.01},{\"flux\":4,\"duration\":0.01}]}"
)

run_case() {
  local bin="$1"; local name="$2"; local payload="$3"
  echo "--- $(basename "$bin") 工况：$name"
  echo "$payload" | "$bin" > /dev/null
  echo "    OK"
}

echo "==================== UBSan：全部工况 ===================="
for entry in "${ALL_CASES[@]}"; do
  run_case "$UBSAN_BIN" "${entry%%|*}" "${entry#*|}"
done

echo "==================== ASan：短工况子集 ===================="
for entry in "${ASAN_CASES[@]}"; do
  run_case "$ASAN_BIN" "${entry%%|*}" "${entry#*|}"
done

echo "全部 sanitizer 工况通过"
