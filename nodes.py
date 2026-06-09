"""ComfyUI 节点定义：RVCConvert — RVC 声音变声节点 (V3 API)"""

import json
import os
import subprocess
import tempfile
import logging

from comfy_api.latest import io

logger = logging.getLogger("ComfyUI-RVC-WebUI")

# ── 延迟导入（避免循环引用）──
from . import model_registry
from .audio_utils import audio_to_temp_wav, read_wav_to_audio, cleanup_temp_dir
from .config_manager import get_python_exe, get_rvc_root


# ── 索引路径解析 ──

def _resolve_index(index_choice: str) -> str:
    """将 COMBO 选择解析为索引路径。

    "auto"   → "__auto__"（由 infer_worker 自动匹配）
    "none"   → "__none__"（不使用索引）
    具体索引 → 返回绝对路径
    """
    if index_choice == "auto":
        return "__auto__"
    if index_choice == "none":
        return "__none__"

    idx_info = model_registry.get_index_info(index_choice)
    if idx_info:
        return idx_info["index_path"]

    # 后备：如果 display_name 恰好是有效路径
    if os.path.isfile(index_choice):
        return index_choice

    return "__none__"


# ═══════════════════════════════════════════════
# 节点：RVCConvert
# ═══════════════════════════════════════════════

class RVCConvert(io.ComfyNode):
    """RVC 声音变声节点：输入音频 → RVC 模型变声 → 输出音频"""

    @classmethod
    def define_schema(cls):
        # 确保模型数据已加载
        model_registry.ensure_init()

        models = model_registry.get_model_names()
        if not models:
            models = ["-- 请先配置 config.json --"]

        indices = model_registry.get_index_names()  # ["auto", "none", ...]
        if not indices:
            indices = ["auto", "none"]

        return io.Schema(
            node_id="RVCConvert",
            display_name="RVC Voice Convert",
            category="audio/voice_conversion",
            description="使用 RVC (Retrieval-based Voice Conversion) 进行 AI 声音变声",
            inputs=[
                io.Audio.Input("audio", tooltip="输入要转换的音频"),

                io.Combo.Input("model_name",
                    options=models,
                    default=models[0],
                    tooltip="RVC 声音模型（.pth 文件）",
                ),

                io.Combo.Input("index_path",
                    options=indices,
                    default="auto",
                    tooltip="FAISS 索引文件（auto=自动匹配, none=不使用索引）",
                ),

                io.Int.Input("f0_up_key",
                    default=0, min=-24, max=24, step=1,
                    tooltip="音高偏移（半音），+12=升高一个八度，-12=降低一个八度",
                ),

                io.Combo.Input("f0_method",
                    options=["harvest", "pm", "crepe", "rmvpe"],
                    default="rmvpe",
                    tooltip="音高提取算法：rmvpe(推荐/效果最好) / pm(最快) / harvest(低音好) / crepe(效果好)",
                ),

                io.Float.Input("index_rate",
                    default=0.75, min=0.0, max=1.0, step=0.01,
                    tooltip="索引特征混合比率（0=不使用索引, 1=完全使用索引）",
                ),

                io.Int.Input("filter_radius",
                    default=3, min=0, max=7, step=1,
                    tooltip="音高中值滤波半径（0=禁用, ≥3=启用）",
                ),

                io.Int.Input("resample_sr",
                    default=0, min=0, max=48000, step=1,
                    tooltip="输出重采样率（0=使用模型原始采样率）",
                ),

                io.Float.Input("rms_mix_rate",
                    default=0.25, min=0.0, max=1.0, step=0.01,
                    tooltip="RMS 音量包络混合（0=匹配输入音量包络, 1=保留输出音量包络）",
                ),

                io.Float.Input("protect",
                    default=0.33, min=0.0, max=0.5, step=0.01,
                    tooltip="清辅音保护（0=最大保护, 0.5=不保护）",
                ),

                io.Combo.Input("device",
                    options=["auto", "cuda", "cpu"],
                    default="auto",
                    tooltip="推理设备（auto=自动检测 CUDA）",
                ),
            ],
            outputs=[
                io.Audio.Output(display_name="audio"),
                io.String.Output(display_name="info"),
            ],
        )

    @classmethod
    def execute(cls, audio, model_name, index_path, f0_up_key, f0_method,
                index_rate, filter_radius, resample_sr, rms_mix_rate,
                protect, device):
        # ── 1. 解析模型信息 ──
        model_info = model_registry.get_model_info(model_name)
        if not model_info:
            raise ValueError(f"未找到模型: {model_name}")

        model_filename = model_info["model_name"]  # 例如 "kikiV1.pth"

        # ── 2. 解析索引路径 ──
        rvc_index = _resolve_index(index_path)

        # ── 3. 临时目录 + 写输入 WAV ──
        tmp_dir = tempfile.mkdtemp(prefix="rvc_")
        try:
            input_wav = os.path.join(tmp_dir, "input.wav")
            output_wav = os.path.join(tmp_dir, "output.wav")
            audio_to_temp_wav(audio, input_wav)

            # ── 4. 构建子进程命令 ──
            worker = os.path.join(os.path.dirname(__file__), "infer_worker.py")
            python_exe = get_python_exe()
            rvc_root = get_rvc_root()

            cmd = [
                python_exe, "-u", worker,
                "--action", "convert",
                "--model_name", model_filename,
                "--input_wav", input_wav,
                "--output_wav", output_wav,
                "--f0_up_key", str(f0_up_key),
                "--f0_method", f0_method,
                "--index_path", rvc_index,
                "--index_rate", str(index_rate),
                "--filter_radius", str(filter_radius),
                "--resample_sr", str(resample_sr),
                "--rms_mix_rate", str(rms_mix_rate),
                "--protect", str(protect),
                "--device", device,
                "--rvc_root", rvc_root,
            ]

            logger.info(f"RVC 推理开始: model={model_filename}, method={f0_method}")

            # ── 5. 执行子进程 ──
            result = subprocess.run(
                cmd,
                cwd=rvc_root,
                capture_output=True, text=True, timeout=600,
            )

            # ── 6. 检查错误 ──
            manifest_path = os.path.join(tmp_dir, "manifest.json")
            error_file = os.path.join(tmp_dir, "error.txt")

            if not os.path.exists(manifest_path):
                err_msg = ""
                if os.path.exists(error_file):
                    with open(error_file, "r", encoding="utf-8") as f:
                        err_msg = f.read()
                else:
                    err_msg = (
                        f"stdout: {result.stdout[:500]}\n"
                        f"stderr: {result.stderr[:500]}"
                    )
                raise RuntimeError(
                    f"RVC 推理失败 (code={result.returncode}):\n{err_msg}"
                )

            # ── 7. 读取结果 ──
            with open(manifest_path, "r", encoding="utf-8") as f:
                manifest = json.load(f)

            audio_out = read_wav_to_audio(output_wav)
            info = manifest.get("info", "转换完成")

            logger.info(f"RVC 推理完成: {info.split(chr(10))[0]}")

            return io.NodeOutput(audio_out, info)

        finally:
            cleanup_temp_dir(tmp_dir)
