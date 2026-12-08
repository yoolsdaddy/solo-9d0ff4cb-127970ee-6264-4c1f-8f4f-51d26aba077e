"""FastAPI 应用：停镀再上电实镀量试算服务。

工艺员通过 /docs（Swagger UI）或 /calculate 提交 1~4 段设定通量与时长、
选择网格（32/64/128/8192），服务以子进程方式调用 C++ 无量纲一维扩散
求解器并返回逐段实镀量、欠镀时段、补入量、终态余量与物料平衡误差。
"""
from __future__ import annotations

import os
import subprocess
from typing import List, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator

# 求解器二进制路径：默认取仓库 build/ 目录，可用环境变量覆盖。
_DEFAULT_BIN = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "build",
    "plating_solver",
)
SOLVER_BIN = os.environ.get("PLATING_SOLVER_BIN", _DEFAULT_BIN)

GridSize = Literal[32, 64, 128, 8192]


class Segment(BaseModel):
    """单段工艺设定。"""

    flux: float = Field(
        ...,
        ge=0.0,
        le=4.0,
        description="设定通量（无量纲），范围 0~4；0 表示停镀。",
    )
    duration: float = Field(
        ...,
        ge=0.01,
        le=0.2,
        description="本段时长（无量纲），范围 0.01~0.2。",
    )


class PlatingRequest(BaseModel):
    """试算请求。"""

    grid: GridSize = Field(..., description="网格单元数，可选 32/64/128/8192。")
    segments: List[Segment] = Field(
        ...,
        min_length=1,
        max_length=4,
        description="1~4 段工艺，逐段给出通量与时长。",
    )

    @field_validator("segments")
    @classmethod
    def _check_segments(cls, v: List[Segment]) -> List[Segment]:
        if not 1 <= len(v) <= 4:
            raise ValueError("段数必须在 1~4 之间")
        return v


class SegmentResponse(BaseModel):
    index: int
    flux_set: float
    duration: float
    actual_deposition: float
    underplating_time: float
    replenishment: float
    underplating_intervals: List[List[float]]


class PlatingResponse(BaseModel):
    grid: int
    dt: float
    total_steps: int
    min_concentration: float
    segments: List[SegmentResponse]
    total_deposition: float
    total_replenishment: float
    final_residual: float
    mass_balance_error: float


app = FastAPI(
    title="停镀再上电实镀量试算服务",
    version="1.0.0",
    description=(
        "无量纲一维扩散求解器（C++ 后端，FastAPI 封装）。\n\n"
        "- 域 x∈(0,1)，x=0 电极沉积侧，x=1 补液侧固定浓度 c_R=1；\n"
        "- 电极有料时按设定通量沉积，耗尽时切换 c_s=0 按扩散供料沉积；\n"
        "- 实镀通量不超过设定，浓度全程非负；\n"
        "- 返回逐段实镀量、欠镀时段、补入量、终态余量与物料平衡误差。"
    ),
)


@app.get("/health", tags=["运维"])
def health() -> dict:
    """健康检查并报告后端二进制是否就绪。"""
    return {"status": "ok", "solver": SOLVER_BIN, "solver_exists": os.path.exists(SOLVER_BIN)}


@app.post("/calculate", response_model=PlatingResponse, tags=["试算"])
def calculate(req: PlatingRequest) -> PlatingResponse:
    """调用 C++ 求解器完成一次试算。"""
    if not os.path.exists(SOLVER_BIN):
        raise HTTPException(status_code=503, detail=f"求解器二进制不存在：{SOLVER_BIN}")

    payload = {
        "grid": req.grid,
        "segments": [
            {"flux": s.flux, "duration": s.duration} for s in req.segments
        ],
    }
    import json

    try:
        proc = subprocess.run(
            [SOLVER_BIN],
            input=json.dumps(payload).encode("utf-8"),
            capture_output=True,
            timeout=600,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="求解器执行超时（>600s）")
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"求解器启动失败：{exc}")

    if proc.returncode != 0:
        detail = proc.stdout.decode("utf-8", errors="replace") or proc.stderr.decode(
            "utf-8", errors="replace"
        )
        raise HTTPException(status_code=400, detail=f"求解器返回错误：{detail}")

    try:
        result = json.loads(proc.stdout.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail=f"求解器输出解析失败：{exc}")

    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return PlatingResponse(**result)
