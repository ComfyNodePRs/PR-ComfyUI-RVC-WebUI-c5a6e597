#!/usr/bin/env python3
"""RVC 推理工作器 — 在 RVC 便携 Python 环境中运行。

Actions:
  --action convert     执行声音转换 (vc_single)
  --action list_models 列出可用声音模型和索引文件
"""

import argparse
import json
import os
import sys
import traceback


def setup_env(rvc_root: str):
    """初始化 RVC 环境：sys.path, 工作目录, .env 加载"""
    if rvc_root and os.path.isdir(rvc_root):
        if rvc_root not in sys.path:
            sys.path.insert(0, rvc_root)
        os.chdir(rvc_root)

    # 加载 .env (weight_root, index_root 等)
    try:
        from dotenv import load_dotenv
        env_file = os.path.join(rvc_root, ".env")
        load_dotenv(dotenv_path=env_file, override=True)
    except ImportError:
        # 回退默认值
        os.environ.setdefault("weight_root", "assets/weights")
        os.environ.setdefault("index_root", "logs")
        os.environ.setdefault("outside_index_root", "assets/indices")
        os.environ.setdefault("rmvpe_root", "assets/rmvpe")
        os.environ.setdefault("weight_uvr5_root", "assets/uvr5_weights")


def run_convert(args):
    """执行声音转换：加载模型 → vc_single() → 写入输出"""
    setup_env(args.rvc_root)

    # ── 关键：重置 sys.argv 防止 Config.arg_parse() 解析我们的参数而报错 ──
    # Config.__init__ 会调用 arg_parse() 解析 --port --pycmd 等参数，
    # 但我们的 argv 包含 --action --model_name 等，必须清空
    sys.argv = [sys.argv[0]]

    from configs.config import Config
    from infer.modules.vc.modules import VC
    from scipy.io import wavfile

    # ── 1. 配置设备和精度 ──
    config = Config()
    if args.device == "cpu":
        config.device = "cpu"
        config.is_half = False
    elif args.device == "cuda":
        config.device = "cuda:0"
    # "auto" → 让 Config 自动检测

    # ── 2. 加载模型 ──
    vc = VC(config)
    vc.get_vc(args.model_name)

    # ── 3. 解析索引路径 ──
    if args.index_path == "__auto__":
        # 自动检测匹配的索引文件
        from infer.modules.vc.utils import get_index_path_from_model
        index_path = get_index_path_from_model(args.model_name)
        used_index = f"auto-detected: {index_path}" if index_path else "auto-detected: none found"
    elif args.index_path == "__none__":
        index_path = ""
        used_index = "none (disabled)"
    else:
        index_path = args.index_path
        used_index = index_path if index_path else "none"

    # ── 4. 运行推理 ──
    info_str, (tgt_sr, audio_opt) = vc.vc_single(
        sid=0,
        input_audio_path=args.input_wav,
        f0_up_key=int(args.f0_up_key),
        f0_file=None,
        f0_method=args.f0_method,
        file_index=index_path,
        file_index2=None,
        index_rate=float(args.index_rate),
        filter_radius=int(args.filter_radius),
        resample_sr=int(args.resample_sr),
        rms_mix_rate=float(args.rms_mix_rate),
        protect=float(args.protect),
    )

    if audio_opt is None:
        raise RuntimeError(f"转换失败: {info_str}")

    # ── 4. 写入输出 WAV ──
    os.makedirs(os.path.dirname(args.output_wav) or ".", exist_ok=True)
    wavfile.write(args.output_wav, tgt_sr, audio_opt)

    # ── 5. 写入清单文件 ──
    manifest = {
        "info": info_str,
        "sample_rate": tgt_sr,
        "output_file": args.output_wav,
        "model_name": args.model_name,
        "index_used": used_index,
    }
    manifest_path = os.path.join(os.path.dirname(args.output_wav) or ".", "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser(description="RVC-WebUI Worker")
    parser.add_argument("--action", default="convert", choices=["convert"])

    # convert 参数
    parser.add_argument("--model_name", default="")
    parser.add_argument("--input_wav", default="")
    parser.add_argument("--output_wav", default="")
    parser.add_argument("--f0_up_key", type=int, default=0)
    parser.add_argument("--f0_method", default="harvest")
    parser.add_argument("--index_path", default="")
    parser.add_argument("--index_rate", type=float, default=0.75)
    parser.add_argument("--filter_radius", type=int, default=3)
    parser.add_argument("--resample_sr", type=int, default=0)
    parser.add_argument("--rms_mix_rate", type=float, default=1.0)
    parser.add_argument("--protect", type=float, default=0.25)
    parser.add_argument("--device", default="auto")

    # 通用
    parser.add_argument("--rvc_root", default="")

    args = parser.parse_args()

    try:
        run_convert(args)
    except Exception as e:
        # 将错误信息写入临时目录
        output_dir = os.path.dirname(args.output_wav) if args.output_wav else os.getcwd()
        error_file = os.path.join(output_dir, "error.txt")
        os.makedirs(output_dir, exist_ok=True)
        with open(error_file, "w", encoding="utf-8") as f:
            f.write(f"{type(e).__name__}: {str(e)}\n\n{traceback.format_exc()}")
        print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
