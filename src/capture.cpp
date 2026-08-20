// 视频源实现（capture 模块）
// 支持：摄像头索引（"0"/"1"...）、本地视频文件、RTSP/RTSP URL。
// RTSP 断线自动重连（指数退避），文件结束正常返回 false。
//
// OpenCV 兼容性：VideoCapture + CAP_FFMPEG 为 4/5 均保留的稳定 API。
// CAP_PROP_OPENCV_FFMPEG_CAPTURE_OPTIONS 是 4.x 引入的 ffmpeg 选项属性，
// 5.x 中若已移除则由条件编译跳过（仅影响 RTSP 传输协议提示，不影响打开）。

#include "opencv_edge_vision/capture.h"

#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <thread>

namespace opencv_edge_vision {

namespace {

// 判断字符串是否为纯数字（摄像头索引）
bool isNumeric(const std::string& s) {
    if (s.empty()) return false;
    for (char c : s) {
        if (!std::isdigit(static_cast<unsigned char>(c))) return false;
    }
    return true;
}

}  // namespace

bool Capture::open(const std::string& source, const std::string& transport) {
    close();
    source_ = source;
    transport_ = transport;
    error_.clear();

    rtsp_ = (source.rfind("rtsp://", 0) == 0 || source.rfind("rtsps://", 0) == 0);

    if (source.empty() || isNumeric(source)) {
        // 摄像头：空 = 0 号摄像头
        int index = source.empty() ? 0 : std::atoi(source.c_str());
        if (!cap_.open(index)) {
            error_ = "failed to open camera " + std::to_string(index);
            return false;
        }
        return true;
    }

    // 文件 / RTSP URL
    if (rtsp_ && !transport.empty()) {
        // RTSP：优先使用 FFmpeg 后端 + 指定传输协议（4.x 支持；5.x 自动跳过选项）
        cap_.open(source, cv::CAP_FFMPEG);
#if defined(CAP_PROP_OPENCV_FFMPEG_CAPTURE_OPTIONS)
        if (cap_.isOpened()) {
            cap_.set(CAP_PROP_OPENCV_FFMPEG_CAPTURE_OPTIONS,
                     "rtsp_transport;" + transport);
        }
#endif
    } else {
        cap_.open(source);
    }

    if (!cap_.isOpened()) {
        error_ = "failed to open video source: " + source;
        return false;
    }
    return true;
}

bool Capture::read(cv::Mat& frame) {
    if (!cap_.isOpened()) {
        error_ = "capture not open";
        return false;
    }

    if (cap_.read(frame)) {
        error_.clear();
        return true;
    }

    // 读取失败：区分流结束与 RTSP 断线
    if (!rtsp_) {
        error_ = "end of stream / read error";
        return false;
    }

    // ---- RTSP 断线重连：指数退避，最多 5 次（1s+2s+4s+8s+16s ≈ 31s）----
    int delay_s = 1;
    for (int attempt = 1; attempt <= 5; ++attempt) {
        std::fprintf(stderr,
                     "[capture] RTSP stream lost, reconnecting in %ds "
                     "(attempt %d/5): %s\n",
                     delay_s, attempt, source_.c_str());
        std::this_thread::sleep_for(std::chrono::seconds(delay_s));

        close();
        if (open(source_, transport_)) {
            cv::Mat retry_frame;
            if (cap_.read(retry_frame)) {
                std::fprintf(stderr, "[capture] RTSP reconnected\n");
                frame = retry_frame;
                error_.clear();
                return true;
            }
        }
        delay_s = std::min(delay_s * 2, 30);
    }

    error_ = "RTSP reconnect failed after 5 attempts: " + source_;
    return false;
}

void Capture::close() {
    if (cap_.isOpened()) cap_.release();
}

std::string Capture::last_error() const { return error_; }

bool Capture::is_rtsp() const { return rtsp_; }

}  // namespace opencv_edge_vision