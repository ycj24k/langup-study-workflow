@echo off
REM 使用指定 conda 环境运行（无需手动激活终端环境）

set ENV_NAME=py38

REM 升级 pip（可选）
conda run -n %ENV_NAME% python -m pip install -U pip

REM 安装依赖
conda run -n %ENV_NAME% pip install -r requirements.txt

REM 导入自检
conda run -n %ENV_NAME% python -c "import src.main; print('IMPORT_OK')"

REM 启动程序
conda run -n %ENV_NAME% python run.py


