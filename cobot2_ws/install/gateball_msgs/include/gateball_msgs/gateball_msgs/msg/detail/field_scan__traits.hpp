// generated from rosidl_generator_cpp/resource/idl__traits.hpp.em
// with input from gateball_msgs:msg/FieldScan.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/field_scan.hpp"


#ifndef GATEBALL_MSGS__MSG__DETAIL__FIELD_SCAN__TRAITS_HPP_
#define GATEBALL_MSGS__MSG__DETAIL__FIELD_SCAN__TRAITS_HPP_

#include <stdint.h>

#include <sstream>
#include <string>
#include <type_traits>

#include "gateball_msgs/msg/detail/field_scan__struct.hpp"
#include "rosidl_runtime_cpp/traits.hpp"

// Include directives for member types
// Member 'header'
#include "std_msgs/msg/detail/header__traits.hpp"
// Member 'ball_positions'
// Member 'gate_positions'
#include "geometry_msgs/msg/detail/point__traits.hpp"

namespace gateball_msgs
{

namespace msg
{

inline void to_flow_style_yaml(
  const FieldScan & msg,
  std::ostream & out)
{
  out << "{";
  // member: header
  {
    out << "header: ";
    to_flow_style_yaml(msg.header, out);
    out << ", ";
  }

  // member: game_id
  {
    out << "game_id: ";
    rosidl_generator_traits::value_to_yaml(msg.game_id, out);
    out << ", ";
  }

  // member: scan_trigger
  {
    out << "scan_trigger: ";
    rosidl_generator_traits::value_to_yaml(msg.scan_trigger, out);
    out << ", ";
  }

  // member: ball_ids
  {
    if (msg.ball_ids.size() == 0) {
      out << "ball_ids: []";
    } else {
      out << "ball_ids: [";
      size_t pending_items = msg.ball_ids.size();
      for (auto item : msg.ball_ids) {
        rosidl_generator_traits::value_to_yaml(item, out);
        if (--pending_items > 0) {
          out << ", ";
        }
      }
      out << "]";
    }
    out << ", ";
  }

  // member: ball_colors
  {
    if (msg.ball_colors.size() == 0) {
      out << "ball_colors: []";
    } else {
      out << "ball_colors: [";
      size_t pending_items = msg.ball_colors.size();
      for (auto item : msg.ball_colors) {
        rosidl_generator_traits::value_to_yaml(item, out);
        if (--pending_items > 0) {
          out << ", ";
        }
      }
      out << "]";
    }
    out << ", ";
  }

  // member: ball_positions
  {
    if (msg.ball_positions.size() == 0) {
      out << "ball_positions: []";
    } else {
      out << "ball_positions: [";
      size_t pending_items = msg.ball_positions.size();
      for (auto item : msg.ball_positions) {
        to_flow_style_yaml(item, out);
        if (--pending_items > 0) {
          out << ", ";
        }
      }
      out << "]";
    }
    out << ", ";
  }

  // member: balls_in_bounds
  {
    if (msg.balls_in_bounds.size() == 0) {
      out << "balls_in_bounds: []";
    } else {
      out << "balls_in_bounds: [";
      size_t pending_items = msg.balls_in_bounds.size();
      for (auto item : msg.balls_in_bounds) {
        rosidl_generator_traits::value_to_yaml(item, out);
        if (--pending_items > 0) {
          out << ", ";
        }
      }
      out << "]";
    }
    out << ", ";
  }

  // member: gate_numbers
  {
    if (msg.gate_numbers.size() == 0) {
      out << "gate_numbers: []";
    } else {
      out << "gate_numbers: [";
      size_t pending_items = msg.gate_numbers.size();
      for (auto item : msg.gate_numbers) {
        rosidl_generator_traits::value_to_yaml(item, out);
        if (--pending_items > 0) {
          out << ", ";
        }
      }
      out << "]";
    }
    out << ", ";
  }

  // member: gate_positions
  {
    if (msg.gate_positions.size() == 0) {
      out << "gate_positions: []";
    } else {
      out << "gate_positions: [";
      size_t pending_items = msg.gate_positions.size();
      for (auto item : msg.gate_positions) {
        to_flow_style_yaml(item, out);
        if (--pending_items > 0) {
          out << ", ";
        }
      }
      out << "]";
    }
    out << ", ";
  }

  // member: gate_angles_deg
  {
    if (msg.gate_angles_deg.size() == 0) {
      out << "gate_angles_deg: []";
    } else {
      out << "gate_angles_deg: [";
      size_t pending_items = msg.gate_angles_deg.size();
      for (auto item : msg.gate_angles_deg) {
        rosidl_generator_traits::value_to_yaml(item, out);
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
  const FieldScan & msg,
  std::ostream & out, size_t indentation = 0)
{
  // member: header
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "header:\n";
    to_block_style_yaml(msg.header, out, indentation + 2);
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

  // member: scan_trigger
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    out << "scan_trigger: ";
    rosidl_generator_traits::value_to_yaml(msg.scan_trigger, out);
    out << "\n";
  }

  // member: ball_ids
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    if (msg.ball_ids.size() == 0) {
      out << "ball_ids: []\n";
    } else {
      out << "ball_ids:\n";
      for (auto item : msg.ball_ids) {
        if (indentation > 0) {
          out << std::string(indentation, ' ');
        }
        out << "- ";
        rosidl_generator_traits::value_to_yaml(item, out);
        out << "\n";
      }
    }
  }

  // member: ball_colors
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    if (msg.ball_colors.size() == 0) {
      out << "ball_colors: []\n";
    } else {
      out << "ball_colors:\n";
      for (auto item : msg.ball_colors) {
        if (indentation > 0) {
          out << std::string(indentation, ' ');
        }
        out << "- ";
        rosidl_generator_traits::value_to_yaml(item, out);
        out << "\n";
      }
    }
  }

  // member: ball_positions
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    if (msg.ball_positions.size() == 0) {
      out << "ball_positions: []\n";
    } else {
      out << "ball_positions:\n";
      for (auto item : msg.ball_positions) {
        if (indentation > 0) {
          out << std::string(indentation, ' ');
        }
        out << "-\n";
        to_block_style_yaml(item, out, indentation + 2);
      }
    }
  }

