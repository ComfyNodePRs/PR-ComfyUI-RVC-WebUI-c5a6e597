// ComfyUI-RVC-WebUI: 动态模型下拉框 + 全量索引选择
// 使用官方 ES module import 获取 app，不拦截 window.app，不与任何扩展冲突
import { app } from "../../scripts/app.js";

// ── 加载模型数据 ──
const MODEL_DATA_URL = new URL("model_data.json", import.meta.url).href;
let modelData = null;
try {
    const xhr = new XMLHttpRequest();
    xhr.open("GET", MODEL_DATA_URL, false);
    xhr.send();
    if (xhr.status === 200) {
        modelData = JSON.parse(xhr.responseText);
    }
} catch (_e) {
    // model_data.json 可能还不存在，静默处理
}

// ── 工具函数 ──
function _findWidget(node, name) {
    if (!node || !node.widgets) return null;
    for (let i = 0; i < node.widgets.length; i++) {
        if (node.widgets[i].name === name) return node.widgets[i];
    }
    return null;
}

function _updateModelDropdown(node) {
    if (!modelData || !modelData.models) return;
    const modelWidget = _findWidget(node, "model_name");
    if (!modelWidget) return;

    const modelNames = Object.keys(modelData.models);
    if (modelNames.length === 0) {
        modelNames.push("-- 未找到模型 --");
    }
    modelWidget.options.values = modelNames;
    if (!modelNames.includes(modelWidget.value)) {
        modelWidget.value = modelNames[0];
    }
}

function _updateIndexDropdown(node) {
    const indexWidget = _findWidget(node, "index_path");
    if (!indexWidget) return;

    let allOptions = ["auto", "none"];
    if (modelData && modelData.all_index_names && modelData.all_index_names.length > 0) {
        allOptions = modelData.all_index_names;
    }

    indexWidget.options.values = allOptions;
    if (!allOptions.includes(indexWidget.value)) {
        indexWidget.value = "auto";
    }
}

// ── 注册扩展 ──
app.registerExtension({
    name: "ComfyUI.RVCWebUI",

    nodeCreated(node) {
        if (node.comfyClass !== "RVCConvert") return;

        requestAnimationFrame(() => {
            _updateModelDropdown(node);
            _updateIndexDropdown(node);
        });
    }
});