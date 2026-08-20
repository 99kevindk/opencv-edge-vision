// 目标检测实现（detection 模块）
// DNN 后端：OpenCV dnn + ONNX（YOLO 系模型，CPU 推理优先）。
// OpenCV 兼容性：仅使用 OpenCV 4/5 均保留的稳定 API —— readNetFromONNX、
// blobFromImage、Net::forward/getUnconnectedOutLayersNames、dnn::NMSBoxes；
// 类型宏 CV_8UC3/CV_32F 在 5.x 中保留（不再依赖 C API）。
// 支持两类 ONNX 输出布局：
//   1) end2end 布局  [1, N, 6]  每行 = x1,y1,x2,y2,conf,class_id（模型内已做 NMS）
//   2) 原始布局      [1, N, 4+nc] 或 [1, 4+nc, N]，每检测 = cx,cy,w,h,(obj),cls...
//      其中 4+nc 为 YOLOv8 风格（无 objectness），5+nc 为 YOLOv5/YOLOX 风格（含 obj）。
// 预处理：letterbox（保持宽高比 + 灰边填充）-> blobFromImage(BGR->RGB, /255)。
// 后处理：阈值过滤 -> NMS -> 坐标映射回原图。

#include "opencv_edge_vision/detector.h"

#include <opencv2/imgproc.hpp>  // rectangle/getTextSize/putText/FILLED

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <fstream>

