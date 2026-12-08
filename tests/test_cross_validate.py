#!/usr/bin/env python3
"""C++ 求解器与纯 Python 参考实现的交叉验证。

对 32/64/128 格和多组工况，比较两者的实镀量、补液量、终态余量、
平衡误差、欠镀时刻，要求差异在双精度容差内（两实现同方案，应近一致）。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ref_solver import solve as py_solve  # noqa: E402

BIN = os.environ.get(
    "PLATING_SOLVER_BIN",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 "build", "plating_solver"),
)

CASES = [
    [{"flux": 4, "duration": 0.08}, {"flux": 0, "duration": 0.04},
     {"flux": 4, "duration": 0.08}],
    [{"flux": 4, "duration": 0.2}],
    [{"flux": 0, "duration": 0.08}, {"flux": 0, "duration": 0.04},
     {"flux": 0, "duration": 0.08}],
    [{"flux": 4, "duration": 0.05}, {"flux": 0, "duration": 0.05},
     {"flux": 2, "duration": 0.1}, {"flux": 4, "duration": 0.02}],
    [{"flux": 1, "duration": 0.01}, {"flux": 4, "duration": 0.01}],
]
TOL = 1e-10
fails = []


def main() -> int:
    for grid in (32, 64, 128):
        for ci, segs in enumerate(CASES):
            payload = {"grid": grid, "segments": segs}
            cp = subprocess.run([BIN], input=json.dumps(payload).encode(),
                                capture_output=True, check=True)
            cpp = json.loads(cp.stdout)
            py = py_solve(grid, segs)
            for key in ("total_deposition", "total_replenishment",
                        "final_residual", "min_concentration"):
                d = abs(cpp[key] - py[key])
                ok = d <= TOL
                if not ok:
                    fails.append(f"g{grid} case{ci} {key} d={d:.3e}")
            # 欠镀时刻
            for si, (cs, ps) in enumerate(
                    zip(cpp["segments"], py["segments"])):
                civ = cs["underplating_intervals"]
                piv = ps["underplating_intervals"]
                if len(civ) != len(piv):
                    fails.append(f"g{grid} case{ci} seg{si} 欠镀区间数不符")
                    continue
                for k, (cc, pc) in enumerate(zip(civ, piv)):
                    for x, y in zip(cc, pc):
                        if abs(x - y) > TOL:
                            fails.append(
                                f"g{grid} case{ci} seg{si} iv{k} d={abs(x-y):.3e}")
            assert cpp["mass_balance_error"] <= 1e-9
    if fails:
        print("交叉验证失败：")
        for f in fails:
            print(" -", f)
        return 1
    print(f"全部 {len(CASES)*3} 组工况 C++/Python 交叉验证通过（容差 {TOL}）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
