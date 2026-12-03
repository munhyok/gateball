# generated from rosidl_cmake/cmake/rosidl_cmake_aggregate_target-extras.cmake.in

# Create a convenience aggregate target od_msg::od_msg
# that links all generated interface targets, so downstream packages can use
# a single modern CMake target name instead of ${od_msg_TARGETS}.
if(od_msg_TARGETS AND NOT TARGET od_msg::od_msg)
  add_library(od_msg::od_msg INTERFACE IMPORTED)
  set_target_properties(od_msg::od_msg PROPERTIES
    INTERFACE_LINK_LIBRARIES "${od_msg_TARGETS}")
endif()
