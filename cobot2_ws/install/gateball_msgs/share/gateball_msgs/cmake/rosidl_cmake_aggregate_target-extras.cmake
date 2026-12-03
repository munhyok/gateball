# generated from rosidl_cmake/cmake/rosidl_cmake_aggregate_target-extras.cmake.in

# Create a convenience aggregate target gateball_msgs::gateball_msgs
# that links all generated interface targets, so downstream packages can use
# a single modern CMake target name instead of ${gateball_msgs_TARGETS}.
if(gateball_msgs_TARGETS AND NOT TARGET gateball_msgs::gateball_msgs)
  add_library(gateball_msgs::gateball_msgs INTERFACE IMPORTED)
  set_target_properties(gateball_msgs::gateball_msgs PROPERTIES
    INTERFACE_LINK_LIBRARIES "${gateball_msgs_TARGETS}")
endif()
