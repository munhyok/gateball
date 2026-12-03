// generated from rosidl_generator_c/resource/idl__struct.h.em
// with input from gateball_msgs:action/StrikeBall.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/action/strike_ball.h"


#ifndef GATEBALL_MSGS__ACTION__DETAIL__STRIKE_BALL__STRUCT_H_
#define GATEBALL_MSGS__ACTION__DETAIL__STRIKE_BALL__STRUCT_H_

#ifdef __cplusplus
extern "C"
{
#endif

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>


// Constants defined in the message

// Include directives for member types
// Member 'player_id'
#include "rosidl_runtime_c/string.h"

/// Struct defined in action/StrikeBall in the package gateball_msgs.
typedef struct gateball_msgs__action__StrikeBall_Goal
{
  rosidl_runtime_c__String player_id;
  double target_x;
  double target_y;
  double aim_direction_deg;
  double intensity_percent;
} gateball_msgs__action__StrikeBall_Goal;

// Struct for a sequence of gateball_msgs__action__StrikeBall_Goal.
typedef struct gateball_msgs__action__StrikeBall_Goal__Sequence
{
  gateball_msgs__action__StrikeBall_Goal * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__action__StrikeBall_Goal__Sequence;

// Constants defined in the message

// Include directives for member types
// Member 'failure_reason'
// already included above
// #include "rosidl_runtime_c/string.h"

/// Struct defined in action/StrikeBall in the package gateball_msgs.
typedef struct gateball_msgs__action__StrikeBall_Result
{
  bool success;
  bool contact_confirmed;
  double peak_force_n;
  rosidl_runtime_c__String failure_reason;
} gateball_msgs__action__StrikeBall_Result;

// Struct for a sequence of gateball_msgs__action__StrikeBall_Result.
typedef struct gateball_msgs__action__StrikeBall_Result__Sequence
{
  gateball_msgs__action__StrikeBall_Result * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__action__StrikeBall_Result__Sequence;

// Constants defined in the message

// Include directives for member types
// Member 'current_phase'
// already included above
// #include "rosidl_runtime_c/string.h"

/// Struct defined in action/StrikeBall in the package gateball_msgs.
typedef struct gateball_msgs__action__StrikeBall_Feedback
{
  rosidl_runtime_c__String current_phase;
} gateball_msgs__action__StrikeBall_Feedback;

// Struct for a sequence of gateball_msgs__action__StrikeBall_Feedback.
typedef struct gateball_msgs__action__StrikeBall_Feedback__Sequence
{
  gateball_msgs__action__StrikeBall_Feedback * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__action__StrikeBall_Feedback__Sequence;

// Constants defined in the message

// Include directives for member types
// Member 'goal_id'
#include "unique_identifier_msgs/msg/detail/uuid__struct.h"
// Member 'goal'
#include "gateball_msgs/action/detail/strike_ball__struct.h"

/// Struct defined in action/StrikeBall in the package gateball_msgs.
typedef struct gateball_msgs__action__StrikeBall_SendGoal_Request
{
  unique_identifier_msgs__msg__UUID goal_id;
  gateball_msgs__action__StrikeBall_Goal goal;
} gateball_msgs__action__StrikeBall_SendGoal_Request;

// Struct for a sequence of gateball_msgs__action__StrikeBall_SendGoal_Request.
typedef struct gateball_msgs__action__StrikeBall_SendGoal_Request__Sequence
{
  gateball_msgs__action__StrikeBall_SendGoal_Request * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__action__StrikeBall_SendGoal_Request__Sequence;

// Constants defined in the message

// Include directives for member types
// Member 'stamp'
#include "builtin_interfaces/msg/detail/time__struct.h"

/// Struct defined in action/StrikeBall in the package gateball_msgs.
typedef struct gateball_msgs__action__StrikeBall_SendGoal_Response
{
  bool accepted;
  builtin_interfaces__msg__Time stamp;
} gateball_msgs__action__StrikeBall_SendGoal_Response;

// Struct for a sequence of gateball_msgs__action__StrikeBall_SendGoal_Response.
typedef struct gateball_msgs__action__StrikeBall_SendGoal_Response__Sequence
{
  gateball_msgs__action__StrikeBall_SendGoal_Response * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__action__StrikeBall_SendGoal_Response__Sequence;

// Constants defined in the message

// Include directives for member types
// Member 'info'
#include "service_msgs/msg/detail/service_event_info__struct.h"

// constants for array fields with an upper bound
// request
enum
{
  gateball_msgs__action__StrikeBall_SendGoal_Event__request__MAX_SIZE = 1
};
// response
enum
{
  gateball_msgs__action__StrikeBall_SendGoal_Event__response__MAX_SIZE = 1
};

/// Struct defined in action/StrikeBall in the package gateball_msgs.
typedef struct gateball_msgs__action__StrikeBall_SendGoal_Event
{
  service_msgs__msg__ServiceEventInfo info;
  gateball_msgs__action__StrikeBall_SendGoal_Request__Sequence request;
  gateball_msgs__action__StrikeBall_SendGoal_Response__Sequence response;
} gateball_msgs__action__StrikeBall_SendGoal_Event;

// Struct for a sequence of gateball_msgs__action__StrikeBall_SendGoal_Event.
typedef struct gateball_msgs__action__StrikeBall_SendGoal_Event__Sequence
{
  gateball_msgs__action__StrikeBall_SendGoal_Event * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__action__StrikeBall_SendGoal_Event__Sequence;

// Constants defined in the message

// Include directives for member types
// Member 'goal_id'
// already included above
// #include "unique_identifier_msgs/msg/detail/uuid__struct.h"

/// Struct defined in action/StrikeBall in the package gateball_msgs.
typedef struct gateball_msgs__action__StrikeBall_GetResult_Request
{
  unique_identifier_msgs__msg__UUID goal_id;
} gateball_msgs__action__StrikeBall_GetResult_Request;

// Struct for a sequence of gateball_msgs__action__StrikeBall_GetResult_Request.
typedef struct gateball_msgs__action__StrikeBall_GetResult_Request__Sequence
{
  gateball_msgs__action__StrikeBall_GetResult_Request * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__action__StrikeBall_GetResult_Request__Sequence;

// Constants defined in the message

// Include directives for member types
// Member 'result'
// already included above
// #include "gateball_msgs/action/detail/strike_ball__struct.h"

/// Struct defined in action/StrikeBall in the package gateball_msgs.
typedef struct gateball_msgs__action__StrikeBall_GetResult_Response
{
  int8_t status;
  gateball_msgs__action__StrikeBall_Result result;
} gateball_msgs__action__StrikeBall_GetResult_Response;

// Struct for a sequence of gateball_msgs__action__StrikeBall_GetResult_Response.
typedef struct gateball_msgs__action__StrikeBall_GetResult_Response__Sequence
{
  gateball_msgs__action__StrikeBall_GetResult_Response * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__action__StrikeBall_GetResult_Response__Sequence;

// Constants defined in the message

// Include directives for member types
// Member 'info'
// already included above
// #include "service_msgs/msg/detail/service_event_info__struct.h"

// constants for array fields with an upper bound
// request
enum
{
  gateball_msgs__action__StrikeBall_GetResult_Event__request__MAX_SIZE = 1
};
// response
enum
{
  gateball_msgs__action__StrikeBall_GetResult_Event__response__MAX_SIZE = 1
};

/// Struct defined in action/StrikeBall in the package gateball_msgs.
typedef struct gateball_msgs__action__StrikeBall_GetResult_Event
{
  service_msgs__msg__ServiceEventInfo info;
  gateball_msgs__action__StrikeBall_GetResult_Request__Sequence request;
  gateball_msgs__action__StrikeBall_GetResult_Response__Sequence response;
} gateball_msgs__action__StrikeBall_GetResult_Event;

// Struct for a sequence of gateball_msgs__action__StrikeBall_GetResult_Event.
typedef struct gateball_msgs__action__StrikeBall_GetResult_Event__Sequence
{
  gateball_msgs__action__StrikeBall_GetResult_Event * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__action__StrikeBall_GetResult_Event__Sequence;

// Constants defined in the message

// Include directives for member types
// Member 'goal_id'
// already included above
// #include "unique_identifier_msgs/msg/detail/uuid__struct.h"
// Member 'feedback'
// already included above
// #include "gateball_msgs/action/detail/strike_ball__struct.h"

/// Struct defined in action/StrikeBall in the package gateball_msgs.
typedef struct gateball_msgs__action__StrikeBall_FeedbackMessage
{
  unique_identifier_msgs__msg__UUID goal_id;
  gateball_msgs__action__StrikeBall_Feedback feedback;
} gateball_msgs__action__StrikeBall_FeedbackMessage;

// Struct for a sequence of gateball_msgs__action__StrikeBall_FeedbackMessage.
typedef struct gateball_msgs__action__StrikeBall_FeedbackMessage__Sequence
{
  gateball_msgs__action__StrikeBall_FeedbackMessage * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__action__StrikeBall_FeedbackMessage__Sequence;

#ifdef __cplusplus
}
#endif

#endif  // GATEBALL_MSGS__ACTION__DETAIL__STRIKE_BALL__STRUCT_H_