namespace opencv_edge_vision {

namespace {

std::string trim(const std::string& s) {
    const auto b = s.find_first_not_of(" \t\r\n");
    if (b == std::string::npos) return "";
    const auto e = s.find_last_not_of(" \t\r\n");
    return s.substr(b, e - b + 1);
}

bool fileExists(const std::string& path) {
    std::ifstream f(path);
    return f.good();
}

}  // namespace

bool Detector::load(const std::string& model_path, const std::string& classes_path,
                    int input_size, float conf, float iou, std::string& err) {
    loaded_ = false;
    names_.clear();

    if (model_path.empty()) {
        err = "model path is empty (use --model <path>)";
        return false;
    }
    if (!fileExists(model_path)) {
        err = "model file not found: " + model_path +
              "\n  Hint: run scripts/fetch_models.sh or point --model to a downloaded "
              "YOLO ONNX file.";
        return false;
    }
    if (classes_path.empty()) {
        err = "classes file path is empty (use --classes <path>)";
        return false;
    }
    if (!fileExists(classes_path)) {
        err = "classes file not found: " + classes_path;
        return false;
    }

    // ---- 加载类别名（每行一个，与模型输出 class_id 对齐） ----
    std::ifstream cf(classes_path);
    std::string line;
    while (std::getline(cf, line)) {
        line = trim(line);
        if (!line.empty()) names_.push_back(line);
    }
    if (names_.empty()) {
        err = "classes file is empty: " + classes_path;
        return false;
    }

    // ---- 加载 ONNX 模型 ----
    try {
        net_ = cv::dnn::readNetFromONNX(model_path);
    } catch (const cv::Exception& e) {
        err = "failed to load ONNX model '" + model_path + "': " + e.what();
        return false;
    }
    if (net_.empty()) {
        err = "failed to load ONNX model (empty net): " + model_path;
        return false;
    }

    input_size_ = input_size > 0 ? input_size : 640;
    conf_thr_ = conf;
    iou_thr_ = iou;
    loaded_ = true;
    return true;
}

void Detector::setThreads(int n) {
    threads_ = n;
    // OpenCV 5 移除了 dnn::Net::setNumThreads；改用 core 全局线程数（4.x/5.x 均稳定，0=自动）
    if (n > 0) cv::setNumThreads(n);
    // 注：OpenCV 4.x 亦可在此调用 net_.setNumThreads(n)，5.x 仅支持全局接口
}

cv::Mat Detector::letterbox(const cv::Mat& src, int size, LetterBox& lb) {
    const int h = src.rows;
    const int w = src.cols;
    const float scale = std::min(static_cast<float>(size) / h,
                                 static_cast<float>(size) / w);
    const int nw = std::max(1, static_cast<int>(std::round(w * scale)));
    const int nh = std::max(1, static_cast<int>(std::round(h * scale)));
    const int dw = (size - nw) / 2;
    const int dh = (size - nh) / 2;

    lb.scale = scale;
    lb.dw = dw;
    lb.dh = dh;

    cv::Mat resized;
    cv::resize(src, resized, cv::Size(nw, nh), 0, 0, cv::INTER_LINEAR);
    cv::Mat canvas(size, size, CV_8UC3, cv::Scalar(114, 114, 114));
    resized.copyTo(canvas(cv::Rect(dw, dh, nw, nh)));
    return canvas;
}

std::vector<Detection> Detector::decodeOutput(const cv::Mat& out, const LetterBox& lb) {
    std::vector<Detection> results;
    if (out.empty() || out.dims != 3 || out.size[0] != 1) return results;

    const int s1 = out.size[1];
    const int s2 = out.size[2];
    if (s1 <= 0 || s2 <= 0) return results;

    // 判断布局：行主序 [1,N,C] 或列主序 [1,C,N]。
    // 优先用通道数匹配（6 / 4+nc / 5+nc）确定哪一维是 C，避免 N<C 时误判。
    const int nc = static_cast<int>(names_.size());
    const bool s2_is_channels =
        (s2 == 6) ||
        (nc > 0 && (s2 == 4 + nc || s2 == 5 + nc)) ||
        (nc == 0 && s2 >= 6);
    const bool s1_is_channels =
        (s1 == 6) ||
        (nc > 0 && (s1 == 4 + nc || s1 == 5 + nc)) ||
        (nc == 0 && s1 >= 6);

    bool row_major;
    if (s2_is_channels && !s1_is_channels) {
        row_major = true;                 // [1, N, C]
    } else if (s1_is_channels && !s2_is_channels) {
        row_major = false;                // [1, C, N]
    } else {
        row_major = (s1 >= s2);           // 兜底：按尺寸
    }
    const int N = row_major ? s1 : s2;
    const int C = row_major ? s2 : s1;

    // 类别数推断：优先匹配 names_，其次按 4+nc / 5+nc 猜测
    bool has_obj = false;
    if (C == 6) {
        // end2end 布局，直接走专门分支
    } else if (nc > 0 && C == 4 + nc) {
        has_obj = false;
    } else if (nc > 0 && C == 5 + nc) {
        has_obj = true;
    } else if (nc > 0) {
        // names 数量与输出不匹配：报错提示
        std::fprintf(stderr,
                     "[detector] warning: output channels %d does not match "
                     "classes count %d (4+nc / 5+nc expected)\n",
                     C, nc);
        return results;
    } else {
        // 无类别文件：默认按含 obj 的 5+nc 猜测（YOLOv5/YOLOX 常见）
        has_obj = (C >= 6);
    }

    std::vector<cv::Rect> boxes;
    std::vector<float> scores;
    std::vector<int> class_ids;

    auto pushDet = [&](int class_id, float conf, float cx, float cy, float w, float h) {
        if (conf < conf_thr_) return;
        // letterbox 坐标 -> 原图坐标
        float x1 = (cx - w / 2.0f - lb.dw) / lb.scale;
        float y1 = (cy - h / 2.0f - lb.dh) / lb.scale;
        float x2 = (cx + w / 2.0f - lb.dw) / lb.scale;
        float y2 = (cy + h / 2.0f - lb.dh) / lb.scale;
        boxes.emplace_back(cv::Rect(cv::Point(static_cast<int>(std::lround(x1)),
                                              static_cast<int>(std::lround(y1))),
                                    cv::Point(static_cast<int>(std::lround(x2)),
                                              static_cast<int>(std::lround(y2)))));
        scores.push_back(conf);
        class_ids.push_back(class_id);
    };

    if (C == 6) {
        // ---- end2end：每行 x1,y1,x2,y2,conf,class_id（模型已 NMS） ----
        for (int i = 0; i < N; ++i) {
            const float* base = row_major ? out.ptr<float>(0, i)
                                          : out.ptr<float>(0) + i;
            const int stride = row_major ? 1 : N;  // 列主序时列内步长
            const float conf = base[4 * stride];
            if (conf < conf_thr_) continue;
            const int class_id = static_cast<int>(base[5 * stride]);
            // 直接构造原图坐标框
            const float x1 = (base[0 * stride] - lb.dw) / lb.scale;
            const float y1 = (base[1 * stride] - lb.dh) / lb.scale;
            const float x2 = (base[2 * stride] - lb.dw) / lb.scale;
            const float y2 = (base[3 * stride] - lb.dh) / lb.scale;
            boxes.emplace_back(cv::Rect(cv::Point(static_cast<int>(std::lround(x1)),
                                                  static_cast<int>(std::lround(y1))),
                                        cv::Point(static_cast<int>(std::lround(x2)),
                                                  static_cast<int>(std::lround(y2)))));
            scores.push_back(conf);
            class_ids.push_back(class_id);
        }
    } else {
        // ---- 原始布局：cx,cy,w,h,(obj),cls... ----
        const int cls_offset = has_obj ? 5 : 4;
        const int ncls = C - cls_offset;
        if (ncls <= 0) return results;

        for (int i = 0; i < N; ++i) {
            const float* base = row_major ? out.ptr<float>(0, i)
                                          : out.ptr<float>(0) + i;
            const int stride = row_major ? 1 : N;  // 列主序时列内步长
            const float cx = base[0 * stride];
            const float cy = base[1 * stride];
            const float w  = base[2 * stride];
            const float h  = base[3 * stride];

            float obj = 1.0f;
            if (has_obj) obj = base[4 * stride];

            // 找最高分类别
            int best_cls = 0;
            float best = -1.0f;
            for (int c = 0; c < ncls; ++c) {
                const float v = base[(cls_offset + c) * stride];
                if (v > best) { best = v; best_cls = c; }
            }
            const float conf = obj * best;
            pushDet(best_cls, conf, cx, cy, w, h);
        }
    }

    // ---- NMS（类内抑制，IoU 阈值） ----
    std::vector<int> keep;
    cv::dnn::NMSBoxes(boxes, scores, conf_thr_, iou_thr_, keep);
    results.reserve(keep.size());
    for (int idx : keep) {
        Detection d;
        d.class_id = class_ids[idx];
        d.conf = scores[idx];
        d.box = boxes[idx];
        results.push_back(d);
    }
    return results;
}

void Detector::draw(cv::Mat& annotated, const std::vector<Detection>& dets) const {
    for (const auto& d : dets) {
        cv::rectangle(annotated, d.box, cv::Scalar(0, 255, 0), 2);

        std::string label = (d.class_id >= 0 &&
                             d.class_id < static_cast<int>(names_.size()))
                                ? names_[d.class_id]
                                : "class_" + std::to_string(d.class_id);
        char buf[32];
        std::snprintf(buf, sizeof(buf), " %.2f", d.conf);
        label += buf;

        int baseline = 0;
        const cv::Size ts = cv::getTextSize(label, cv::FONT_HERSHEY_SIMPLEX,
                                            0.6, 1, &baseline);
        // 标签底条
        const cv::Point org(d.box.x, std::max(d.box.y, ts.height));
        cv::rectangle(annotated,
                      cv::Rect(org, cv::Size(ts.width + 6, ts.height + baseline + 2)),
                      cv::Scalar(0, 0, 0), cv::FILLED);
        cv::putText(annotated, label,
                    cv::Point(org.x + 3, org.y + ts.height),
                    cv::FONT_HERSHEY_SIMPLEX, 0.6,
                    cv::Scalar(0, 255, 0), 1, cv::LINE_AA);
    }
}

std::vector<Detection> Detector::detect(const cv::Mat& frame, cv::Mat& annotated,
                                        double* infer_ms) {
    std::vector<Detection> out;
    if (!loaded_ || frame.empty()) return out;

    const auto t0 = std::chrono::steady_clock::now();

    // ---- letterbox 预处理 ----
    LetterBox lb;
    const cv::Mat letter = letterbox(frame, input_size_, lb);

    // ---- blobFromImage：BGR->RGB, 1/255 归一化 ----
    cv::Mat blob = cv::dnn::blobFromImage(letter, 1.0 / 255.0,
                                          cv::Size(input_size_, input_size_),
                                          cv::Scalar(), true /*swapRB*/, false,
                                          CV_32F);

    // ---- 前向推理 ----
    net_.setInput(blob);
    std::vector<cv::Mat> outs;
    net_.forward(outs, net_.getUnconnectedOutLayersNames());

    // ---- 输出解析（支持多输出） ----
    for (const auto& o : outs) {
        auto dets = decodeOutput(o, lb);
        out.insert(out.end(), dets.begin(), dets.end());
    }

    if (infer_ms) {
        const auto ms = std::chrono::duration<double, std::milli>(
            std::chrono::steady_clock::now() - t0);
        *infer_ms = ms.count();
    }

    // ---- 绘制（annotated 非空时才画） ----
    if (!annotated.empty() && !out.empty()) draw(annotated, out);

    return out;
}

}  // namespace opencv_edge_vision