  // member: balls_in_bounds
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    if (msg.balls_in_bounds.size() == 0) {
      out << "balls_in_bounds: []\n";
    } else {
      out << "balls_in_bounds:\n";
      for (auto item : msg.balls_in_bounds) {
        if (indentation > 0) {
          out << std::string(indentation, ' ');
        }
        out << "- ";
        rosidl_generator_traits::value_to_yaml(item, out);
        out << "\n";
      }
    }
  }

  // member: gate_numbers
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    if (msg.gate_numbers.size() == 0) {
      out << "gate_numbers: []\n";
    } else {
      out << "gate_numbers:\n";
      for (auto item : msg.gate_numbers) {
        if (indentation > 0) {
          out << std::string(indentation, ' ');
        }
        out << "- ";
        rosidl_generator_traits::value_to_yaml(item, out);
        out << "\n";
      }
    }
  }

  // member: gate_positions
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    if (msg.gate_positions.size() == 0) {
      out << "gate_positions: []\n";
    } else {
      out << "gate_positions:\n";
      for (auto item : msg.gate_positions) {
        if (indentation > 0) {
          out << std::string(indentation, ' ');
        }
        out << "-\n";
        to_block_style_yaml(item, out, indentation + 2);
      }
    }
  }

  // member: gate_angles_deg
  {
    if (indentation > 0) {
      out << std::string(indentation, ' ');
    }
    if (msg.gate_angles_deg.size() == 0) {
      out << "gate_angles_deg: []\n";
    } else {
      out << "gate_angles_deg:\n";
      for (auto item : msg.gate_angles_deg) {
        if (indentation > 0) {
          out << std::string(indentation, ' ');
        }
        out << "- ";
        rosidl_generator_traits::value_to_yaml(item, out);
        out << "\n";
      }
    }
  }
}  // NOLINT(readability/fn_size)

inline std::string to_yaml(const FieldScan & msg, bool use_flow_style = false)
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
  const gateball_msgs::msg::FieldScan & msg,
  std::ostream & out, size_t indentation = 0)
{
  gateball_msgs::msg::to_block_style_yaml(msg, out, indentation);
}

[[deprecated("use gateball_msgs::msg::to_yaml() instead")]]
inline std::string to_yaml(const gateball_msgs::msg::FieldScan & msg)
{
  return gateball_msgs::msg::to_yaml(msg);
}

template<>
inline const char * data_type<gateball_msgs::msg::FieldScan>()
{
  return "gateball_msgs::msg::FieldScan";
}

template<>
inline const char * name<gateball_msgs::msg::FieldScan>()
{
  return "gateball_msgs/msg/FieldScan";
}

template<>
struct has_fixed_size<gateball_msgs::msg::FieldScan>
  : std::integral_constant<bool, false> {};

template<>
struct has_bounded_size<gateball_msgs::msg::FieldScan>
  : std::integral_constant<bool, false> {};

template<>
struct is_message<gateball_msgs::msg::FieldScan>
  : std::true_type {};

}  // namespace rosidl_generator_traits

#endif  // GATEBALL_MSGS__MSG__DETAIL__FIELD_SCAN__TRAITS_HPP_
