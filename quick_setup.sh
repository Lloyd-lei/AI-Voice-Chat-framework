#!/bin/bash
# ChaCha Voice 快速设置脚本
# 基于你现有的MVC代码进行最小化设置

echo "🎤 ChaCha Voice 快速设置"
echo "======================="

# 检查Python
if ! command -v python3 &> /dev/null; then
    echo "❌ 需要安装Python 3"
    exit 1
fi

echo "✅ Python 3 已安装"

# 安装依赖
echo "📦 安装依赖..."
pip3 install -r requirements.txt

echo "📁 创建必要目录..."
mkdir -p logs audio_cache config

echo "⚙️ 复制环境配置..."
if [ ! -f ".env" ]; then
    cp env.example .env
    echo "📝 已创建 .env 文件，请编辑其中的API密钥"
fi

echo ""
echo "🎉 设置完成！"
echo ""
echo "使用方法："
echo "1. 编辑 .env 文件，填入你的API密钥"
echo "2. 运行: python3 main.py"
echo "   或者: python3 fast_voice_chat.py (原版)"
echo ""
echo "Conda环境 (可选):"
echo "conda env create -f environment.yml"
echo "conda activate chacha-voice"
echo ""
echo "Docker运行 (可选):"
echo "docker-compose up" 