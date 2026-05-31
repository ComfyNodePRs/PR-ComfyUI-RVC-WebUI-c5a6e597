"""ComfyUI-RVC-WebUI: RVC 声音变声节点

通过调用外部 RVC 便携环境实现 AI 声音变声。
"""

from typing_extensions import override
from comfy_api.latest import ComfyExtension, io

from .nodes import RVCConvert

# ComfyUI 前端扩展目录
WEB_DIRECTORY = "./js"


class RVCExtension(ComfyExtension):
    @override
    async def get_node_list(self) -> list[type[io.ComfyNode]]:
        return [RVCConvert]

    @override
    async def on_load(self):
        import logging
        logger = logging.getLogger("ComfyUI-RVC-WebUI")
        try:
            from .model_registry import ensure_init
            ensure_init()
            from .model_registry import get_model_names
            models = get_model_names()
            logger.info(f"RVC-WebUI 已加载，发现 {len(models)} 个声音模型")
        except Exception as e:
            logger.warning(f"RVC-WebUI 加载时模型发现失败: {e}")


async def comfy_entrypoint() -> RVCExtension:
    return RVCExtension()
