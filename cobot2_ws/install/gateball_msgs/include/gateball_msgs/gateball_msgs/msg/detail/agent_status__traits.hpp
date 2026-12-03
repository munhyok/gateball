// generated from rosidl_generator_cpp/resource/idl__traits.hpp.em
// with input from gateball_msgs:msg/AgentStatus.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/agent_status.hpp"


#ifndef GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__TRAITS_HPP_
#define GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__TRAITS_HPP_

#include <stdint.h>

#include <sstream>
#include <string>
#include <type_traits>

#include "gateball_msgs/msg/detail/agent_status__struct.hpp"
#include "rosidl_runtime_cpp/traits.hpp"

namespace gateball_msgs
{

namespace msg
{

inline void to_flow_style_yaml(
  const AgentStatus & msg,
  std::ostream & out)
{
  out << "{";
  // member: state
  {
    out << "state: ";
    rosidl_generator_traits::value_to_yaml(msg.state, out);
    out << ", ";
  }

  // member: source
  {
    out << "source: ";
    rosidl_generator_traits::value_to_yaml(msg.source, out);
    out << ", ";
  }

  // member: text
  {
    out << "text: ";
    rosidl_generator_traits::value_to_yaml(msg.text, out);
    out << ", ";
  }

  // member: game_id
  {
    out << "game_id: ";
    rosidl_generator_traits::value_to_yaml(msg.game_id, out);
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const AgentStatus & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: state
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "state: ";
    rosidl_generator_traits::value_to_yaml(msg.state, out);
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

  // member: text
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "text: ";
    rosidl_generator_traits::value_to_yaml(msg.text, out);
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
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const AgentStatus & msg, bool use_flow_style = false)
{
  std::ostringstream out;
  if (use_flow_style) {
    to_flow_style_yaml(msg, out);
  } else {
    to_block_style_yaml(msg, out);
  }
  return out.str();
}

}  // namespace msg

}  // namespace gateball_msgs

namespace rosidl_generator_traits
{

[[deprecated("use gateball_msgs::msg::to_block_style_yaml() instead")]]
inline void to_yaml(
  const gateball_msgs::msg::AgentStatus & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::msg::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::msg::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::msg::AgentStatus & msg)
{
  return gateball_msgs::msg::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::msg::AgentStatus>()
{
  return "gateball_msgs::msg::AgentStatus";
}

template<>
inline const char * name<gateball_msgs::msg::AgentStatus>()
{
  return "gateball_msgs/msg/AgentStatus";
}

template<>
struct has_fixed_size<gateball_msgs::msg::AgentStatus>
  : std::integral_constant<bool, false> {};

template<>
struct has_bounded_size<gateball_msgs::msg::AgentStatus>
  : std::integral_constant<bool, false> {};

template<>
struct is_message<gateball_msgs::msg::AgentStatus>
  : std::true_type {};

}  // namespace rosidl_generator_traits

#endif  // GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__TRAITS_HPP_
