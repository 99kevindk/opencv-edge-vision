// 应用配置（config 模块）
// 架构约定：默认值 < 配置文件(key=value) < 命令行参数；
//          CLI 解析统一由 parse_args 完成（参数解析框架归属 main/骨架层）。

#pragma once

#include <string>

namespace opencv_edge_vision {

struct AppConfig {
    std::string source = "0";            // 视频源：摄像头索引 / 文件路径 / RTSP URL
    std::string mode = "both";           // detect | edge | both
    std::string model_path;              // YOLO 模型路径（ONNX / Darknet）
    std::string classes_path;            // 类别名文件（每行一个类名）
    float conf = 0.5f;                   // 检测置信度阈值
    float iou = 0.45f;                   // NMS IoU 阈值
    int input_size = 640;                // 推理输入边长（像素）；旧 CPU 建议 320 降帧
    int threads = 0;                     // dnn 推理线程数；0 = 自动（按 CPU 核数）
    std::string edge_type = "canny";     // canny | sobel
    std::string edge_view = "overlay";   // side | overlay（边缘结果展示方式）
    bool headless = true;                // 无头模式（默认，不依赖 GUI）
    std::string rtsp_transport;          // RTSP 传输：""(自动) | tcp | udp
    long long max_frames = 0;             // 最多处理帧数；0 = 不限
};

// 解析命令行参数。支持的参数：
//   -s/--source <src>      -m/--mode <detect|edge|both>    --model <path>
//   --classes <path>       --conf <f>                      --iou <f>
//   --input-size <n>       --edge-type <canny|sobel>       --edge-view <side|overlay>
//   --threads <n>          --headless                      --gui (headless=false)
//   --rtsp-transport <tcp|udp>  -c/--config <file>         -h/--help
// 返回值：
//   true  解析成功，cfg 已填充；
//   false 且 err 为空 —— 打印了帮助信息，应正常退出；
//   false 且 err 非空 —— 参数错误，err 为错误描述。
bool parse_args(int argc, char** argv, AppConfig& cfg, std::string& err);

// 从 key=value 配置文件加载（每行一条，'#' 注释，键名同 CLI 长选项去掉前导 --）。
// 只覆盖文件中出现的键；未知键忽略。返回 true 成功，false 时 err 为错误描述。
bool load_config_file(const std::string& path, AppConfig& cfg, std::string& err);

}  // namespace opencv_edge_vision