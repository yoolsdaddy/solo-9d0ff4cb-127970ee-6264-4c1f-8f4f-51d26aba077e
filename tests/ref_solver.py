"""纯 Python 参考求解器：与 C++ 实现同方案的独立交叉验证版本。

单元中心有限体积 + 隐式 Euler（全单元铺到边界，体积均为 dx），
r=dt/dx^2。离散方程：
  内部 i    : (1+2r)c_i - r c_{i-1} - r c_{i+1} = old_i
  左 Neumann: (1+ r)c_0 - r c_1 = old_0 - r*dx*J
  左 c_s=0  : (1+3r)c_0 - r c_1 = old_0，实际 J=2c_0/dx
  右 c_R=1  : (1+3r)c_{N-1} - r c_{N-2} = old_{N-1} + 2r，J_R=2(1-c)/dx
N 行求和即离散守恒：dx*sum(c'-c) = (J_R - J_左)*dt。

用法：echo '<请求JSON>' | python -I ref_solver.py
"""
from __future__ import annotations

import json
import sys


def thomas(a, b, c, d):
    n = len(b)
    a = a[:]; b = b[:]; c = c[:]; d = d[:]
    a[0] = 0.0
    c[-1] = 0.0
    cp = [0.0] * n
    dp = [0.0] * n
    cp[0] = c[0] / b[0]
    dp[0] = d[0] / b[0]
    for i in range(1, n):
        den = b[i] - a[i] * cp[i - 1]
        if i < n - 1:
            cp[i] = c[i] / den
        dp[i] = (d[i] - a[i] * dp[i - 1]) / den
    x = [0.0] * n
    x[-1] = dp[-1]
    for i in range(n - 2, -1, -1):
        x[i] = dp[i] - cp[i] * x[i + 1]
    return x


def solve(n, segments):
    dx = 1.0 / n
    target_dt = 1e-4 if n >= 256 else 0.25 * dx * dx
    u = [1.0] * n
    t = 0.0
    dep_total = repl_total = 0.0
    seg_out = []
    min_c = 1.0
    for seg in segments:
        jset = seg["flux"]
        dur = seg["duration"]
        steps = max(1, round(dur / target_dt))
        dt = dur / steps
        r = dt / (dx * dx)
        dep = repl = under_t = 0.0
        under = False
        ivs = []
        cs_old = u[0] - 0.5 * dx * jset

        def template():
            return (
                [0.0] + [-r] * (n - 1),
                [1.0 + 2.0 * r] * n,
                [-r] * (n - 1) + [0.0],
            )

        for _ in range(steps):
            t0 = t
            a, b, c = template()
            d = u[:]
            uold = u[:]
            b[0] = 1.0 + r
            b[-1] = 1.0 + 3.0 * r
            d[-1] += 2.0 * r
            j = 0.0
            if jset > 0.0:
                d[0] -= r * dx * jset
                u = thomas(a, b, c, d)
                if u[0] - 0.5 * dx * jset < 0.0:
                    a, b, c = template()
                    d = uold[:]
                    u = uold[:]
                    b[0] = 1.0 + 3.0 * r
                    b[-1] = 1.0 + 3.0 * r
                    d[-1] += 2.0 * r
                    u = thomas(a, b, c, d)
                    j = min(max(2.0 * u[0] / dx, 0.0), jset)
                else:
                    j = jset
            else:
                u = thomas(a, b, c, d)
            jr = max(2.0 * (1.0 - u[-1]) / dx, 0.0)
            min_c = min(min_c, min(u))

            under_now = jset > 0.0 and j < jset
            cs_new = u[0] - 0.5 * dx * j
            if under_now and not under:
                if cs_old > cs_new and cs_old > 0.0:
                    frac = min(max(cs_old / (cs_old - cs_new), 0.0), 1.0)
                else:
                    frac = 0.0
                ivs.append([t0 + frac * dt, -1.0])
                under = True
            elif not under_now and under:
                ivs[-1][1] = t0
                under = False
            cs_old = cs_new
            dep += j * dt
            repl += jr * dt
            t += dt
        if under:
            ivs[-1][1] = t
        for s0, s1 in ivs:
            under_t += s1 - s0
        dep_total += dep
        repl_total += repl
        seg_out.append(
            {
                "actual_deposition": dep,
                "underplating_time": under_t,
                "replenishment": repl,
                "underplating_intervals": ivs,
            }
        )
    mass = dx * sum(u)
    return {
        "grid": n,
        "segments": seg_out,
        "total_deposition": dep_total,
        "total_replenishment": repl_total,
        "final_residual": mass,
        "mass_balance_error": abs(1.0 + repl_total - dep_total - mass),
        "min_concentration": min_c,
    }


if __name__ == "__main__":
    req = json.load(sys.stdin)
    print(json.dumps(solve(req["grid"], req["segments"]), indent=2))
