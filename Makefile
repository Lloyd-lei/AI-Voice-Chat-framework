# ChaCha Voice - Makefile
# 提供常用的开发、测试和部署命令

.PHONY: help install install-dev test test-coverage lint format clean build docker docker-dev run docs setup

# 默认目标
.DEFAULT_GOAL := help

# 颜色定义
BLUE = \033[0;34m
GREEN = \033[0;32m
YELLOW = \033[1;33m
RED = \033[0;31m
NC = \033[0m # No Color

# 项目信息
PROJECT_NAME = chacha-voice
PYTHON = python3
PIP = pip3
VENV_DIR = venv
SRC_DIR = src
TEST_DIR = tests

# 帮助信息
help: ## 显示帮助信息
	@echo "$(BLUE)ChaCha Voice - 开发命令$(NC)"
	@echo "================================"
	@echo ""
	@echo "$(GREEN)安装和设置:$(NC)"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | grep -E "(install|setup)" | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(YELLOW)%-15s$(NC) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(GREEN)开发和测试:$(NC)"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | grep -E "(test|lint|format|run)" | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(YELLOW)%-15s$(NC) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(GREEN)构建和部署:$(NC)"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | grep -E "(build|docker|clean)" | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(YELLOW)%-15s$(NC) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(GREEN)文档:$(NC)"
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | grep -E "(docs)" | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(YELLOW)%-15s$(NC) %s\n", $$1, $$2}'

# ================================
# 安装和设置
# ================================

setup: ## 自动设置开发环境
	@echo "$(BLUE)🚀 设置 ChaCha Voice 开发环境...$(NC)"
	@chmod +x scripts/setup.sh
	@./scripts/setup.sh

install: ## 安装生产依赖
	@echo "$(BLUE)📦 安装生产依赖...$(NC)"
	$(PIP) install -r requirements.txt

install-dev: ## 安装开发依赖
	@echo "$(BLUE)🛠️  安装开发依赖...$(NC)"
	$(PIP) install -e ".[dev]"
	@echo "$(GREEN)✅ 开发依赖安装完成$(NC)"

install-conda: ## 使用 Conda 安装环境
	@echo "$(BLUE)🐍 创建 Conda 环境...$(NC)"
	conda env create -f environment.yml
	@echo "$(GREEN)✅ Conda 环境创建完成，使用: conda activate chacha-voice$(NC)"

# ================================
# 开发和测试
# ================================

test: ## 运行所有测试
	@echo "$(BLUE)🧪 运行测试...$(NC)"
	pytest $(TEST_DIR) -v

test-coverage: ## 运行测试并生成覆盖率报告
	@echo "$(BLUE)📊 运行测试覆盖率分析...$(NC)"
	pytest $(TEST_DIR) --cov=$(SRC_DIR) --cov-report=html --cov-report=term-missing

test-integration: ## 运行集成测试
	@echo "$(BLUE)🔗 运行集成测试...$(NC)"
	pytest $(TEST_DIR) -m integration -v

test-unit: ## 运行单元测试
	@echo "$(BLUE)⚙️  运行单元测试...$(NC)"
	pytest $(TEST_DIR) -m unit -v

lint: ## 运行代码检查
	@echo "$(BLUE)🔍 运行代码检查...$(NC)"
	flake8 $(SRC_DIR) $(TEST_DIR)
	mypy $(SRC_DIR)
	@echo "$(GREEN)✅ 代码检查完成$(NC)"

format: ## 格式化代码
	@echo "$(BLUE)🎨 格式化代码...$(NC)"
	black $(SRC_DIR) $(TEST_DIR)
	isort $(SRC_DIR) $(TEST_DIR)
	@echo "$(GREEN)✅ 代码格式化完成$(NC)"

format-check: ## 检查代码格式
	@echo "$(BLUE)📝 检查代码格式...$(NC)"
	black --check $(SRC_DIR) $(TEST_DIR)
	isort --check-only $(SRC_DIR) $(TEST_DIR)

pre-commit: ## 运行 pre-commit 检查
	@echo "$(BLUE)🔧 运行 pre-commit 检查...$(NC)"
	pre-commit run --all-files

run: ## 运行应用程序
	@echo "$(BLUE)🎤 启动 ChaCha Voice...$(NC)"
	$(PYTHON) -m chacha_voice.cli

run-dev: ## 开发模式运行
	@echo "$(BLUE)🛠️  开发模式启动...$(NC)"
	$(PYTHON) -m chacha_voice.cli --debug --log-level DEBUG

run-legacy: ## 运行原始版本
	@echo "$(BLUE)🕰️  运行原始版本...$(NC)"
	$(PYTHON) fast_voice_chat.py

# ================================
# 构建和部署
# ================================

build: ## 构建 Python 包
	@echo "$(BLUE)📦 构建 Python 包...$(NC)"
	$(PYTHON) -m build
	@echo "$(GREEN)✅ 构建完成，输出在 dist/ 目录$(NC)"

build-wheel: ## 构建 wheel 包
	@echo "$(BLUE)⚙️  构建 wheel 包...$(NC)"
	$(PYTHON) setup.py bdist_wheel

install-local: build ## 本地安装构建的包
	@echo "$(BLUE)🔧 本地安装包...$(NC)"
	$(PIP) install dist/*.whl --force-reinstall

docker: ## 构建 Docker 镜像
	@echo "$(BLUE)🐳 构建 Docker 镜像...$(NC)"
	docker build -t $(PROJECT_NAME):latest .
	@echo "$(GREEN)✅ Docker 镜像构建完成$(NC)"

docker-dev: ## 构建开发版 Docker 镜像
	@echo "$(BLUE)🛠️  构建开发版 Docker 镜像...$(NC)"
	docker build --target development -t $(PROJECT_NAME):dev .
	@echo "$(GREEN)✅ 开发版 Docker 镜像构建完成$(NC)"

docker-run: ## 运行 Docker 容器
	@echo "$(BLUE)🚀 运行 Docker 容器...$(NC)"
	docker run --rm -it \
		--device /dev/snd:/dev/snd \
		--group-add audio \
		-v $(PWD)/logs:/home/chacha/app/logs \
		-v $(PWD)/audio_cache:/home/chacha/app/audio_cache \
		$(PROJECT_NAME):latest

docker-compose-up: ## 使用 Docker Compose 启动
	@echo "$(BLUE)🐳 使用 Docker Compose 启动...$(NC)"
	docker-compose up

docker-compose-dev: ## 开发模式 Docker Compose
	@echo "$(BLUE)🛠️  开发模式 Docker Compose...$(NC)"
	docker-compose --profile dev up

docker-compose-down: ## 停止 Docker Compose
	@echo "$(BLUE)⏹️  停止 Docker Compose...$(NC)"
	docker-compose down

# ================================
# 清理
# ================================

clean: ## 清理构建文件
	@echo "$(BLUE)🧹 清理构建文件...$(NC)"
	rm -rf build/
	rm -rf dist/
	rm -rf *.egg-info/
	rm -rf .pytest_cache/
	rm -rf htmlcov/
	rm -rf .coverage
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	@echo "$(GREEN)✅ 清理完成$(NC)"

clean-docker: ## 清理 Docker 资源
	@echo "$(BLUE)🐳 清理 Docker 资源...$(NC)"
	docker system prune -f
	docker volume prune -f

clean-all: clean clean-docker ## 清理所有文件
	@echo "$(BLUE)🗑️  全面清理...$(NC)"
	rm -rf $(VENV_DIR)/
	@echo "$(GREEN)✅ 全面清理完成$(NC)"

# ================================
# 文档
# ================================

docs: ## 生成文档
	@echo "$(BLUE)📚 生成文档...$(NC)"
	cd docs && make html
	@echo "$(GREEN)✅ 文档生成完成，查看: docs/_build/html/index.html$(NC)"

docs-serve: ## 启动文档服务器
	@echo "$(BLUE)🌐 启动文档服务器...$(NC)"
	cd docs/_build/html && $(PYTHON) -m http.server 8080

docs-clean: ## 清理文档
	@echo "$(BLUE)🧹 清理文档...$(NC)"
	cd docs && make clean

# ================================
# 实用工具
# ================================

list-devices: ## 列出音频设备
	@echo "$(BLUE)🎧 列出音频设备...$(NC)"
	$(PYTHON) -m chacha_voice.cli --list-devices

generate-config: ## 生成默认配置文件
	@echo "$(BLUE)⚙️  生成默认配置文件...$(NC)"
	$(PYTHON) -m chacha_voice.cli --generate-config config/default.json

check-deps: ## 检查依赖版本
	@echo "$(BLUE)🔍 检查依赖版本...$(NC)"
	$(PIP) list | grep -E "(torch|transformers|whisper|librosa|pyaudio|edge-tts)"

update-deps: ## 更新依赖
	@echo "$(BLUE)⬆️  更新依赖...$(NC)"
	$(PIP) install --upgrade -r requirements.txt

# ================================
# 开发工作流
# ================================

dev-check: format lint test ## 开发检查 (格式化 + 检查 + 测试)
	@echo "$(GREEN)✅ 开发检查全部通过$(NC)"

ci-check: format-check lint test-coverage ## CI 检查 (不修改文件)
	@echo "$(GREEN)✅ CI 检查全部通过$(NC)"

release-check: clean build test ## 发布前检查
	@echo "$(GREEN)✅ 发布检查全部通过$(NC)"

# ================================
# 调试和诊断
# ================================

debug-audio: ## 调试音频设备
	@echo "$(BLUE)🔊 调试音频设备...$(NC)"
	$(PYTHON) -c "
import pyaudio
p = pyaudio.PyAudio()
print(f'PyAudio 版本: {pyaudio.__version__}')
print(f'设备数量: {p.get_device_count()}')
for i in range(p.get_device_count()):
    info = p.get_device_info_by_index(i)
    print(f'设备 {i}: {info[\"name\"]} (输入: {info[\"maxInputChannels\"]}, 输出: {info[\"maxOutputChannels\"]})')
p.terminate()
"

debug-gpu: ## 检查 GPU 支持
	@echo "$(BLUE)🚀 检查 GPU 支持...$(NC)"
	$(PYTHON) -c "
import torch
print(f'PyTorch 版本: {torch.__version__}')
print(f'CUDA 可用: {torch.cuda.is_available()}')
if torch.cuda.is_available():
    print(f'CUDA 版本: {torch.version.cuda}')
    print(f'GPU 设备数量: {torch.cuda.device_count()}')
    for i in range(torch.cuda.device_count()):
        print(f'GPU {i}: {torch.cuda.get_device_name(i)}')
print(f'MPS 可用: {torch.backends.mps.is_available() if hasattr(torch.backends, \"mps\") else False}')
"

# ================================
# 监控和性能
# ================================

benchmark: ## 运行性能基准测试
	@echo "$(BLUE)⚡ 运行性能基准测试...$(NC)"
	pytest $(TEST_DIR) -m benchmark --benchmark-only

profile: ## 运行性能分析
	@echo "$(BLUE)📊 运行性能分析...$(NC)"
	$(PYTHON) -m cProfile -o profile.stats -m chacha_voice.cli --help
	@echo "$(GREEN)✅ 性能分析文件: profile.stats$(NC)" 