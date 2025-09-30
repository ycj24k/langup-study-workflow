#!/usr/bin/env python3
"""
课程视频管理系统启动脚本
"""
import sys
import os

# 添加src目录到Python路径
current_dir = os.path.dirname(os.path.abspath(__file__))
src_dir = os.path.join(current_dir, 'src')
sys.path.insert(0, src_dir)

# 创建必要的目录
os.makedirs('data', exist_ok=True)
os.makedirs('temp', exist_ok=True)
os.makedirs('data/cache', exist_ok=True)
os.makedirs('data/cache/thumbnails', exist_ok=True)

if __name__ == "__main__":
    try:
        from src.main import main
        main()
    except ImportError as e:
        print(f"导入错误: {e}")
        print("请确保已安装所有依赖包: pip install -r requirements.txt")
        sys.exit(1)
    except Exception as e:
        print(f"程序启动失败: {e}")
        sys.exit(1)
