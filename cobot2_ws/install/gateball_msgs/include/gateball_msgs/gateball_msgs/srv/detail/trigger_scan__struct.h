// generated from rosidl_generator_c/resource/idl__struct.h.em
// with input from gateball_msgs:srv/TriggerScan.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/srv/trigger_scan.h"


#ifndef GATEBALL_MSGS__SRV__DETAIL__TRIGGER_SCAN__STRUCT_H_
#define GATEBALL_MSGS__SRV__DETAIL__TRIGGER_SCAN__STRUCT_H_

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
// Member 'scan_trigger'
#include "rosidl_runtime_c/string.h"

/// Struct defined in srv/TriggerScan in the package gateball_msgs.
typedef struct gateball_msgs__srv__TriggerScan_Request
{
  rosidl_runtime_c__String game_id;
  rosidl_runtime_c__String scan_trigger;
} gateball_msgs__srv__TriggerScan_Request;

// Struct for a sequence of gateball_msgs__srv__TriggerScan_Request.
typedef struct gateball_msgs__srv__TriggerScan_Request__Sequence
{
  gateball_msgs__srv__TriggerScan_Request * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__srv__TriggerScan_Request__Sequence;

// Constants defined in the message

// Include directives for member types
// Member 'scan_id'
// Member 'message'
// already included above
// #include "rosidl_runtime_c/string.h"

/// Struct defined in srv/TriggerScan in the package gateball_msgs.
typedef struct gateball_msgs__srv__TriggerScan_Response
{
  bool success;
  rosidl_runtime_c__String scan_id;
  rosidl_runtime_c__String message;
} gateball_msgs__srv__TriggerScan_Response;

// Struct for a sequence of gateball_msgs__srv__TriggerScan_Response.
typedef struct gateball_msgs__srv__TriggerScan_Response__Sequence
{
  gateball_msgs__srv__TriggerScan_Response * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__srv__TriggerScan_Response__Sequence;

// Constants defined in the message

// Include directives for member types
// Member 'info'
#include "service_msgs/msg/detail/service_event_info__struct.h"

// constants for array fields with an upper bound
// request
enum
{
  gateball_msgs__srv__TriggerScan_Event__request__MAX_SIZE = 1
};
// response
enum
{
  gateball_msgs__srv__TriggerScan_Event__response__MAX_SIZE = 1
};

/// Struct defined in srv/TriggerScan in the package gateball_msgs.
typedef struct gateball_msgs__srv__TriggerScan_Event
{
  service_msgs__msg__ServiceEventInfo info;
  gateball_msgs__srv__TriggerScan_Request__Sequence request;
  gateball_msgs__srv__TriggerScan_Response__Sequence response;
} gateball_msgs__srv__TriggerScan_Event;

// Struct for a sequence of gateball_msgs__srv__TriggerScan_Event.
typedef struct gateball_msgs__srv__TriggerScan_Event__Sequence
{
  gateball_msgs__srv__TriggerScan_Event * data;
  /// The number of valid items in data
  size_t size;
  /// The number of allocated items in data
  size_t capacity;
} gateball_msgs__srv__TriggerScan_Event__Sequence;

#ifdef __cplusplus
}
#endif

#endif  // GATEBALL_MSGS__SRV__DETAIL__TRIGGER_SCAN__STRUCT_H_
