// generated from rosidl_generator_cpp/resource/idl__traits.hpp.em
// with input from gateball_msgs:action/StrikeBall.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/action/strike_ball.hpp"


#ifndef GATEBALL_MSGS__ACTION__DETAIL__STRIKE_BALL__TRAITS_HPP_
#define GATEBALL_MSGS__ACTION__DETAIL__STRIKE_BALL__TRAITS_HPP_

#include <stdint.h>

#include <sstream>
#include <string>
#include <type_traits>

#include "gateball_msgs/action/detail/strike_ball__struct.hpp"
#include "rosidl_runtime_cpp/traits.hpp"

namespace gateball_msgs
{

namespace action
{

inline void to_flow_style_yaml(
  const StrikeBall_Goal & msg,
  std::ostream & out)
{
  out << "{";
  // member: player_id
  {
    out << "player_id: ";
    rosidl_generator_traits::value_to_yaml(msg.player_id, out);
    out << ", ";
  }

  // member: target_x
  {
    out << "target_x: ";
    rosidl_generator_traits::value_to_yaml(msg.target_x, out);
    out << ", ";
  }

  // member: target_y
  {
    out << "target_y: ";
    rosidl_generator_traits::value_to_yaml(msg.target_y, out);
    out << ", ";
  }

  // member: aim_direction_deg
  {
    out << "aim_direction_deg: ";
    rosidl_generator_traits::value_to_yaml(msg.aim_direction_deg, out);
    out << ", ";
  }

  // member: intensity_percent
  {
    out << "intensity_percent: ";
    rosidl_generator_traits::value_to_yaml(msg.intensity_percent, out);
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const StrikeBall_Goal & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: player_id
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "player_id: ";
    rosidl_generator_traits::value_to_yaml(msg.player_id, out);
    out << "\n";
  }

  // member: target_x
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "target_x: ";
    rosidl_generator_traits::value_to_yaml(msg.target_x, out);
    out << "\n";
  }

  // member: target_y
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "target_y: ";
    rosidl_generator_traits::value_to_yaml(msg.target_y, out);
    out << "\n";
  }

  // member: aim_direction_deg
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "aim_direction_deg: ";
    rosidl_generator_traits::value_to_yaml(msg.aim_direction_deg, out);
    out << "\n";
  }

  // member: intensity_percent
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "intensity_percent: ";
    rosidl_generator_traits::value_to_yaml(msg.intensity_percent, out);
    out << "\n";
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const StrikeBall_Goal & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace action

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::action::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::action::StrikeBall_Goal & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::action::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::action::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::action::StrikeBall_Goal & msg)
{
  return gateball_msgs::action::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::action::StrikeBall_Goal>()
{
  return "gateball_msgs::action::StrikeBall_Goal";
}

template<>
inline const char * name<gateball_msgs::action::StrikeBall_Goal>()
{
  return "gateball_msgs/action/StrikeBall_Goal";
}

template<>
struct has_fixed_size<gateball_msgs::action::StrikeBall_Goal>
  : std::integral_constant<bool, false> {};

template<>
struct has_bounded_size<gateball_msgs::action::StrikeBall_Goal>
  : std::integral_constant<bool, false> {};

template<>
struct is_message<gateball_msgs::action::StrikeBall_Goal>
  : std::true_type {};

}  // namespace rosidl_generator_traits

namespace gateball_msgs
{

namespace action
{

inline void to_flow_style_yaml(
  const StrikeBall_Result & msg,
  std::ostream & out)
{
  out << "{";
  // member: success
  {
    out << "success: ";
    rosidl_generator_traits::value_to_yaml(msg.success, out);
    out << ", ";
  }

  // member: contact_confirmed
  {
    out << "contact_confirmed: ";
    rosidl_generator_traits::value_to_yaml(msg.contact_confirmed, out);
    out << ", ";
  }

  // member: peak_force_n
  {
    out << "peak_force_n: ";
    rosidl_generator_traits::value_to_yaml(msg.peak_force_n, out);
    out << ", ";
  }

  // member: failure_reason
  {
    out << "failure_reason: ";
    rosidl_generator_traits::value_to_yaml(msg.failure_reason, out);
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const StrikeBall_Result & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: success
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "success: ";
    rosidl_generator_traits::value_to_yaml(msg.success, out);
    out << "\n";
  }

  // member: contact_confirmed
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "contact_confirmed: ";
    rosidl_generator_traits::value_to_yaml(msg.contact_confirmed, out);
    out << "\n";
  }

