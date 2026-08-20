// 视频源（capture 模块）
// 架构约定：OpenCV 为硬依赖（本项目目标平台均需 OpenCV）；
//          read 直通 cv::Mat，避免逐帧像素拷贝，保证实时性。

#pragma once

#include <opencv2/videoio.hpp>

#include <string>

namespace opencv_edge_vision {

class Capture {
public:
    Capture() = default;

    // 打开视频源：source 可为摄像头索引（"0"）、本地文件路径或 RTSP URL。
    // transport 仅对 RTSP 生效：""(自动) | tcp | udp，其余源忽略。
    // 成功返回 true；失败返回 false（可用 last_error() 取原因）。
    bool open(const std::string& source, const std::string& transport);

    // 读取一帧；成功返回 true 并填充 frame（BGR，CV_8UC3）。
    // 流结束 / 出错返回 false（last_error() 区分）。
    bool read(cv::Mat& frame);

    void close();

    std::string last_error() const;

    bool is_rtsp() const;

private:
    cv::VideoCapture cap_;
    std::string error_;
    bool rtsp_ = false;
    std::string source_;      // 保存源描述，用于 RTSP 断线重连
    std::string transport_;   // 保存传输方式，用于重连
};

}  // namespace opencv_edge_vision