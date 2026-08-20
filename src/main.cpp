// opencv_edge_vision 入口
// 架构约定：headless 优先（默认）—— 管线不依赖 GUI，结果输出到 stdout/日志；
//          mode 控制检测/边缘/两者；OpenCV 为硬依赖。
// 主循环：capture -> detect/edge -> output（headless: JSON 行；GUI: imshow 叠加）

#include <chrono>
#include <cstdio>
#include <string>
#include <vector>

#include <opencv2/core.hpp>
#include <opencv2/highgui.hpp>
#include <opencv2/imgproc.hpp>

#include "opencv_edge_vision/capture.h"
#include "opencv_edge_vision/config.h"
#include "opencv_edge_vision/detector.h"
#include "opencv_edge_vision/edge.h"
#include "opencv_edge_vision/output.h"
#include "opencv_edge_vision/version.h"

using namespace opencv_edge_vision;

namespace {

// 把单通道边缘图转为 BGR，用于并排/叠加展示
cv::Mat edgeToBgr(const cv::Mat& edges) {
    cv::Mat bgr;
    if (edges.empty()) return bgr;
    cv::cvtColor(edges, bgr, cv::COLOR_GRAY2BGR);
    return bgr;
}

}  // namespace

int main(int argc, char** argv) {
    // ---- 1. 参数解析（config 模块） ----
    AppConfig cfg;
    std::string err;
    if (!parse_args(argc, argv, cfg, err)) {
        if (!err.empty()) {
            std::fprintf(stderr, "[config] %s\n", err.c_str());
            return 1;
        }
        return 0;  // 打印了帮助，正常退出
    }

    std::printf("[main] opencv_edge_vision v%s | mode=%s | headless=%s | source=%s\n",
                kVersionString, cfg.mode.c_str(), cfg.headless ? "yes" : "no",
                cfg.source.c_str());

    // ---- 2. 管线组装 ----
    Capture capture;
    if (!capture.open(cfg.source, cfg.rtsp_transport)) {
        std::fprintf(stderr, "[capture] %s\n", capture.last_error().c_str());
        return 1;
    }

    Detector detector;       // mode=detect|both 时使用
    EdgeProcessor edge;      // mode=edge|both 时使用
    const bool need_detect = (cfg.mode == "detect" || cfg.mode == "both");
    const bool need_edge = (cfg.mode == "edge" || cfg.mode == "both");

    if (need_detect && !detector.load(cfg.model_path, cfg.classes_path,
                                      cfg.input_size, cfg.conf, cfg.iou, err)) {
        std::fprintf(stderr, "[detector] %s\n", err.c_str());
        return 1;
    }
    if (need_detect && cfg.threads > 0) {
        detector.setThreads(cfg.threads);
        std::printf("[detector] dnn threads = %d\n", cfg.threads);
    }

    // ---- 3. 主循环 ----
    FpsMeter fps;
    cv::Mat frame;
    cv::Mat annotated;   // 检测标注帧（GUI 模式使用）
    cv::Mat empty_draw;  // headless 模式传给 detect 的空标注目标
    long long frame_index = 0;
    auto t0 = std::chrono::steady_clock::now();
    bool quit = false;

    for (;;) {
        if (!capture.read(frame)) {
            std::fprintf(stderr, "[capture] %s\n", capture.last_error().c_str());
            break;
        }
        ++frame_index;
        fps.tick();

        if (cfg.max_frames > 0 && frame_index >= cfg.max_frames) {
            break;  // 达到 --max-frames 上限
        }

        double infer_ms = 0.0;
        std::vector<Detection> dets;

        if (need_detect) {
            // headless：不绘制（省 CPU）；GUI：把 frame 拷给 annotated 供绘制
            cv::Mat& draw_target = cfg.headless ? empty_draw : annotated;
            if (!cfg.headless) annotated = frame.clone();
            dets = detector.detect(frame, draw_target, &infer_ms);
        }

        cv::Mat edges;
        if (need_edge) {
            edges = edge.process(frame, cfg.edge_type);
        }

        // ---- 4. 输出 ----
        if (cfg.headless) {
            // 每帧一行 JSON（检测）+ 边缘统计
            if (need_detect) {
                std::puts(detections_to_json(frame_index, dets, infer_ms,
                                             fps.fps()).c_str());
            }
            if (need_edge) {
                const int edge_pixels = edges.empty() ? 0 : cv::countNonZero(edges);
                std::printf("{\"frame\":%lld,\"fps\":%.1f,\"edge_type\":\"%s\","
                            "\"cols\":%d,\"rows\":%d,\"edge_pixels\":%d}\n",
                            frame_index, fps.fps(), cfg.edge_type.c_str(),
                            edges.cols, edges.rows, edge_pixels);
            }
        } else {
            // ---- GUI：imshow 叠加结果 ----
            cv::Mat display;
            if (cfg.mode == "edge") {
                const cv::Mat edge_bgr = edgeToBgr(edges);
                if (cfg.edge_view == "side") {
                    cv::hconcat(frame, edge_bgr, display);
                } else {  // overlay
                    cv::addWeighted(frame, 0.7, edge_bgr, 0.3, 0, display);
                }
            } else if (cfg.mode == "detect") {
                display = annotated;
            } else {  // both
                const cv::Mat edge_bgr = edgeToBgr(edges);
                if (cfg.edge_view == "side") {
                    cv::hconcat(annotated, edge_bgr, display);
                } else {  // overlay：边缘叠加在标注帧上
                    cv::addWeighted(annotated, 0.7, edge_bgr, 0.3, 0, display);
                }
            }

            if (!display.empty()) {
                draw_fps(display, fps.fps());
                cv::imshow("opencv_edge_vision", display);
                const int key = cv::waitKey(1);
                if (key == 'q' || key == 27) {  // q / ESC 退出
                    quit = true;
                }
            }
        }

        if (quit) break;
    }

    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::steady_clock::now() - t0)
                  .count();
    std::printf("[main] done: %lld frame(s) in %lld ms (avg %.1f ms/frame)\n",
                frame_index, static_cast<long long>(ms),
                frame_index > 0 ? static_cast<double>(ms) / frame_index : 0.0);

    capture.close();
    return 0;
}