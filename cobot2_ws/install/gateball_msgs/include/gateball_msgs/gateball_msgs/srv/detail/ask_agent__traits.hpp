// generated from rosidl_generator_cpp/resource/idl__traits.hpp.em
// with input from gateball_msgs:srv/AskAgent.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/srv/ask_agent.hpp"


#ifndef GATEBALL_MSGS__SRV__DETAIL__ASK_AGENT__TRAITS_HPP_
#define GATEBALL_MSGS__SRV__DETAIL__ASK_AGENT__TRAITS_HPP_

#include <stdint.h>

#include <sstream>
#include <string>
#include <type_traits>

#include "gateball_msgs/srv/detail/ask_agent__struct.hpp"
#include "rosidl_runtime_cpp/traits.hpp"

namespace gateball_msgs
{

namespace srv
{

inline void to_flow_style_yaml(
  const AskAgent_Request & msg,
  std::ostream & out)
{
  out << "{";
  // member: user_text
  {
    out << "user_text: ";
    rosidl_generator_traits::value_to_yaml(msg.user_text, out);
    out << ", ";
  }

  // member: game_id
  {
    out << "game_id: ";
    rosidl_generator_traits::value_to_yaml(msg.game_id, out);
    out << ", ";
  }

  // member: source
  {
    out << "source: ";
    rosidl_generator_traits::value_to_yaml(msg.source, out);
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const AskAgent_Request & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: user_text
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "user_text: ";
    rosidl_generator_traits::value_to_yaml(msg.user_text, out);
    out << "\n";
  }

  // member: game_id
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "game_id: ";
    rosidl_generator_traits::value_to_yaml(msg.game_id, out);
    out << "\n";
  }

  // member: source
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "source: ";
    rosidl_generator_traits::value_to_yaml(msg.source, out);
    out << "\n";
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const AskAgent_Request & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace srv

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::srv::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::srv::AskAgent_Request & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::srv::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::srv::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::srv::AskAgent_Request & msg)
{
  return gateball_msgs::srv::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::srv::AskAgent_Request>()
{
  return "gateball_msgs::srv::AskAgent_Request";
}

template<>
inline const char * name<gateball_msgs::srv::AskAgent_Request>()
{
  return "gateball_msgs/srv/AskAgent_Request";
}

template<>
struct has_fixed_size<gateball_msgs::srv::AskAgent_Request>
  : std::integral_constant<bool, false> {};

template<>
struct has_bounded_size<gateball_msgs::srv::AskAgent_Request>
  : std::integral_constant<bool, false> {};

template<>
struct is_message<gateball_msgs::srv::AskAgent_Request>
  : std::true_type {};

}  // namespace rosidl_generator_traits

namespace gateball_msgs
{

namespace srv
{

inline void to_flow_style_yaml(
  const AskAgent_Response & msg,
  std::ostream & out)
{
  out << "{";
  // member: success
  {
    out << "success: ";
    rosidl_generator_traits::value_to_yaml(msg.success, out);
    out << ", ";
  }

  // member: reply_text
  {
    out << "reply_text: ";
    rosidl_generator_traits::value_to_yaml(msg.reply_text, out);
    out << ", ";
  }

  // member: error_reason
  {
    out << "error_reason: ";
    rosidl_generator_traits::value_to_yaml(msg.error_reason, out);
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const AskAgent_Response & msg,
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

  // member: reply_text
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "reply_text: ";
    rosidl_generator_traits::value_to_yaml(msg.reply_text, out);
    out << "\n";
  }

  // member: error_reason
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "error_reason: ";
    rosidl_generator_traits::value_to_yaml(msg.error_reason, out);
    out << "\n";
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const AskAgent_Response & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace srv

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::srv::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::srv::AskAgent_Response & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::srv::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::srv::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::srv::AskAgent_Response & msg)
{
  return gateball_msgs::srv::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::srv::AskAgent_Response>()
{
  return "gateball_msgs::srv::AskAgent_Response";
}

template<>
inline const char * name<gateball_msgs::srv::AskAgent_Response>()
{
  return "gateball_msgs/srv/AskAgent_Response";
}

template<>
struct has_fixed_size<gateball_msgs::srv::AskAgent_Response>
  : std::integral_constant<bool, false> {};

template<>
struct has_bounded_size<gateball_msgs::srv::AskAgent_Response>
  : std::integral_constant<bool, false> {};

template<>
struct is_message<gateball_msgs::srv::AskAgent_Response>
  : std::true_type {};

}  // namespace rosidl_generator_traits

// Include directives for member types
// Member 'info'
#include "service_msgs/msg/detail/service_event_info__traits.hpp"

namespace gateball_msgs
{

namespace srv
{

inline void to_flow_style_yaml(
  const AskAgent_Event & msg,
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
  const AskAgent_Event & msg,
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

inline std::string to_yaml(const AskAgent_Event & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace srv

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::srv::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::srv::AskAgent_Event & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::srv::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::srv::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::srv::AskAgent_Event & msg)
{
  return gateball_msgs::srv::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::srv::AskAgent_Event>()
{
  return "gateball_msgs::srv::AskAgent_Event";
}

template<>
inline const char * name<gateball_msgs::srv::AskAgent_Event>()
{
  return "gateball_msgs/srv/AskAgent_Event";
}

template<>
struct has_fixed_size<gateball_msgs::srv::AskAgent_Event>
  : std::integral_constant<bool, false> {};

template<>
struct has_bounded_size<gateball_msgs::srv::AskAgent_Event>
  : std::integral_constant<bool, has_bounded_size<gateball_msgs::srv::AskAgent_Request>::value && has_bounded_size<gateball_msgs::srv::AskAgent_Response>::value && has_bounded_size<service_msgs::msg::ServiceEventInfo>::value> {};

template<>
struct is_message<gateball_msgs::srv::AskAgent_Event>
  : std::true_type {};

}  // namespace rosidl_generator_traits

namespace rosidl_generator_traits
{

template<>
inline const char * data_type<gateball_msgs::srv::AskAgent>()
{
  return "gateball_msgs::srv::AskAgent";
}

template<>
inline const char * name<gateball_msgs::srv::AskAgent>()
{
  return "gateball_msgs/srv/AskAgent";
}

template<>
struct has_fixed_size<gateball_msgs::srv::AskAgent>
  : std::integral_constant<
    bool,
    has_fixed_size<gateball_msgs::srv::AskAgent_Request>::value &&
    has_fixed_size<gateball_msgs::srv::AskAgent_Response>::value
  >
{
};

template<>
struct has_bounded_size<gateball_msgs::srv::AskAgent>
  : std::integral_constant<
    bool,
    has_bounded_size<gateball_msgs::srv::AskAgent_Request>::value &&
    has_bounded_size<gateball_msgs::srv::AskAgent_Response>::value
  >
{
};

template<>
struct is_service<gateball_msgs::srv::AskAgent>
  : std::true_type
{
};

template<>
struct is_service_request<gateball_msgs::srv::AskAgent_Request>
  : std::true_type
{
};

template<>
struct is_service_response<gateball_msgs::srv::AskAgent_Response>
  : std::true_type
{
};

}  // namespace rosidl_generator_traits

#endif  // GATEBALL_MSGS__SRV__DETAIL__ASK_AGENT__TRAITS_HPP_
