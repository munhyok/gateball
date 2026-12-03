// generated from rosidl_generator_cpp/resource/idl__traits.hpp.em
// with input from gateball_msgs:msg/GameState.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/game_state.hpp"


#ifndef GATEBALL_MSGS__MSG__DETAIL__GAME_STATE__TRAITS_HPP_
#define GATEBALL_MSGS__MSG__DETAIL__GAME_STATE__TRAITS_HPP_

#include <stdint.h>

#include <sstream>
#include <string>
#include <type_traits>

#include "gateball_msgs/msg/detail/game_state__struct.hpp"
#include "rosidl_runtime_cpp/traits.hpp"

namespace gateball_msgs
{

namespace msg
{

inline void to_flow_style_yaml(
  const GameState & msg,
  std::ostream & out)
{
  out << "{";
  // member: game_id
  {
    out << "game_id: ";
    rosidl_generator_traits::value_to_yaml(msg.game_id, out);
    out << ", ";
  }

  // member: game_mode
  {
    out << "game_mode: ";
    rosidl_generator_traits::value_to_yaml(msg.game_mode, out);
    out << ", ";
  }

  // member: status
  {
    out << "status: ";
    rosidl_generator_traits::value_to_yaml(msg.status, out);
    out << ", ";
  }

  // member: turn_number
  {
    out << "turn_number: ";
    rosidl_generator_traits::value_to_yaml(msg.turn_number, out);
    out << ", ";
  }

  // member: current_player_id
  {
    out << "current_player_id: ";
    rosidl_generator_traits::value_to_yaml(msg.current_player_id, out);
    out << ", ";
  }

  // member: current_player_type
  {
    out << "current_player_type: ";
    rosidl_generator_traits::value_to_yaml(msg.current_player_type, out);
    out << ", ";
  }

  // member: red_score
  {
    out << "red_score: ";
    rosidl_generator_traits::value_to_yaml(msg.red_score, out);
    out << ", ";
  }

  // member: white_score
  {
    out << "white_score: ";
    rosidl_generator_traits::value_to_yaml(msg.white_score, out);
    out << ", ";
  }

  // member: red_gate_progress
  {
    out << "red_gate_progress: ";
    rosidl_generator_traits::value_to_yaml(msg.red_gate_progress, out);
    out << ", ";
  }

  // member: white_gate_progress
  {
    out << "white_gate_progress: ";
    rosidl_generator_traits::value_to_yaml(msg.white_gate_progress, out);
    out << ", ";
  }

  // member: difficulty
  {
    out << "difficulty: ";
    rosidl_generator_traits::value_to_yaml(msg.difficulty, out);
  }
  out << "}";
}  // NOLINT(readability/fn_size)

inline void to_block_style_yaml(
  const GameState & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: game_id
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "game_id: ";
    rosidl_generator_traits::value_to_yaml(msg.game_id, out);
    out << "\n";
  }

  // member: game_mode
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "game_mode: ";
    rosidl_generator_traits::value_to_yaml(msg.game_mode, out);
    out << "\n";
  }

  // member: status
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "status: ";
    rosidl_generator_traits::value_to_yaml(msg.status, out);
    out << "\n";
  }

  // member: turn_number
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "turn_number: ";
    rosidl_generator_traits::value_to_yaml(msg.turn_number, out);
    out << "\n";
  }

  // member: current_player_id
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "current_player_id: ";
    rosidl_generator_traits::value_to_yaml(msg.current_player_id, out);
    out << "\n";
  }

  // member: current_player_type
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "current_player_type: ";
    rosidl_generator_traits::value_to_yaml(msg.current_player_type, out);
    out << "\n";
  }

  // member: red_score
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "red_score: ";
    rosidl_generator_traits::value_to_yaml(msg.red_score, out);
    out << "\n";
  }

  // member: white_score
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "white_score: ";
    rosidl_generator_traits::value_to_yaml(msg.white_score, out);
    out << "\n";
  }

  // member: red_gate_progress
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "red_gate_progress: ";
    rosidl_generator_traits::value_to_yaml(msg.red_gate_progress, out);
    out << "\n";
  }

  // member: white_gate_progress
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "white_gate_progress: ";
    rosidl_generator_traits::value_to_yaml(msg.white_gate_progress, out);
    out << "\n";
  }

  // member: difficulty
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "difficulty: ";
    rosidl_generator_traits::value_to_yaml(msg.difficulty, out);
    out << "\n";
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const GameState & msg, bool use_flow_style = false)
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
  const gateball_msgs::msg::GameState & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::msg::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::msg::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::msg::GameState & msg)
{
  return gateball_msgs::msg::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::msg::GameState>()
{
  return "gateball_msgs::msg::GameState";
}

template<>
inline const char * name<gateball_msgs::msg::GameState>()
{
  return "gateball_msgs/msg/GameState";
}

template<>
struct has_fixed_size<gateball_msgs::msg::GameState>
  : std::integral_constant<bool, false> {};

template<>
struct has_bounded_size<gateball_msgs::msg::GameState>
  : std::integral_constant<bool, false> {};

template<>
struct is_message<gateball_msgs::msg::GameState>
  : std::true_type {};

}  // namespace rosidl_generator_traits

#endif  // GATEBALL_MSGS__MSG__DETAIL__GAME_STATE__TRAITS_HPP_
