// generated from rosidl_generator_c/resource/idl__struct.h.em
// with input from gateball_msgs:msg/FieldScan.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/field_scan.h"


#ifndef GATEBALL_MSGS__MSG__DETAIL__FIELD_SCAN__STRUCT_H_
#define GATEBALL_MSGS__MSG__DETAIL__FIELD_SCAN__STRUCT_H_

#ifdef __cplusplus
extern "C"
{
#endif

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Constants defined in the message

// Include directives for member types
// Member 'header'
#include "std_msgs/msg/detail/header__struct.h"
// Member 'game_id'
// Member 'scan_trigger'
// Member 'ball_ids'
// Member 'ball_colors'
#include "rosidl_runtime_c/string.h"
// Member 'ball_positions'
// Member 'gate_positions'
#include "geometry_msgs/msg/detail/point__struct.h"
// Member 'balls_in_bounds'
// Member 'gate_numbers'
// Member 'gate_angles_deg'
#include "rosidl_runtime_c/primitives_sequence.h"

/// Struct defined in msg/FieldScan in the package gateball_msgs.
typedef struct gateball_msgs__msg__FieldScan
{
  std_msgs__msg__Header header;
  rosidl_runtime_c__String game_id;
  rosidl_runtime_c__String scan_trigger;
  rosidl_runtime_c__String__Sequence ball_ids;
  rosidl_runtime_c__String__Sequence ball_colors;
  geometry_msgs__msg__Point__Sequence ball_positions;
  rosidl_runtime_c__boolean__Sequence balls_in_bounds;
  rosidl_runtime_c__int32__Sequence gate_numbers;
  geometry_msgs__msg__Point__Sequence gate_positions;
  rosidl_runtime_c__double__Sequence gate_angles_deg;
} gateball_msgs__msg__FieldScan;

// Struct for a sequence of gateball_msgs__msg__FieldScan.
typedef struct gateball_msgs__msg__FieldScan__Sequence
{
  gateball_msgs__msg__FieldScan * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__msg__FieldScan__Sequence;

#ifdef __cplusplus
}
#endif

#endif  // GATEBALL_MSGS__MSG__DETAIL__FIELD_SCAN__STRUCT_H_
