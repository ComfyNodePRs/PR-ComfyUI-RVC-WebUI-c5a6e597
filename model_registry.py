"""模型注册表：扫描 RVC .pth 声音模型和 FAISS .index 文件"""

import os
import json
import logging

logger = logging.getLogger("ComfyUI-RVC-WebUI")

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
_JS_DIR = os.path.join(_THIS_DIR, "js")
_MODEL_DATA_JSON = os.path.join(_JS_DIR, "model_data.json")

_cache = {"models": [], "indices": []}

# ── 文件系统扫描 ──

def _scan_filesystem() -> dict:
    """扫描 RVC 声音模型和索引文件。返回 {"models": [...], "indices": [...]}"""
    from .config_manager import get_rvc_root

    try:
        rvc_root = get_rvc_root()
    except RuntimeError:
        return {"models": [], "indices": []}

    weight_dir = os.path.join(rvc_root, "assets", "weights")
    log_dir = os.path.join(rvc_root, "logs")
    outside_idx_dir = os.path.join(rvc_root, "assets", "indices")

    models = []
    indices = []

    # Phase 1: 扫描 .pth 模型文件（排除 D_* 和 G_* 训练检查点）
    if os.path.isdir(weight_dir):
        for fname in sorted(os.listdir(weight_dir)):
            if not fname.endswith(".pth"):
                continue
            if fname.startswith("D_") or fname.startswith("G_"):
                continue
            model_path = os.path.join(weight_dir, fname)
            display_name = os.path.splitext(fname)[0]
            models.append({
                "display_name": display_name,
                "model_name": fname,         # RVC 的 vc.get_vc() 需要的文件名
                "model_path": model_path,
            })

    # Phase 2: 扫描所有 .index 文件
    for search_root in [outside_idx_dir, log_dir]:
        if not os.path.isdir(search_root):
            continue
        for dirpath, _, filenames in os.walk(search_root):
            for fn in filenames:
                if fn.endswith(".index"):
                    idx_path = os.path.join(dirpath, fn)
                    # 用相对于 rvc_root 的路径作为显示名
                    rel_path = os.path.relpath(idx_path, rvc_root)
                    indices.append({
                        "display_name": rel_path.replace("\\", "/"),
                        "index_path": idx_path,
                        "filename": fn,
                    })

    indices.sort(key=lambda x: x["display_name"])

    # Phase 3: 收集所有索引的显示名（不做模型匹配，全部列出供用户选择）
    all_index_names = ["auto", "none"] + [idx["display_name"] for idx in indices]

    return {"models": models, "indices": indices, "all_index_names": all_index_names}


def refresh() -> bool:
    """重新扫描并更新缓存 + js/model_data.json"""
    global _cache
    try:
        data = _scan_filesystem()
        _cache = data

        # 写入前端数据文件
        all_data = {
            "models": {},
            "all_index_names": data.get("all_index_names", ["auto", "none"]),
        }
        for m in data.get("models", []):
            all_data["models"][m["display_name"]] = {
                "model_name": m["model_name"],
                "model_path": m["model_path"],
            }
        os.makedirs(_JS_DIR, exist_ok=True)
        with open(_MODEL_DATA_JSON, "w", encoding="utf-8") as f:
            json.dump(all_data, f, ensure_ascii=False)

        logger.info(f"模型刷新: {len(data.get('models', []))} 个声音模型, "
                    f"{len(data.get('indices', []))} 个索引文件")
        return True
    except Exception as e:
        logger.warning(f"模型刷新失败: {e}")
        # 尝试加载缓存数据
        if os.path.isfile(_MODEL_DATA_JSON):
            try:
                with open(_MODEL_DATA_JSON, "r", encoding="utf-8") as f:
                    all_data = json.load(f)
                models_data = all_data.get("models", all_data)
                _cache["models"] = [
                    {"display_name": k, "model_name": v.get("model_name", k + ".pth"),
                     "model_path": v.get("model_path", "")}
                    for k, v in models_data.items()
                ]
                _cache["all_index_names"] = all_data.get("all_index_names", ["auto", "none"])
            except Exception:
                pass
        return False


# 导入时自动刷新
_refreshed = False
try:
    _refreshed = refresh()
except Exception:
    pass


# ── 公共 API ──

def get_model_names() -> list[str]:
    """返回声音模型显示名列表"""
    names = [m["display_name"] for m in _cache.get("models", [])]
    return names


def get_index_names() -> list[str]:
    """返回所有索引选项列表：["auto", "none", ...所有扫描到的索引显示名...]"""
    names = _cache.get("all_index_names", ["auto", "none"])
    return names


def get_model_info(display_name: str) -> dict | None:
    """按显示名称查找模型元数据"""
    for m in _cache.get("models", []):
        if m["display_name"] == display_name:
            return dict(m)
    return None


def get_index_info(display_name: str) -> dict | None:
    """按显示名称查找索引元数据"""
    for idx in _cache.get("indices", []):
        if idx["display_name"] == display_name:
            return dict(idx)
    return None


def ensure_init():
    """确保模型数据已加载（首次失败时重试）"""
    global _refreshed
    if not _refreshed:
        refresh()
        _refreshed = True
