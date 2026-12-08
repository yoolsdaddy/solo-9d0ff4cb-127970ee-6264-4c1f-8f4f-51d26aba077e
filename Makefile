# 停镀再上电实镀量求解器构建入口
CXX ?= g++
CXXFLAGS := -std=c++17 -Wall -Wextra -Wpedantic
BUILD := build
SRC := cpp/plating_solver.cpp

.PHONY: all release asan ubsan sanitizers clean run test

all: release asan ubsan

release: $(BUILD)/plating_solver

# 独立构建两个 sanitizer 二进制：本容器 vm.overcommit_memory=0 下，
# ASan+UBSan 组合运行时的信号/影子内存处理会自身崩溃（只输出
# DEADLYSIGNAL 洪水、无任何 ERROR 报告），而两个独立运行时均正常。
# 分建可在该环境下获得完整的内存与未定义行为检测覆盖。
asan: $(BUILD)/plating_solver_asan

ubsan: $(BUILD)/plating_solver_ubsan

sanitizers: asan ubsan

$(BUILD):
	mkdir -p $(BUILD)

$(BUILD)/plating_solver: $(SRC) | $(BUILD)
	$(CXX) $(CXXFLAGS) -O2 -DNDEBUG -o $@ $<

$(BUILD)/plating_solver_asan: $(SRC) | $(BUILD)
	$(CXX) $(CXXFLAGS) -O1 -g -fsanitize=address \
		-fno-omit-frame-pointer -o $@ $<

$(BUILD)/plating_solver_ubsan: $(SRC) | $(BUILD)
	$(CXX) $(CXXFLAGS) -O1 -g -fsanitize=undefined \
		-fno-omit-frame-pointer -o $@ $<

# 本地启动 FastAPI（使用仓库内 venv）
run: release
	PLATING_SOLVER_BIN=$(PWD)/$(BUILD)/plating_solver \
	  .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000

# ASan/UBSan 关键工况自测（两个独立二进制）
test: sanitizers
	bash scripts/asan_smoke.sh

clean:
	rm -rf $(BUILD)
