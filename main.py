#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ChaCha Voice 主入口文件
向后兼容原始的fast_voice_chat.py使用方式
"""

import asyncio
import sys
import os

# 添加src目录到路径，支持直接运行
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from chacha_voice.core import VoiceChat

async def main():
    """主函数 - 保持原有的简单启动方式"""
    chat = VoiceChat()
    
    if await chat.initialize():
        await chat.run()
    
    print("👋 再见！")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 程序退出") 