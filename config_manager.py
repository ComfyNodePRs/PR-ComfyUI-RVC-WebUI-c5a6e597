"""配置管理：读取 config.json，解析 rvc_root 和 python_env"""
import os
import json
import shutil
import platform
import logging

logger = logging.getLogger("ComfyUI-RVC-WebUI")

CONFIG_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
EXAMPLE_FILE = os.path.join(CONFIG_DIR, "config.json.example")

_config = None


def _ensure_config() -> dict:
    """加载配置（带缓存）；首次运行从 .example 复制"""
    global _config
    if _config is not None:
        return _config
    if not os.path.exists(CONFIG_FILE):
        if os.path.exists(EXAMPLE_FILE):
            shutil.copy(EXAMPLE_FILE, CONFIG_FILE)
            logger.info(f"已从模板创建配置文件: {CONFIG_FILE}")
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            _config = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        logger.warning(f"配置文件加载失败: {e}，使用空配置")
        _config = {}
    return _config


def get_rvc_root() -> str:
    """获取 RVC 便携包根目录"""
    cfg = _ensure_config()
    root = cfg.get("rvc_root", "").strip()
    if not root:
        raise RuntimeError(
            "config.json 中 rvc_root 未设置。\n"
            "请编辑 custom_nodes/ComfyUI-RVC-WebUI/config.json，\n"
            "将 rvc_root 指向你的 RVC 便携包安装目录。"
        )
    if not os.path.isdir(root):
        raise RuntimeError(
            f"RVC 根目录不存在: {root}\n"
            "请检查 config.json 中的 rvc_root 设置。"
        )
    return os.path.abspath(root)


def get_python_exe() -> str:
    """获取 RVC 便携包自带的 Python 解释器路径

    Priority:
      1. 用户在 config.json 中自定义的 python_env
      2. 默认: rvc_root/runtime/python.exe (Windows) 或 runtime/bin/python3 (Linux)
    """
    cfg = _ensure_config()
    env_path = cfg.get("python_env", "").strip()

    if env_path:
        if not os.path.isabs(env_path):
            env_dir = os.path.join(get_rvc_root(), env_path)
        else:
            env_dir = env_path
    else:
        env_dir = os.path.join(get_rvc_root(), "runtime")

    if platform.system() == "Windows":
        candidates = [
            os.path.join(env_dir, "python.exe"),
            os.path.join(env_dir, "Scripts", "python.exe"),
        ]
    else:
        candidates = [
            os.path.join(env_dir, "bin", "python3"),
            os.path.join(env_dir, "bin", "python"),
        ]

    for c in candidates:
        if os.path.isfile(c):
            return c

    searched = "\n  ".join(candidates)
    raise RuntimeError(
        f"RVC Python 解释器未找到，已搜索:\n  {searched}\n"
        "请检查 config.json 中的 python_env 设置，\n"
        "或确认 RVC 便携包中自带了 runtime 环境。"
    )


def validate_config() -> list[str]:
    """验证配置，返回错误列表"""
    errors = []
    try:
        root = get_rvc_root()
    except RuntimeError as e:
        errors.append(str(e))
        return errors

    # 检查关键 RVC 子目录/文件
    checks = [
        ("assets/weights", "声音模型目录"),
        ("infer/modules/vc/modules.py", "VC 推理模块"),
        ("configs/config.py", "RVC Config 模块"),
    ]
    for subpath, desc in checks:
        if not os.path.exists(os.path.join(root, subpath)):
            errors.append(f"RVC 根目录缺少{desc}: {os.path.join(root, subpath)}")

    # 测试 Python 解释器
    try:
        py_exe = get_python_exe()
        import subprocess
        result = subprocess.run(
            [py_exe, "--version"],
            capture_output=True, text=True, timeout=10
        )
        if result.returncode != 0:
            errors.append(f"Python 解释器启动失败: {py_exe}")
    except RuntimeError as e:
        errors.append(str(e))
    except Exception as e:
        errors.append(f"Python 环境验证失败: {e}")

    return errors
