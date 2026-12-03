// generated from rosidl_generator_c/resource/idl__struct.h.em
// with input from gateball_msgs:msg/AgentStatus.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/agent_status.h"


#ifndef GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__STRUCT_H_
#define GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__STRUCT_H_

#ifdef __cplusplus
extern "C"
{
#endif

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Constants defined in the message

// Include directives for member types
// Member 'state'
// Member 'source'
// Member 'text'
// Member 'game_id'
#include "rosidl_runtime_c/string.h"

/// Struct defined in msg/AgentStatus in the package gateball_msgs.
typedef struct gateball_msgs__msg__AgentStatus
{
  rosidl_runtime_c__String state;
  rosidl_runtime_c__String source;
  rosidl_runtime_c__String text;
  rosidl_runtime_c__String game_id;
} gateball_msgs__msg__AgentStatus;

// Struct for a sequence of gateball_msgs__msg__AgentStatus.
typedef struct gateball_msgs__msg__AgentStatus__Sequence
{
  gateball_msgs__msg__AgentStatus * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__msg__AgentStatus__Sequence;

#ifdef __cplusplus
}
#endif

#endif  // GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__STRUCT_H_
