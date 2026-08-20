// 输出工具实现（output 模块）
// headless 模式：FPS 统计 + JSON 序列化（stdout）；GUI 模式：帧上绘制 FPS。
// OpenCV 兼容性：仅用 core/imgproc 稳定 API（putText/getTextSize），OpenCV 4/5 均保留。

#include "opencv_edge_vision/output.h"

#include <chrono>
#include <cstdio>
#include <sstream>

#include <opencv2/imgproc.hpp>

namespace opencv_edge_vision {

FpsMeter::FpsMeter(double alpha) : alpha_(alpha) {}

void FpsMeter::tick() {
    const double now =
        std::chrono::duration<double>(
            std::chrono::steady_clock::now().time_since_epoch())
            .count();
    if (last_ts_ > 0.0) {
        const double dt = now - last_ts_;
        if (dt > 1e-6) {
            const double inst = 1.0 / dt;
            fps_ = (fps_ <= 0.0) ? inst
                                 : alpha_ * inst + (1.0 - alpha_) * fps_;
        }
    }
    last_ts_ = now;
}

double FpsMeter::fps() const { return fps_; }

namespace {

// JSON 字符串转义（label 等字段防注入）
std::string jsonEscape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8);
    for (char c : s) {
        switch (c) {
            case '"':  out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (static_cast<unsigned char>(c) < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof(buf), "\\u%04x", c);
                    out += buf;
                } else {
                    out += c;
                }
        }
    }
    return out;
}

}  // namespace

std::string detections_to_json(long long frame_index,
                               const std::vector<Detection>& dets,
                               double infer_ms, double fps) {
    std::ostringstream os;
    os.precision(3);
    os << "{\"frame\":" << frame_index
       << ",\"infer_ms\":" << infer_ms
       << ",\"fps\":" << fps
       << ",\"detections\":[";
    for (size_t i = 0; i < dets.size(); ++i) {
        if (i) os << ",";
        const Detection& d = dets[i];
        os << "{\"class_id\":" << d.class_id
           << ",\"conf\":" << d.conf
           << ",\"x\":" << d.box.x
           << ",\"y\":" << d.box.y
           << ",\"w\":" << d.box.width
           << ",\"h\":" << d.box.height
           << "}";
    }
    os << "]}";
    return os.str();
}

void draw_fps(cv::Mat& frame, double fps) {
    if (frame.empty()) return;
    char buf[64];
    std::snprintf(buf, sizeof(buf), "FPS: %.1f", fps);
    cv::putText(frame, buf, cv::Point(12, 30), cv::FONT_HERSHEY_SIMPLEX,
                1.0, cv::Scalar(0, 255, 0), 2, cv::LINE_AA);
}

}  // namespace opencv_edge_vision