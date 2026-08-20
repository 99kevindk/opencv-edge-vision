// 边缘检测实现（edge 模块）
// 支持：Canny（默认）与 Sobel（梯度幅值二值化）。输入 BGR 帧，输出 CV_8UC1 二值边缘图。
// OpenCV 兼容性：仅用 imgproc 稳定 API（Canny/Sobel/GaussianBlur/cvtColor/magnitude/
// normalize/threshold），OpenCV 4/5 均保留；类型宏 CV_32F/CV_8U 5.x 兼容。

#include "opencv_edge_vision/edge.h"

#include <opencv2/imgproc.hpp>

namespace opencv_edge_vision {

cv::Mat EdgeProcessor::process(const cv::Mat& frame, const std::string& type) {
    if (frame.empty()) return cv::Mat();

    cv::Mat gray;
    cv::cvtColor(frame, gray, cv::COLOR_BGR2GRAY);

    if (type == "sobel") {
        // ---- Sobel：X/Y 梯度幅值 + 阈值二值化 ----
        cv::Mat gx, gy, mag;
        cv::Sobel(gray, gx, CV_32F, 1, 0, 3);
        cv::Sobel(gray, gy, CV_32F, 0, 1, 3);
        cv::magnitude(gx, gy, mag);

        // 幅值归一化到 [0,255] 并二值化
        cv::Mat mag8;
        cv::normalize(mag, mag8, 0, 255, cv::NORM_MINMAX, CV_8U);
        cv::Mat edges;
        cv::threshold(mag8, edges, 80, 255, cv::THRESH_BINARY);
        return edges;
    }

    // ---- Canny（默认）：高斯平滑 + 双阈值 ----
    cv::Mat blur, edges;
    cv::GaussianBlur(gray, blur, cv::Size(5, 5), 0);
    cv::Canny(blur, edges, 50, 150, 3);
    return edges;
}

}  // namespace opencv_edge_vision