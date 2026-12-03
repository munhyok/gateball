// generated from rosidl_generator_c/resource/idl__struct.h.em
// with input from gateball_msgs:msg/GameState.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/game_state.h"


#ifndef GATEBALL_MSGS__MSG__DETAIL__GAME_STATE__STRUCT_H_
#define GATEBALL_MSGS__MSG__DETAIL__GAME_STATE__STRUCT_H_

#ifdef __cplusplus
extern "C"
{
#endif

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Constants defined in the message

// Include directives for member types
// Member 'game_id'
// Member 'game_mode'
// Member 'status'
// Member 'current_player_id'
// Member 'current_player_type'
// Member 'difficulty'
#include "rosidl_runtime_c/string.h"

/// Struct defined in msg/GameState in the package gateball_msgs.
typedef struct gateball_msgs__msg__GameState
{
  rosidl_runtime_c__String game_id;
  rosidl_runtime_c__String game_mode;
  rosidl_runtime_c__String status;
  int32_t turn_number;
  rosidl_runtime_c__String current_player_id;
  rosidl_runtime_c__String current_player_type;
  int32_t red_score;
  int32_t white_score;
  int32_t red_gate_progress;
  int32_t white_gate_progress;
  rosidl_runtime_c__String difficulty;
} gateball_msgs__msg__GameState;

// Struct for a sequence of gateball_msgs__msg__GameState.
typedef struct gateball_msgs__msg__GameState__Sequence
{
  gateball_msgs__msg__GameState * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__msg__GameState__Sequence;

#ifdef __cplusplus
}
#endif

#endif  // GATEBALL_MSGS__MSG__DETAIL__GAME_STATE__STRUCT_H_
