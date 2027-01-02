cmake_minimum_required(VERSION 3.21)
project(ExtremeZip VERSION 1.9.1 LANGUAGES C CXX RC)
if(NOT WIN32 OR NOT MSVC OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
  message(FATAL_ERROR "Use MSVC x64 on Windows.")
endif()
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_subdirectory(third_party/zstd)
add_subdirectory(third_party/zlib)
add_compile_definitions(UNICODE _UNICODE NOMINMAX WIN32_LEAN_AND_MEAN _WIN32_WINNT=0x0A00)
add_compile_options("$<$<COMPILE_LANGUAGE:CXX>:/utf-8;/W4;/permissive-;/EHsc>")
include_directories(src)
add_library(ezcore STATIC src/io.cpp src/log.cpp src/crypto.cpp src/zip.cpp src/pair.cpp
                         src/pack.cpp src/restore.cpp src/toolzip.cpp src/compact.cpp
                         src/compress.cpp src/decompress.cpp src/launcher.cpp src/smart.cpp)
target_link_libraries(ezcore PUBLIC ez_zstd ez_zlib bcrypt comctl32 shell32 ole32 uuid gdi32 user32)
set(UI src/main.cpp src/gui.cpp src/paint.cpp src/app.rc)
add_executable(Reader WIN32 ${UI})
target_compile_definitions(Reader PRIVATE EZ_READER)
set(embed "${CMAKE_CURRENT_BINARY_DIR}/embed-$<CONFIG>.rc")
add_custom_command(OUTPUT "${embed}"
  COMMAND "${CMAKE_COMMAND}" "-DSTUB=$<TARGET_FILE:Reader>" "-DOUT=${embed}" -P "${CMAKE_CURRENT_SOURCE_DIR}/embed.cmake"
  DEPENDS Reader "${CMAKE_CURRENT_SOURCE_DIR}/embed.cmake"
  VERBATIM)
add_executable(ExtremeZip WIN32 ${UI} "${embed}")
foreach(app Reader ExtremeZip)
  target_link_libraries(${app} PRIVATE ezcore)
  target_link_options(${app} PRIVATE /MANIFEST:NO /DYNAMICBASE /NXCOMPAT /HIGHENTROPYVA)
endforeach()
include(CTest)
if(BUILD_TESTING)
  find_package(Python3 3.10 QUIET COMPONENTS Interpreter)
  if(Python3_Interpreter_FOUND)
    add_executable(NativeChecks tests/native.cpp src/gui.cpp src/paint.cpp src/app.rc "${embed}")
    add_dependencies(NativeChecks ExtremeZip)
    target_link_libraries(NativeChecks PRIVATE ezcore)
    target_link_options(NativeChecks PRIVATE /MANIFEST:NO)
    add_test(NAME native_checks COMMAND "${Python3_EXECUTABLE}" -X utf8 -B
             "${CMAKE_CURRENT_SOURCE_DIR}/tests/native_checks.py"
             "$<TARGET_FILE:ExtremeZip>" "$<TARGET_FILE:NativeChecks>")
    add_test(NAME precheck18 COMMAND "${Python3_EXECUTABLE}" -X utf8 -B
             "${CMAKE_CURRENT_SOURCE_DIR}/tests/precheck18.py"
             "$<TARGET_FILE:ExtremeZip>" "$<TARGET_FILE:Reader>")
    foreach(test integration adversarial compression gui_smoke negative15 settings16 gui16 smart17 download_zone)
      add_test(NAME ${test} COMMAND "${Python3_EXECUTABLE}" -X utf8 -B
               "${CMAKE_CURRENT_SOURCE_DIR}/tests/${test}.py" "$<TARGET_FILE:ExtremeZip>")
    endforeach()
    foreach(part cli gui)
      add_test(NAME restricted191_${part} COMMAND "${Python3_EXECUTABLE}" -X utf8 -B
               "${CMAKE_CURRENT_SOURCE_DIR}/tests/restricted191.py" "$<TARGET_FILE:ExtremeZip>" "--${part}")
    endforeach()
    set_tests_properties(integration adversarial compression negative15 settings16 smart17 download_zone restricted191_cli
                         PROPERTIES LABELS "cli" TIMEOUT 600)
    set_tests_properties(native_checks precheck18 gui_smoke gui16 restricted191_gui
                         PROPERTIES LABELS "desktop" TIMEOUT 300)
  endif()
endif()
