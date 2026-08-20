// 边缘检测（edge 模块）
// 架构约定：CPU 实时（OpenCV imgproc）；type 扩展点 canny | sobel。

#pragma once

#include <opencv2/core.hpp>

#include <string>

namespace opencv_edge_vision {

class EdgeProcessor {
public:
    EdgeProcessor() = default;

    // 对帧执行边缘检测；type: "canny" | "sobel"。
    // 返回单通道边缘图（CV_8UC1，边缘像素非零）；
    // 空输入返回空 Mat。
    cv::Mat process(const cv::Mat& frame, const std::string& type);
};

}  // namespace opencv_edge_vision
