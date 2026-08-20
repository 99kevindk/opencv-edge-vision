// 配置解析实现（config 模块）
// 优先级：默认值 < 配置文件(key=value) < 命令行参数（CLI 最后应用，覆盖文件）

#include "opencv_edge_vision/config.h"
#include "opencv_edge_vision/version.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>

namespace opencv_edge_vision {

namespace {

std::string trim(const std::string& s) {
    const auto b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return "";
    const auto e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

bool parseBool(const std::string& v, bool& out) {
    if (v == "1" || v == "true" || v == "on" || v == "yes") { out = true; return true; }
    if (v == "0" || v == "false" || v == "off" || v == "no") { out = false; return true; }
    return false;
}

// 应用一个配置键值对；未知键返回 false（宽容跳过，不报错）。
// 键名与 CLI 长选项（去掉前导 --）一致。
bool applyKey(AppConfig& cfg, const std::string& key, const std::string& value) {
    if (key == "source")        { cfg.source = value; return true; }
    if (key == "mode")          { cfg.mode = value; return true; }
    if (key == "model_path")    { cfg.model_path = value; return true; }
    if (key == "classes_path")  { cfg.classes_path = value; return true; }
    if (key == "conf")          { cfg.conf = static_cast<float>(std::atof(value.c_str())); return true; }
    if (key == "iou")           { cfg.iou = static_cast<float>(std::atof(value.c_str())); return true; }
    if (key == "input_size")    { cfg.input_size = std::atoi(value.c_str()); return true; }
    if (key == "threads")       { cfg.threads = std::atoi(value.c_str()); return true; }
    if (key == "edge_type")     { cfg.edge_type = value; return true; }
    if (key == "edge_view")     { cfg.edge_view = value; return true; }
    if (key == "headless")      { bool b; if (parseBool(value, b)) { cfg.headless = b; return true; } return false; }
    if (key == "gui")           { bool b; if (parseBool(value, b)) { cfg.headless = !b; return true; } return false; }
    if (key == "rtsp_transport"){ cfg.rtsp_transport = value; return true; }
    if (key == "max_frames")     { cfg.max_frames = std::atoll(value.c_str()); return true; }
    return false;
}

void printUsage(const char* argv0) {
    std::printf(
        "opencv_edge_vision v%s\n"
        "Real-time object detection + edge detection (CPU-first, headless-capable)\n"
        "\n"
        "Usage: %s [options]\n"
        "\n"
        "Video source:\n"
        "  -s, --source <src>        Camera index (\"0\"), local file path, or RTSP URL.\n"
        "                            Default: 0 (first camera).\n"
        "      --rtsp-transport <t>  RTSP transport: tcp | udp (default: auto).\n"
        "\n"
        "Detection (mode=detect|both):\n"
        "      --model <path>        YOLO ONNX model path (required).\n"
        "      --classes <path>      Class names file, one name per line (required).\n"
        "      --conf <f>            Confidence threshold (0..1]. Default: 0.5.\n"
        "      --iou <f>             NMS IoU threshold (0..1]. Default: 0.45.\n"
        "      --input-size <n>      Inference input side length. Default: 640.\n"
        "                            Old/slow CPUs: use 320 for higher frame rate.\n"
        "      --threads <n>         DNN inference threads (0 = auto by CPU cores).\n"
        "                            Lower on old CPUs to avoid oversubscription.\n"
        "\n"
        "Edge detection (mode=edge|both):\n"
        "      --edge-type <t>       canny | sobel. Default: canny.\n"
        "      --edge-view <v>       side | overlay (edge beside / over the frame). Default: overlay.\n"
        "\n"
        "Mode & output:\n"
        "  -m, --mode <m>            detect | edge | both. Default: both.\n"
        "      --headless            No window; results as JSON lines on stdout (default).\n"
        "      --gui                 Show annotated frames in a window.\n"
      "      --max-frames <n>       Process at most N frames (default: unlimited).\n"
        "\n"
        "Config file (key=value, one per line, '#' comments; CLI overrides):\n"
        "  -c, --config <file>       Keys: source mode model_path classes_path conf iou\n"
        "                            input_size edge_type edge_view headless gui rtsp_transport\n"
      "                            max_frames\n"
        "\n"
        "  -h, --help                Show this help.\n",
        opencv_edge_vision::kVersionString, argv0);
}

}  // namespace

bool load_config_file(const std::string& path, AppConfig& cfg, std::string& err) {
    std::ifstream in(path);
    if (!in.is_open()) {
        err = "cannot open config file: " + path;
        return false;
    }

    std::string line;
    int lineno = 0;
    while (std::getline(in, line)) {
        ++lineno;
        line = trim(line);
        if (line.empty() || line[0] == '#') continue;

        const auto eq = line.find('=');
        if (eq == std::string::npos) {
            err = path + ":" + std::to_string(lineno) + ": expected key=value";
            return false;
        }
        const std::string key = trim(line.substr(0, eq));
        const std::string value = trim(line.substr(eq + 1));
        applyKey(cfg, key, value);  // 未知键宽容跳过
    }
    return true;
}

bool parse_args(int argc, char** argv, AppConfig& cfg, std::string& err) {
    err.clear();

    // ---- 第一遍：先处理 --config，让 CLI 后续覆盖文件 ----
    for (int i = 1; i < argc; ++i) {
        const char* a = argv[i];
        if ((std::strcmp(a, "-c") == 0 || std::strcmp(a, "--config") == 0) && i + 1 < argc) {
            if (!load_config_file(argv[i + 1], cfg, err)) return false;
        }
    }

    // ---- 第二遍：应用 CLI 参数（覆盖文件） ----
    for (int i = 1; i < argc; ++i) {
        const char* a = argv[i];

        auto takeValue = [&](const char* name) -> const char* {
            if (i + 1 >= argc) {
                err = std::string("missing value for ") + name;
                return nullptr;
            }
            return argv[++i];
        };

        if (std::strcmp(a, "-h") == 0 || std::strcmp(a, "--help") == 0) {
            printUsage(argv[0]);
            return false;  // err 为空 => 打印了帮助，正常退出
        } else if (std::strcmp(a, "-s") == 0 || std::strcmp(a, "--source") == 0) {
            const char* v = takeValue(a);
            if (!v) return false;
            cfg.source = v;
        } else if (std::strcmp(a, "-m") == 0 || std::strcmp(a, "--mode") == 0) {
            const char* v = takeValue(a);
            if (!v) return false;
            cfg.mode = v;
        } else if (std::strcmp(a, "--model") == 0) {
            const char* v = takeValue(a);
            if (!v) return false;
            cfg.model_path = v;
        } else if (std::strcmp(a, "--classes") == 0) {
            const char* v = takeValue(a);
            if (!v) return false;
            cfg.classes_path = v;
        } else if (std::strcmp(a, "--conf") == 0) {
            const char* v = takeValue(a);
            if (!v) return false;
            cfg.conf = static_cast<float>(std::atof(v));
        } else if (std::strcmp(a, "--iou") == 0) {
            const char* v = takeValue(a);
            if (!v) return false;
            cfg.iou = static_cast<float>(std::atof(v));
        } else if (std::strcmp(a, "--input-size") == 0) {
            const char* v = takeValue(a);
            if (!v) return false;
            cfg.input_size = std::atoi(v);
        } else if (std::strcmp(a, "--threads") == 0) {
            const char* v = takeValue(a);
            if (!v) return false;
            cfg.threads = std::atoi(v);
        } else if (std::strcmp(a, "--edge-type") == 0) {
            const char* v = takeValue(a);
            if (!v) return false;
            cfg.edge_type = v;
        } else if (std::strcmp(a, "--edge-view") == 0) {
            const char* v = takeValue(a);
            if (!v) return false;
            cfg.edge_view = v;
        } else if (std::strcmp(a, "--headless") == 0) {
            cfg.headless = true;
        } else if (std::strcmp(a, "--max-frames") == 0) {
        if (i + 1 < argc) {
            cfg.max_frames = std::atoll(argv[++i]);
            if (cfg.max_frames < 0) cfg.max_frames = 0;
        }
    } else if (std::strcmp(a, "--gui") == 0) {
            cfg.headless = false;
        } else if (std::strcmp(a, "--rtsp-transport") == 0) {
            const char* v = takeValue(a);
            if (!v) return false;
            cfg.rtsp_transport = v;
        } else if (std::strcmp(a, "-c") == 0 || std::strcmp(a, "--config") == 0) {
            if (i + 1 < argc) ++i;  // 第一遍已处理
        } else {
            err = std::string("unknown option: ") + a;
            return false;
        }
    }

    // ---- 参数合法性校验 ----
    if (cfg.mode != "detect" && cfg.mode != "edge" && cfg.mode != "both") {
        err = "invalid --mode '" + cfg.mode + "' (expected detect|edge|both)";
        return false;
    }
    if (cfg.edge_type != "canny" && cfg.edge_type != "sobel") {
        err = "invalid --edge-type '" + cfg.edge_type + "' (expected canny|sobel)";
        return false;
    }
    if (cfg.edge_view != "side" && cfg.edge_view != "overlay") {
        err = "invalid --edge-view '" + cfg.edge_view + "' (expected side|overlay)";
        return false;
    }
    if (cfg.conf <= 0.0f || cfg.conf > 1.0f) {
        err = "invalid --conf " + std::to_string(cfg.conf) + " (expected 0 < conf <= 1)";
        return false;
    }
    if (cfg.iou <= 0.0f || cfg.iou > 1.0f) {
        err = "invalid --iou " + std::to_string(cfg.iou) + " (expected 0 < iou <= 1)";
        return false;
    }
    if (cfg.input_size <= 0) {
        err = "invalid --input-size " + std::to_string(cfg.input_size) + " (expected > 0)";
        return false;
    }
    if (cfg.threads < 0) {
        err = "invalid --threads " + std::to_string(cfg.threads) + " (expected >= 0; 0 = auto)";
        return false;
    }
    if (!cfg.rtsp_transport.empty() && cfg.rtsp_transport != "tcp" && cfg.rtsp_transport != "udp") {
        err = "invalid --rtsp-transport '" + cfg.rtsp_transport + "' (expected tcp|udp)";
        return false;
    }

    return true;
}

}  // namespace opencv_edge_vision