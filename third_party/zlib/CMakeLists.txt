# ZIP method 8 requires raw DEFLATE streams. Omit gzip file I/O.
add_library(ez_zlib STATIC
    adler32.c
    crc32.c
    deflate.c
    inffast.c
    inflate.c
    inftrees.c
    trees.c
    zutil.c
)
target_include_directories(ez_zlib PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}")
target_compile_definitions(ez_zlib PRIVATE NO_GZIP NO_GZCOMPRESS)
set_target_properties(ez_zlib PROPERTIES
    MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>"
)
if(MSVC)
    target_compile_options(ez_zlib PRIVATE /utf-8 /Gy)
endif()
