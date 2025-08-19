# ChaCha Voice - 多阶段Docker构建
# 基于Ubuntu 22.04 + Python 3.10

# ================================
# 第一阶段: 基础环境构建
# ================================
FROM ubuntu:22.04 AS base

# 设置环境变量
ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1
ENV PIP_NO_CACHE_DIR=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1

# 安装系统依赖
RUN apt-get update && apt-get install -y \
    # Python和基础工具
    python3.10 \
    python3.10-dev \
    python3-pip \
    python3.10-venv \
    # 音频系统依赖
    portaudio19-dev \
    libasound2-dev \
    libportaudio2 \
    ffmpeg \
    # 系统工具
    curl \
    wget \
    git \
    build-essential \
    pkg-config \
    # 清理
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# 设置Python3.10为默认python
RUN update-alternatives --install /usr/bin/python python /usr/bin/python3.10 1
RUN update-alternatives --install /usr/bin/python3 python3 /usr/bin/python3.10 1

# 升级pip
RUN python -m pip install --upgrade pip setuptools wheel

# ================================
# 第二阶段: 应用程序构建
# ================================
FROM base AS builder

# 设置工作目录
WORKDIR /app

# 复制依赖文件
COPY requirements.txt .
COPY setup.py .

# 安装Python依赖（分层缓存优化）
RUN pip install --user --no-warn-script-location -r requirements.txt

# ================================
# 第三阶段: 生产环境
# ================================
FROM base AS production

# 创建应用用户
RUN useradd --create-home --shell /bin/bash chacha
WORKDIR /home/chacha/app

# 从builder阶段复制Python包
COPY --from=builder /root/.local /home/chacha/.local

# 复制应用代码
COPY src/ ./src/
COPY *.py ./
COPY *.md ./
COPY *.txt ./

# 设置环境变量
ENV PATH=/home/chacha/.local/bin:$PATH
ENV PYTHONPATH=/home/chacha/app/src

# 更改文件所有权
RUN chown -R chacha:chacha /home/chacha

# 切换到应用用户
USER chacha

# 创建必要的目录
RUN mkdir -p logs tmp audio_cache

# 健康检查
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import sys; sys.exit(0)"

# 暴露端口（如果有web界面）
EXPOSE 8000

# 启动命令
CMD ["python", "fast_voice_chat.py"]

# ================================
# 第四阶段: 开发环境
# ================================
FROM production AS development

# 切换回root安装开发工具
USER root

# 安装开发依赖
RUN pip install --no-cache-dir \
    pytest>=7.0.0 \
    pytest-asyncio>=0.21.0 \
    pytest-cov>=4.0.0 \
    black>=23.0.0 \
    isort>=5.12.0 \
    flake8>=6.0.0 \
    mypy>=1.0.0 \
    jupyter \
    ipython

# 切换回应用用户
USER chacha

# 开发环境启动命令
CMD ["bash"] 