// 目标检测（detection 模块）
// 架构约定：YOLO 系模型（Darknet / ONNX），CPU 推理优先；
//          detect 同时输出标注帧（annotated），便于 both/overlay 展示。

#pragma once

#include <opencv2/core.hpp>
#include <opencv2/dnn.hpp>
#include <opencv2/imgproc.hpp>  // 自包含：detect 的 annotated 绘制使用 imgproc API

#include <string>
#include <vector>

namespace opencv_edge_vision {

struct Detection {
    int class_id = -1;   // 类别索引（对应 classes_path 中的行号）
    float conf = 0.0f;   // 置信度
    cv::Rect box;        // 像素坐标 bbox
};

class Detector {
public:
    Detector() = default;

    // 加载模型与类别文件；input_size 为推理输入边长，conf/iou 为检测阈值。
    // 成功返回 true；失败返回 false 且 err 为错误描述。
    bool load(const std::string& model_path, const std::string& classes_path,
              int input_size, float conf, float iou, std::string& err);

    // 对单帧执行检测，返回满足阈值的 Detection 列表；
    // 同时把 bbox/标签绘制到 annotated（调用方传入，可为空 Mat 则不绘制）。
    // infer_ms 非空时写入本次推理耗时（毫秒）。
    std::vector<Detection> detect(const cv::Mat& frame, cv::Mat& annotated,
                                  double* infer_ms);

    // 设置 dnn 推理线程数；0 = 自动（不调用，由 OpenCV 按 CPU 核数决定）。
    // 对应 OpenCV dnn::Net::setNumThreads（OpenCV 4/5 均保留的稳定 API）。
    // 需在 load() 之后调用生效；旧 CPU 上可调低避免线程过订阅导致帧率下降。
    void setThreads(int n);

private:
    // letterbox 预处理参数（推理坐标 -> 原图坐标）
    struct LetterBox {
        float scale = 1.0f;  // 原图 -> 推理图的缩放比
        int dw = 0;          // 水平 padding（推理图坐标）
        int dh = 0;          // 垂直 padding
    };

    cv::Mat letterbox(const cv::Mat& src, int size, LetterBox& lb);

    // 解码单路网络输出为检测框列表（含阈值过滤 + NMS + 坐标映射回原图）
    std::vector<Detection> decodeOutput(const cv::Mat& out, const LetterBox& lb);

    // 在 annotated 上绘制 bbox/标签/置信度
    void draw(cv::Mat& annotated, const std::vector<Detection>& dets) const;

    cv::dnn::Net net_;
    std::vector<std::string> names_;   // 类别名（与 class_id 对齐）
    int input_size_ = 640;
    float conf_thr_ = 0.5f;
    float iou_thr_ = 0.45f;
    int threads_ = 0;                  // 0 = 自动（不限制 dnn 线程）
    bool loaded_ = false;
};

}  // namespace opencv_edge_vision