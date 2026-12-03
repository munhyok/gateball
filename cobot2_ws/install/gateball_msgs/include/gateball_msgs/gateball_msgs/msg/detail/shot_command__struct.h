// generated from rosidl_generator_c/resource/idl__struct.h.em
// with input from gateball_msgs:msg/ShotCommand.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/shot_command.h"


#ifndef GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__STRUCT_H_
#define GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__STRUCT_H_

#ifdef __cplusplus
extern "C"
{
#endif

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Constants defined in the message

// Include directives for member types
// Member 'sender'
// Member 'player_id'
#include "rosidl_runtime_c/string.h"

/// Struct defined in msg/ShotCommand in the package gateball_msgs.
typedef struct gateball_msgs__msg__ShotCommand
{
  rosidl_runtime_c__String sender;
  rosidl_runtime_c__String player_id;
  double aim_deg;
  double power_percent;
  double timestamp;
} gateball_msgs__msg__ShotCommand;

// Struct for a sequence of gateball_msgs__msg__ShotCommand.
typedef struct gateball_msgs__msg__ShotCommand__Sequence
{
  gateball_msgs__msg__ShotCommand * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__msg__ShotCommand__Sequence;

#ifdef __cplusplus
}
#endif

#endif  // GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__STRUCT_H_
