// generated from rosidl_generator_cpp/resource/idl__traits.hpp.em
// with input from gateball_msgs:msg/ShotCommand.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/shot_command.hpp"


#ifndef GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__TRAITS_HPP_
#define GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__TRAITS_HPP_

#include <stdint.h>

#include <sstream>
#include <string>
#include <type_traits>

#include "gateball_msgs/msg/detail/shot_command__struct.hpp"
#include "rosidl_runtime_cpp/traits.hpp"

namespace gateball_msgs
{

namespace msg
{

inline void to_flow_style_yaml(
  const ShotCommand & msg,
  std::ostream & out)
{
  out << "{";
  // member: sender
  {
    out << "sender: ";
    rosidl_generator_traits::value_to_yaml(msg.sender, out);
    out << ", ";
  }

  // member: player_id
  {
    out << "player_id: ";
    rosidl_generator_traits::value_to_yaml(msg.player_id, out);
    out << ", ";
  }

  // member: aim_deg
  {
    out << "aim_deg: ";
    rosidl_generator_traits::value_to_yaml(msg.aim_deg, out);
    out << ", ";
  }

  // member: power_percent
  {
    out << "power_percent: ";
    rosidl_generator_traits::value_to_yaml(msg.power_percent, out);
    out << ", ";
  }

  // member: timestamp
  {
    out << "timestamp: ";
    rosidl_generator_traits::value_to_yaml(msg.timestamp, out);
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const ShotCommand & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: sender
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "sender: ";
    rosidl_generator_traits::value_to_yaml(msg.sender, out);
    out << "\n";
  }

  // member: player_id
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "player_id: ";
    rosidl_generator_traits::value_to_yaml(msg.player_id, out);
    out << "\n";
  }

  // member: aim_deg
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "aim_deg: ";
    rosidl_generator_traits::value_to_yaml(msg.aim_deg, out);
    out << "\n";
  }

  // member: power_percent
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "power_percent: ";
    rosidl_generator_traits::value_to_yaml(msg.power_percent, out);
    out << "\n";
  }

  // member: timestamp
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "timestamp: ";
    rosidl_generator_traits::value_to_yaml(msg.timestamp, out);
    out << "\n";
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const ShotCommand & msg, bool use_flow_style = false)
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
  const gateball_msgs::msg::ShotCommand & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::msg::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::msg::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::msg::ShotCommand & msg)
{
  return gateball_msgs::msg::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::msg::ShotCommand>()
{
  return "gateball_msgs::msg::ShotCommand";
}

template<>
inline const char * name<gateball_msgs::msg::ShotCommand>()
{
  return "gateball_msgs/msg/ShotCommand";
}

template<>
struct has_fixed_size<gateball_msgs::msg::ShotCommand>
  : std::integral_constant<bool, false> {};

template<>
struct has_bounded_size<gateball_msgs::msg::ShotCommand>
  : std::integral_constant<bool, false> {};

template<>
struct is_message<gateball_msgs::msg::ShotCommand>
  : std::true_type {};

}  // namespace rosidl_generator_traits

#endif  // GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__TRAITS_HPP_
