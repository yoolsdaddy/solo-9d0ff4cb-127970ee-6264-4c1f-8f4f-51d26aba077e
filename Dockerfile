# 停镀再上电实镀量试算服务
# 多阶段构建：先编译 C++ 求解器，再装入 Python 运行时。

FROM gcc:14-bookworm AS builder
WORKDIR /build
COPY cpp/ ./cpp/
# 发布版：标准优化、断言关闭、静态链接 libstdc++/gcc 以便第二阶段用精简镜像
RUN g++ -std=c++17 -O2 -DNDEBUG -Wall -Wextra -Wpedantic \
        -static-libstdc++ -static-libgcc \
        -o plating_solver cpp/plating_solver.cpp

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PLATING_SOLVER_BIN=/app/build/plating_solver
WORKDIR /app

# 先装依赖（利用层缓存）
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# 应用代码与预编译求解器
COPY app/ ./app/
COPY --from=builder /build/plating_solver ./build/plating_solver
RUN chmod +x ./build/plating_solver

EXPOSE 8000
# 容器内单进程 uvicorn；8192 格为 CPU 密集型子进程，无需多 worker
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
