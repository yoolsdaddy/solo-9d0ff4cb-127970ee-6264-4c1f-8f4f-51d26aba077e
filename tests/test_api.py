#!/usr/bin/env python3
"""端到端与一致性测试（通过 HTTP 调用运行中的 FastAPI 服务）。

覆盖：
  1. 题面样例（通量 4/0/4，段长 0.08/0.04/0.08）在 32/64/128 格上的
    首欠镀时刻误差（容差 0.004/0.002/0.001）、物料平衡（≤1e-6）、非负性；
  2. 同服务交替跑样例与全零通量版本，各三次，读数逐字节一致；
  3. 全零通量：实镀量 0、终态余量 1、平衡误差 ~0；
  4. 参数校验（段数、通量/时长越界、非法网格）返回 422；
  5. 8192 格样例单独可跑（默认跳过，加 --slow 启用）。

用法：python -I tests/test_api.py [--base http://127.0.0.1:8000]
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

REF_FIRST_UNDER = 0.0490874
TOL = {32: 0.004, 64: 0.002, 128: 0.001}
BALANCE_TOL = 1e-6

SAMPLE = {
    "grid": 128,
    "segments": [
        {"flux": 4, "duration": 0.08},
        {"flux": 0, "duration": 0.04},
        {"flux": 4, "duration": 0.08},
    ],
}
ZERO_FLUX = {
    "grid": 128,
    "segments": [
        {"flux": 0, "duration": 0.08},
        {"flux": 0, "duration": 0.04},
        {"flux": 0, "duration": 0.08},
    ],
}


def post(base: str, payload: dict, expect: int = 200) -> dict:
    req = urllib.request.Request(
        base.rstrip("/") + "/calculate",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=900) as resp:
            body = resp.read().decode()
            code = resp.status
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        code = e.code
    if code != expect:
        raise AssertionError(f"HTTP {code}（期望 {expect}）：{body}")
    return json.loads(body)


def approx(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8000")
    args = ap.parse_args()
    failures: list[str] = []

    def check(name: str, cond: bool, detail: str = "") -> None:
        print(f"[{'PASS' if cond else 'FAIL'}] {name} {detail}")
        if not cond:
            failures.append(name)

    # 1. 三档网格精度与平衡
    for grid, tol in TOL.items():
        payload = json.loads(json.dumps(SAMPLE))
        payload["grid"] = grid
        r = post(args.base, payload)
        first_under = r["segments"][0]["underplating_intervals"][0][0]
        err = abs(first_under - REF_FIRST_UNDER)
        check(
            f"{grid}格 首欠镀时刻误差≤{tol}",
            err <= tol,
            f"(t={first_under:.7f}, err={err:.6f})",
        )
        check(
            f"{grid}格 物料平衡≤1e-6",
            r["mass_balance_error"] <= BALANCE_TOL,
            f"(err={r['mass_balance_error']:.2e})",
        )
        check(f"{grid}格 浓度非负", r["min_concentration"] >= 0.0,
              f"(min={r['min_concentration']:.3e})")
        # 复镀段先达设定再欠镀：段2存在欠镀区间且起点晚于段2起点
        seg2 = r["segments"][2]
        check(
            f"{grid}格 复镀段先达设定再欠镀",
            len(seg2["underplating_intervals"]) == 1
            and seg2["underplating_intervals"][0][0] > 0.12,
            f"(iv={seg2['underplating_intervals']})",
        )
        # 实镀量不超过设定通量*时长
        for s in r["segments"]:
            cap = s["flux_set"] * s["duration"]
            check(
                f"{grid}格 段{s['index']}实镀≤设定",
                s["actual_deposition"] <= cap + 1e-12,
                f"(dep={s['actual_deposition']:.6f}, cap={cap:.6f})",
            )

    # 2+3. 交替一致性（样例/全零各三次，共六次交替）
    sample_runs: list[dict] = []
    zero_runs: list[dict] = []
    for i in range(3):
        sample_runs.append(post(args.base, SAMPLE))
        zero_runs.append(post(args.base, ZERO_FLUX))
    canonical_s = json.dumps(sample_runs[0], sort_keys=True)
    canonical_z = json.dumps(zero_runs[0], sort_keys=True)
    check(
        "样例三次读数一致",
        all(json.dumps(x, sort_keys=True) == canonical_s for x in sample_runs),
    )
    check(
        "全零三次读数一致",
        all(json.dumps(x, sort_keys=True) == canonical_z for x in zero_runs),
    )
    z = zero_runs[0]
    check("全零 实镀量为0", approx(z["total_deposition"], 0.0, 1e-15))
    check("全零 终态余量为1", approx(z["final_residual"], 1.0, 1e-12),
          f"(residual={z['final_residual']:.10f})")
    check("全零 平衡误差~0", z["mass_balance_error"] <= BALANCE_TOL,
          f"(err={z['mass_balance_error']:.2e})")
    check("全零 无欠镀", all(s["underplating_time"] == 0.0 for s in z["segments"]))

    # 4. 参数校验
    bad_cases = [
        ("段数为0", {"grid": 32, "segments": []}),
        ("段数为5", {"grid": 32, "segments": [{"flux": 0, "duration": 0.05}] * 5}),
        ("通量越界", {"grid": 32, "segments": [{"flux": 4.5, "duration": 0.05}]}),
        ("时长越界", {"grid": 32, "segments": [{"flux": 1, "duration": 0.5}]}),
        ("负通量", {"grid": 32, "segments": [{"flux": -1, "duration": 0.05}]}),
        ("非法网格", {"grid": 16, "segments": [{"flux": 1, "duration": 0.05}]}),
    ]
    for name, payload in bad_cases:
        try:
            post(args.base, payload, expect=422)
            check(f"校验 {name} 返回422", True)
        except AssertionError as e:
            check(f"校验 {name} 返回422", False, str(e))

    # 5. 8192 格样例（固定物理步长 1e-4，秒级完成）
    payload = json.loads(json.dumps(SAMPLE))
    payload["grid"] = 8192
    r = post(args.base, payload)
    check("8192格 平衡≤1e-6", r["mass_balance_error"] <= BALANCE_TOL,
          f"(err={r['mass_balance_error']:.2e})")
    check("8192格 浓度非负", r["min_concentration"] >= 0.0,
          f"(min={r['min_concentration']:.3e})")
    # 与 128 格收敛值比对实镀总量（时间步长差异带来的小偏差）
    r128 = post(args.base, SAMPLE)
    check(
        "8192格 实镀总量与128格一致(1e-3)",
        abs(r["total_deposition"] - r128["total_deposition"]) <= 1e-3,
        f"(8192={r['total_deposition']:.6f}, 128={r128['total_deposition']:.6f})",
    )
    # 复镀段仍满足“先达设定再欠镀”
    seg2 = r["segments"][2]
    check(
        "8192格 复镀段先达设定再欠镀",
        len(seg2["underplating_intervals"]) == 1
        and seg2["underplating_intervals"][0][0] > 0.12,
        f"(iv={seg2['underplating_intervals']})",
    )

    print("\n==== 总结 ====")
    if failures:
        print(f"失败 {len(failures)} 项：{failures}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
