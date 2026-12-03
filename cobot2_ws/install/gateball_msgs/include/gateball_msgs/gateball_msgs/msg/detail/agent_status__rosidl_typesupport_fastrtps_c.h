// generated from rosidl_typesupport_fastrtps_c/resource/idl__rosidl_typesupport_fastrtps_c.h.em
// with input from gateball_msgs:msg/AgentStatus.idl
// generated code does not contain a copyright notice
#ifndef GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__ROSIDL_TYPESUPPORT_FASTRTPS_C_H_
#define GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__ROSIDL_TYPESUPPORT_FASTRTPS_C_H_


#include <stddef.h>
#include "rosidl_runtime_c/message_type_support_struct.h"
#include "rosidl_typesupport_interface/macros.h"
#include "gateball_msgs/msg/rosidl_typesupport_fastrtps_c__visibility_control.h"
#include "gateball_msgs/msg/detail/agent_status__struct.h"
#include "fastcdr/Cdr.h"

#ifdef __cplusplus
extern "C"
{
#endif

ROSIDL_TYPESUPPORT_FASTRTPS_C_PUBLIC_gateball_msgs
bool cdr_serialize_gateball_msgs__msg__AgentStatus(
  const gateball_msgs__msg__AgentStatus * ros_message,
  eprosima::fastcdr::Cdr & cdr);

ROSIDL_TYPESUPPORT_FASTRTPS_C_PUBLIC_gateball_msgs
bool cdr_deserialize_gateball_msgs__msg__AgentStatus(
  eprosima::fastcdr::Cdr &,
  gateball_msgs__msg__AgentStatus * ros_message);

ROSIDL_TYPESUPPORT_FASTRTPS_C_PUBLIC_gateball_msgs
size_t get_serialized_size_gateball_msgs__msg__AgentStatus(
  const void * untyped_ros_message,
  size_t current_alignment);

ROSIDL_TYPESUPPORT_FASTRTPS_C_PUBLIC_gateball_msgs
size_t max_serialized_size_gateball_msgs__msg__AgentStatus(
  bool & full_bounded,
  bool & is_plain,
  size_t current_alignment);

ROSIDL_TYPESUPPORT_FASTRTPS_C_PUBLIC_gateball_msgs
bool cdr_serialize_key_gateball_msgs__msg__AgentStatus(
  const gateball_msgs__msg__AgentStatus * ros_message,
  eprosima::fastcdr::Cdr & cdr);

ROSIDL_TYPESUPPORT_FASTRTPS_C_PUBLIC_gateball_msgs
size_t get_serialized_size_key_gateball_msgs__msg__AgentStatus(
  const void * untyped_ros_message,
  size_t current_alignment);

ROSIDL_TYPESUPPORT_FASTRTPS_C_PUBLIC_gateball_msgs
size_t max_serialized_size_key_gateball_msgs__msg__AgentStatus(
  bool & full_bounded,
  bool & is_plain,
  size_t current_alignment);

ROSIDL_TYPESUPPORT_FASTRTPS_C_PUBLIC_gateball_msgs
const rosidl_message_type_support_t *
ROSIDL_TYPESUPPORT_INTERFACE__MESSAGE_SYMBOL_NAME(rosidl_typesupport_fastrtps_c, gateball_msgs, msg, AgentStatus)();

#ifdef __cplusplus
}
#endif

#endif  // GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__ROSIDL_TYPESUPPORT_FASTRTPS_C_H_
