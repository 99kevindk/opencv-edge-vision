// 输出工具（output 模块）
// 架构约定：headless 模式下不依赖 GUI —— 结果经 detections_to_json /
//          FpsMeter 输出到 stdout/日志；GUI 绘制（draw_fps）仅在 BUILD_GUI 时使用。

#pragma once

#include <opencv2/core.hpp>

#include <string>
#include <vector>

#include "opencv_edge_vision/detector.h"

namespace opencv_edge_vision {

// 指数平滑 FPS 计量
struct FpsMeter {
    explicit FpsMeter(double alpha = 0.1);  // alpha 越大越跟手
    void tick();                            // 每帧调用一次
    double fps() const;                     // 当前平滑 FPS

private:
    double alpha_;
    double last_ts_ = 0.0;   // 上一次 tick 的稳态时钟（秒）
    double fps_ = 0.0;
};

// 检测结果序列化为 JSON（headless 输出用）：
// {"frame":<n>,"infer_ms":<ms>,"fps":<f>,"detections":[{...},...]}
std::string detections_to_json(long long frame_index,
                               const std::vector<Detection>& dets,
                               double infer_ms, double fps);

// 在帧左上角绘制 FPS 文本（GUI/overlay 用）
void draw_fps(cv::Mat& frame, double fps);

}  // namespace opencv_edge_vision