  // member: peak_force_n
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "peak_force_n: ";
    rosidl_generator_traits::value_to_yaml(msg.peak_force_n, out);
    out << "\n";
  }

  // member: failure_reason
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "failure_reason: ";
    rosidl_generator_traits::value_to_yaml(msg.failure_reason, out);
    out << "\n";
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const StrikeBall_Result & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace action

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::action::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::action::StrikeBall_Result & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::action::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::action::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::action::StrikeBall_Result & msg)
{
  return gateball_msgs::action::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::action::StrikeBall_Result>()
{
  return "gateball_msgs::action::StrikeBall_Result";
}

template<>
inline const char * name<gateball_msgs::action::StrikeBall_Result>()
{
  return "gateball_msgs/action/StrikeBall_Result";
}

template<>
struct has_fixed_size<gateball_msgs::action::StrikeBall_Result>
  : std::integral_constant<bool, false> {};

template<>
struct has_bounded_size<gateball_msgs::action::StrikeBall_Result>
  : std::integral_constant<bool, false> {};

template<>
struct is_message<gateball_msgs::action::StrikeBall_Result>
  : std::true_type {};

}  // namespace rosidl_generator_traits

namespace gateball_msgs
{

namespace action
{

inline void to_flow_style_yaml(
  const StrikeBall_Feedback & msg,
  std::ostream & out)
{
  out << "{";
  // member: current_phase
  {
    out << "current_phase: ";
    rosidl_generator_traits::value_to_yaml(msg.current_phase, out);
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const StrikeBall_Feedback & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: current_phase
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "current_phase: ";
    rosidl_generator_traits::value_to_yaml(msg.current_phase, out);
    out << "\n";
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const StrikeBall_Feedback & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace action

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::action::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::action::StrikeBall_Feedback & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::action::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::action::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::action::StrikeBall_Feedback & msg)
{
  return gateball_msgs::action::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::action::StrikeBall_Feedback>()
{
  return "gateball_msgs::action::StrikeBall_Feedback";
}

template<>
inline const char * name<gateball_msgs::action::StrikeBall_Feedback>()
{
  return "gateball_msgs/action/StrikeBall_Feedback";
}

template<>
struct has_fixed_size<gateball_msgs::action::StrikeBall_Feedback>
  : std::integral_constant<bool, false> {};

template<>
struct has_bounded_size<gateball_msgs::action::StrikeBall_Feedback>
  : std::integral_constant<bool, false> {};

template<>
struct is_message<gateball_msgs::action::StrikeBall_Feedback>
  : std::true_type {};

}  // namespace rosidl_generator_traits

// Include directives for member types
// Member 'goal_id'
#include "unique_identifier_msgs/msg/detail/uuid__traits.hpp"
// Member 'goal'
#include "gateball_msgs/action/detail/strike_ball__traits.hpp"

namespace gateball_msgs
{

namespace action
{

inline void to_flow_style_yaml(
  const StrikeBall_SendGoal_Request & msg,
  std::ostream & out)
{
  out << "{";
  // member: goal_id
  {
    out << "goal_id: ";
    to_flow_style_yaml(msg.goal_id, out);
    out << ", ";
  }

  // member: goal
  {
    out << "goal: ";
    to_flow_style_yaml(msg.goal, out);
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const StrikeBall_SendGoal_Request & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: goal_id
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "goal_id:\n";
    to_block_style_yaml(msg.goal_id, out, indentation + 2);
  }

  // member: goal
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "goal:\n";
    to_block_style_yaml(msg.goal, out, indentation + 2);
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const StrikeBall_SendGoal_Request & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace action

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::action::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::action::StrikeBall_SendGoal_Request & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::action::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::action::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::action::StrikeBall_SendGoal_Request & msg)
{
  return gateball_msgs::action::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::action::StrikeBall_SendGoal_Request>()
{
  return "gateball_msgs::action::StrikeBall_SendGoal_Request";
}

template<>
inline const char * name<gateball_msgs::action::StrikeBall_SendGoal_Request>()
{
  return "gateball_msgs/action/StrikeBall_SendGoal_Request";
}

template<>
struct has_fixed_size<gateball_msgs::action::StrikeBall_SendGoal_Request>
  : std::integral_constant<bool, has_fixed_size<gateball_msgs::action::StrikeBall_Goal>::value && has_fixed_size<unique_identifier_msgs::msg::UUID>::value> {};

template<>
struct has_bounded_size<gateball_msgs::action::StrikeBall_SendGoal_Request>
  : std::integral_constant<bool, has_bounded_size<gateball_msgs::action::StrikeBall_Goal>::value && has_bounded_size<unique_identifier_msgs::msg::UUID>::value> {};

template<>
struct is_message<gateball_msgs::action::StrikeBall_SendGoal_Request>
  : std::true_type {};

}  // namespace rosidl_generator_traits

// Include directives for member types
// Member 'stamp'
#include "builtin_interfaces/msg/detail/time__traits.hpp"

namespace gateball_msgs
{

namespace action
{

inline void to_flow_style_yaml(
  const StrikeBall_SendGoal_Response & msg,
  std::ostream & out)
{
  out << "{";
  // member: accepted
  {
    out << "accepted: ";
    rosidl_generator_traits::value_to_yaml(msg.accepted, out);
    out << ", ";
  }

  // member: stamp
  {
    out << "stamp: ";
    to_flow_style_yaml(msg.stamp, out);
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const StrikeBall_SendGoal_Response & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: accepted
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "accepted: ";
    rosidl_generator_traits::value_to_yaml(msg.accepted, out);
    out << "\n";
  }

  // member: stamp
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "stamp:\n";
    to_block_style_yaml(msg.stamp, out, indentation + 2);
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const StrikeBall_SendGoal_Response & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace action

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::action::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::action::StrikeBall_SendGoal_Response & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::action::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::action::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::action::StrikeBall_SendGoal_Response & msg)
{
  return gateball_msgs::action::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::action::StrikeBall_SendGoal_Response>()
{
  return "gateball_msgs::action::StrikeBall_SendGoal_Response";
}

template<>
inline const char * name<gateball_msgs::action::StrikeBall_SendGoal_Response>()
{
  return "gateball_msgs/action/StrikeBall_SendGoal_Response";
}

template<>
struct has_fixed_size<gateball_msgs::action::StrikeBall_SendGoal_Response>
  : std::integral_constant<bool, has_fixed_size<builtin_interfaces::msg::Time>::value> {};

template<>
struct has_bounded_size<gateball_msgs::action::StrikeBall_SendGoal_Response>
  : std::integral_constant<bool, has_bounded_size<builtin_interfaces::msg::Time>::value> {};

template<>
struct is_message<gateball_msgs::action::StrikeBall_SendGoal_Response>
  : std::true_type {};

}  // namespace rosidl_generator_traits

// Include directives for member types
// Member 'info'
#include "service_msgs/msg/detail/service_event_info__traits.hpp"

namespace gateball_msgs
{

namespace action
{

inline void to_flow_style_yaml(
  const StrikeBall_SendGoal_Event & msg,
  std::ostream & out)
{
  out << "{";
  // member: info
  {
    out << "info: ";
    to_flow_style_yaml(msg.info, out);
    out << ", ";
  }

  // member: request
  {
    if (msg.request.size() == 0) {
      out << "request: []";
    } else {
      out << "request: [";
      size_t pending_items = msg.request.size();
      for (auto item : msg.request) {
        to_flow_style_yaml(item, out);
        if (--pending_items > 0) {
          out << ", ";
        }
      }
      out << "]";
    }
    out << ", ";
  }

  // member: response
  {
    if (msg.response.size() == 0) {
      out << "response: []";
    } else {
      out << "response: [";
      size_t pending_items = msg.response.size();
      for (auto item : msg.response) {
        to_flow_style_yaml(item, out);
        if (--pending_items > 0) {
          out << ", ";
        }
      }
      out << "]";
    }
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const StrikeBall_SendGoal_Event & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: info
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "info:\n";
    to_block_style_yaml(msg.info, out, indentation + 2);
  }

  // member: request
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    if (msg.request.size() == 0) {
      out << "request: []\n";
    } else {
      out << "request:\n";
      for (auto item : msg.request) {
        if (indentation > 0) {
          out << std::string(indentation, ' ');
        }
        out << "-\n";
        to_block_style_yaml(item, out, indentation + 2);
      }
    }
  }

  // member: response
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    if (msg.response.size() == 0) {
      out << "response: []\n";
    } else {
      out << "response:\n";
      for (auto item : msg.response) {
        if (indentation > 0) {
          out << std::string(indentation, ' ');
        }
        out << "-\n";
        to_block_style_yaml(item, out, indentation + 2);
      }
    }
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const StrikeBall_SendGoal_Event & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace action

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::action::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::action::StrikeBall_SendGoal_Event & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::action::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::action::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::action::StrikeBall_SendGoal_Event & msg)
{
  return gateball_msgs::action::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::action::StrikeBall_SendGoal_Event>()
{
  return "gateball_msgs::action::StrikeBall_SendGoal_Event";
}

template<>
inline const char * name<gateball_msgs::action::StrikeBall_SendGoal_Event>()
{
  return "gateball_msgs/action/StrikeBall_SendGoal_Event";
}

template<>
struct has_fixed_size<gateball_msgs::action::StrikeBall_SendGoal_Event>
  : std::integral_constant<bool, false> {};

template<>
struct has_bounded_size<gateball_msgs::action::StrikeBall_SendGoal_Event>
  : std::integral_constant<bool, has_bounded_size<gateball_msgs::action::StrikeBall_SendGoal_Request>::value && has_bounded_size<gateball_msgs::action::StrikeBall_SendGoal_Response>::value && has_bounded_size<service_msgs::msg::ServiceEventInfo>::value> {};

template<>
struct is_message<gateball_msgs::action::StrikeBall_SendGoal_Event>
  : std::true_type {};

}  // namespace rosidl_generator_traits

namespace rosidl_generator_traits
{

template<>
inline const char * data_type<gateball_msgs::action::StrikeBall_SendGoal>()
{
  return "gateball_msgs::action::StrikeBall_SendGoal";
}

template<>
inline const char * name<gateball_msgs::action::StrikeBall_SendGoal>()
{
  return "gateball_msgs/action/StrikeBall_SendGoal";
}

template<>
struct has_fixed_size<gateball_msgs::action::StrikeBall_SendGoal>
  : std::integral_constant<
    bool,
    has_fixed_size<gateball_msgs::action::StrikeBall_SendGoal_Request>::value &&
    has_fixed_size<gateball_msgs::action::StrikeBall_SendGoal_Response>::value
  >
{
};

template<>
struct has_bounded_size<gateball_msgs::action::StrikeBall_SendGoal>
  : std::integral_constant<
    bool,
    has_bounded_size<gateball_msgs::action::StrikeBall_SendGoal_Request>::value &&
    has_bounded_size<gateball_msgs::action::StrikeBall_SendGoal_Response>::value
  >
{
};

template<>
struct is_service<gateball_msgs::action::StrikeBall_SendGoal>
  : std::true_type
{
};

template<>
struct is_service_request<gateball_msgs::action::StrikeBall_SendGoal_Request>
  : std::true_type
{
};

template<>
struct is_service_response<gateball_msgs::action::StrikeBall_SendGoal_Response>
  : std::true_type
{
};

}  // namespace rosidl_generator_traits

// Include directives for member types
// Member 'goal_id'
// already included above
// #include "unique_identifier_msgs/msg/detail/uuid__traits.hpp"

namespace gateball_msgs
{

namespace action
{

inline void to_flow_style_yaml(
  const StrikeBall_GetResult_Request & msg,
  std::ostream & out)
{
  out << "{";
  // member: goal_id
  {
    out << "goal_id: ";
    to_flow_style_yaml(msg.goal_id, out);
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const StrikeBall_GetResult_Request & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: goal_id
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "goal_id:\n";
    to_block_style_yaml(msg.goal_id, out, indentation + 2);
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const StrikeBall_GetResult_Request & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace action

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::action::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::action::StrikeBall_GetResult_Request & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::action::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::action::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::action::StrikeBall_GetResult_Request & msg)
{
  return gateball_msgs::action::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::action::StrikeBall_GetResult_Request>()
{
  return "gateball_msgs::action::StrikeBall_GetResult_Request";
}

template<>
inline const char * name<gateball_msgs::action::StrikeBall_GetResult_Request>()
{
  return "gateball_msgs/action/StrikeBall_GetResult_Request";
}

template<>
struct has_fixed_size<gateball_msgs::action::StrikeBall_GetResult_Request>
  : std::integral_constant<bool, has_fixed_size<unique_identifier_msgs::msg::UUID>::value> {};

template<>
struct has_bounded_size<gateball_msgs::action::StrikeBall_GetResult_Request>
  : std::integral_constant<bool, has_bounded_size<unique_identifier_msgs::msg::UUID>::value> {};

template<>
struct is_message<gateball_msgs::action::StrikeBall_GetResult_Request>
  : std::true_type {};

}  // namespace rosidl_generator_traits

// Include directives for member types
// Member 'result'
// already included above
// #include "gateball_msgs/action/detail/strike_ball__traits.hpp"

namespace gateball_msgs
{

namespace action
{

inline void to_flow_style_yaml(
  const StrikeBall_GetResult_Response & msg,
  std::ostream & out)
{
  out << "{";
  // member: status
  {
    out << "status: ";
    rosidl_generator_traits::value_to_yaml(msg.status, out);
    out << ", ";
  }

  // member: result
  {
    out << "result: ";
    to_flow_style_yaml(msg.result, out);
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const StrikeBall_GetResult_Response & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: status
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "status: ";
    rosidl_generator_traits::value_to_yaml(msg.status, out);
    out << "\n";
  }

  // member: result
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "result:\n";
    to_block_style_yaml(msg.result, out, indentation + 2);
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const StrikeBall_GetResult_Response & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace action

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::action::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::action::StrikeBall_GetResult_Response & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::action::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::action::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::action::StrikeBall_GetResult_Response & msg)
{
  return gateball_msgs::action::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::action::StrikeBall_GetResult_Response>()
{
  return "gateball_msgs::action::StrikeBall_GetResult_Response";
}

template<>
inline const char * name<gateball_msgs::action::StrikeBall_GetResult_Response>()
{
  return "gateball_msgs/action/StrikeBall_GetResult_Response";
}

template<>
struct has_fixed_size<gateball_msgs::action::StrikeBall_GetResult_Response>
  : std::integral_constant<bool, has_fixed_size<gateball_msgs::action::StrikeBall_Result>::value> {};

template<>
struct has_bounded_size<gateball_msgs::action::StrikeBall_GetResult_Response>
  : std::integral_constant<bool, has_bounded_size<gateball_msgs::action::StrikeBall_Result>::value> {};

template<>
struct is_message<gateball_msgs::action::StrikeBall_GetResult_Response>
  : std::true_type {};

}  // namespace rosidl_generator_traits

// Include directives for member types
// Member 'info'
// already included above
// #include "service_msgs/msg/detail/service_event_info__traits.hpp"

namespace gateball_msgs
{

namespace action
{

inline void to_flow_style_yaml(
  const StrikeBall_GetResult_Event & msg,
  std::ostream & out)
{
  out << "{";
  // member: info
  {
    out << "info: ";
    to_flow_style_yaml(msg.info, out);
    out << ", ";
  }

  // member: request
  {
    if (msg.request.size() == 0) {
      out << "request: []";
    } else {
      out << "request: [";
      size_t pending_items = msg.request.size();
      for (auto item : msg.request) {
        to_flow_style_yaml(item, out);
        if (--pending_items > 0) {
          out << ", ";
        }
      }
      out << "]";
    }
    out << ", ";
  }

  // member: response
  {
    if (msg.response.size() == 0) {
      out << "response: []";
    } else {
      out << "response: [";
      size_t pending_items = msg.response.size();
      for (auto item : msg.response) {
        to_flow_style_yaml(item, out);
        if (--pending_items > 0) {
          out << ", ";
        }
      }
      out << "]";
    }
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const StrikeBall_GetResult_Event & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: info
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "info:\n";
    to_block_style_yaml(msg.info, out, indentation + 2);
  }

  // member: request
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    if (msg.request.size() == 0) {
      out << "request: []\n";
    } else {
      out << "request:\n";
      for (auto item : msg.request) {
        if (indentation > 0) {
          out << std::string(indentation, ' ');
        }
        out << "-\n";
        to_block_style_yaml(item, out, indentation + 2);
      }
    }
  }

  // member: response
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    if (msg.response.size() == 0) {
      out << "response: []\n";
    } else {
      out << "response:\n";
      for (auto item : msg.response) {
        if (indentation > 0) {
          out << std::string(indentation, ' ');
        }
        out << "-\n";
        to_block_style_yaml(item, out, indentation + 2);
      }
    }
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const StrikeBall_GetResult_Event & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace action

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::action::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::action::StrikeBall_GetResult_Event & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::action::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::action::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::action::StrikeBall_GetResult_Event & msg)
{
  return gateball_msgs::action::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::action::StrikeBall_GetResult_Event>()
{
  return "gateball_msgs::action::StrikeBall_GetResult_Event";
}

template<>
inline const char * name<gateball_msgs::action::StrikeBall_GetResult_Event>()
{
  return "gateball_msgs/action/StrikeBall_GetResult_Event";
}

template<>
struct has_fixed_size<gateball_msgs::action::StrikeBall_GetResult_Event>
  : std::integral_constant<bool, false> {};

template<>
struct has_bounded_size<gateball_msgs::action::StrikeBall_GetResult_Event>
  : std::integral_constant<bool, has_bounded_size<gateball_msgs::action::StrikeBall_GetResult_Request>::value && has_bounded_size<gateball_msgs::action::StrikeBall_GetResult_Response>::value && has_bounded_size<service_msgs::msg::ServiceEventInfo>::value> {};

template<>
struct is_message<gateball_msgs::action::StrikeBall_GetResult_Event>
  : std::true_type {};

}  // namespace rosidl_generator_traits

namespace rosidl_generator_traits
{

template<>
inline const char * data_type<gateball_msgs::action::StrikeBall_GetResult>()
{
  return "gateball_msgs::action::StrikeBall_GetResult";
}

template<>
inline const char * name<gateball_msgs::action::StrikeBall_GetResult>()
{
  return "gateball_msgs/action/StrikeBall_GetResult";
}

template<>
struct has_fixed_size<gateball_msgs::action::StrikeBall_GetResult>
  : std::integral_constant<
    bool,
    has_fixed_size<gateball_msgs::action::StrikeBall_GetResult_Request>::value &&
    has_fixed_size<gateball_msgs::action::StrikeBall_GetResult_Response>::value
  >
{
};

template<>
struct has_bounded_size<gateball_msgs::action::StrikeBall_GetResult>
  : std::integral_constant<
    bool,
    has_bounded_size<gateball_msgs::action::StrikeBall_GetResult_Request>::value &&
    has_bounded_size<gateball_msgs::action::StrikeBall_GetResult_Response>::value
  >
{
};

template<>
struct is_service<gateball_msgs::action::StrikeBall_GetResult>
  : std::true_type
{
};

template<>
struct is_service_request<gateball_msgs::action::StrikeBall_GetResult_Request>
  : std::true_type
{
};

template<>
struct is_service_response<gateball_msgs::action::StrikeBall_GetResult_Response>
  : std::true_type
{
};

}  // namespace rosidl_generator_traits

// Include directives for member types
// Member 'goal_id'
// already included above
// #include "unique_identifier_msgs/msg/detail/uuid__traits.hpp"
// Member 'feedback'
// already included above
// #include "gateball_msgs/action/detail/strike_ball__traits.hpp"

namespace gateball_msgs
{

namespace action
{

inline void to_flow_style_yaml(
  const StrikeBall_FeedbackMessage & msg,
  std::ostream & out)
{
  out << "{";
  // member: goal_id
  {
    out << "goal_id: ";
    to_flow_style_yaml(msg.goal_id, out);
    out << ", ";
  }

  // member: feedback
  {
    out << "feedback: ";
    to_flow_style_yaml(msg.feedback, out);
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const StrikeBall_FeedbackMessage & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: goal_id
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "goal_id:\n";
    to_block_style_yaml(msg.goal_id, out, indentation + 2);
  }

  // member: feedback
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "feedback:\n";
    to_block_style_yaml(msg.feedback, out, indentation + 2);
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const StrikeBall_FeedbackMessage & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace action

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::action::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::action::StrikeBall_FeedbackMessage & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::action::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::action::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::action::StrikeBall_FeedbackMessage & msg)
{
  return gateball_msgs::action::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::action::StrikeBall_FeedbackMessage>()
{
  return "gateball_msgs::action::StrikeBall_FeedbackMessage";
}

template<>
inline const char * name<gateball_msgs::action::StrikeBall_FeedbackMessage>()
{
  return "gateball_msgs/action/StrikeBall_FeedbackMessage";
}

template<>
struct has_fixed_size<gateball_msgs::action::StrikeBall_FeedbackMessage>
  : std::integral_constant<bool, has_fixed_size<gateball_msgs::action::StrikeBall_Feedback>::value && has_fixed_size<unique_identifier_msgs::msg::UUID>::value> {};

template<>
struct has_bounded_size<gateball_msgs::action::StrikeBall_FeedbackMessage>
  : std::integral_constant<bool, has_bounded_size<gateball_msgs::action::StrikeBall_Feedback>::value && has_bounded_size<unique_identifier_msgs::msg::UUID>::value> {};

template<>
struct is_message<gateball_msgs::action::StrikeBall_FeedbackMessage>
  : std::true_type {};

}  // namespace rosidl_generator_traits


namespace rosidl_generator_traits
{

template<>
struct is_action<gateball_msgs::action::StrikeBall>
  : std::true_type
{
};

template<>
struct is_action_goal<gateball_msgs::action::StrikeBall_Goal>
  : std::true_type
{
};

template<>
struct is_action_result<gateball_msgs::action::StrikeBall_Result>
  : std::true_type
{
};

template<>
struct is_action_feedback<gateball_msgs::action::StrikeBall_Feedback>
  : std::true_type
{
};

}  // namespace rosidl_generator_traits


#endif  // GATEBALL_MSGS__ACTION__DETAIL__STRIKE_BALL__TRAITS_HPP_
