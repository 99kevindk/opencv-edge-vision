# ===========================================================================
# 可执行：opencv_edge_vision
# 说明：OpenCV 为硬依赖（顶层 CMakeLists 已 find_package 并校验），
#       此处直接链接 ${OpenCV_LIBS}（含 core/imgproc/videoio/dnn，GUI 时含 highgui）。
# ===========================================================================
add_executable(opencv_edge_vision
    main.cpp
    config.cpp
    capture.cpp
    detector.cpp
    edge.cpp
    output.cpp
)
target_include_directories(opencv_edge_vision PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/../include
)
target_link_libraries(opencv_edge_vision PRIVATE ${OpenCV_LIBS})
