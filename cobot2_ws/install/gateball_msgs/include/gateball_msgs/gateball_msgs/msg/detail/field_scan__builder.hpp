// generated from rosidl_generator_cpp/resource/idl__builder.hpp.em
// with input from gateball_msgs:msg/FieldScan.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/field_scan.hpp"


#ifndef GATEBALL_MSGS__MSG__DETAIL__FIELD_SCAN__BUILDER_HPP_
#define GATEBALL_MSGS__MSG__DETAIL__FIELD_SCAN__BUILDER_HPP_

#include <algorithm>
#include <utility>

#include "gateball_msgs/msg/detail/field_scan__struct.hpp"
#include "rosidl_runtime_cpp/message_initialization.hpp"


namespace gateball_msgs
{

namespace msg
{

namespace builder
{

class Init_FieldScan_gate_angles_deg
{
public:
  explicit Init_FieldScan_gate_angles_deg(::gateball_msgs::msg::FieldScan & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::msg::FieldScan gate_angles_deg(::gateball_msgs::msg::FieldScan::_gate_angles_deg_type arg)
  {
    msg_.gate_angles_deg = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::msg::FieldScan msg_;
};

class Init_FieldScan_gate_positions
{
public:
  explicit Init_FieldScan_gate_positions(::gateball_msgs::msg::FieldScan & msg)
  : msg_(msg)
  {}
  Init_FieldScan_gate_angles_deg gate_positions(::gateball_msgs::msg::FieldScan::_gate_positions_type arg)
  {
    msg_.gate_positions = std::move(arg);
    return Init_FieldScan_gate_angles_deg(msg_);
  }

private:
  ::gateball_msgs::msg::FieldScan msg_;
};

class Init_FieldScan_gate_numbers
{
public:
  explicit Init_FieldScan_gate_numbers(::gateball_msgs::msg::FieldScan & msg)
  : msg_(msg)
  {}
  Init_FieldScan_gate_positions gate_numbers(::gateball_msgs::msg::FieldScan::_gate_numbers_type arg)
  {
    msg_.gate_numbers = std::move(arg);
    return Init_FieldScan_gate_positions(msg_);
  }

private:
  ::gateball_msgs::msg::FieldScan msg_;
};

class Init_FieldScan_balls_in_bounds
{
public:
  explicit Init_FieldScan_balls_in_bounds(::gateball_msgs::msg::FieldScan & msg)
  : msg_(msg)
  {}
  Init_FieldScan_gate_numbers balls_in_bounds(::gateball_msgs::msg::FieldScan::_balls_in_bounds_type arg)
  {
    msg_.balls_in_bounds = std::move(arg);
    return Init_FieldScan_gate_numbers(msg_);
  }

private:
  ::gateball_msgs::msg::FieldScan msg_;
};

class Init_FieldScan_ball_positions
{
public:
  explicit Init_FieldScan_ball_positions(::gateball_msgs::msg::FieldScan & msg)
  : msg_(msg)
  {}
  Init_FieldScan_balls_in_bounds ball_positions(::gateball_msgs::msg::FieldScan::_ball_positions_type arg)
  {
    msg_.ball_positions = std::move(arg);
    return Init_FieldScan_balls_in_bounds(msg_);
  }

private:
  ::gateball_msgs::msg::FieldScan msg_;
};

class Init_FieldScan_ball_colors
{
public:
  explicit Init_FieldScan_ball_colors(::gateball_msgs::msg::FieldScan & msg)
  : msg_(msg)
  {}
  Init_FieldScan_ball_positions ball_colors(::gateball_msgs::msg::FieldScan::_ball_colors_type arg)
  {
    msg_.ball_colors = std::move(arg);
    return Init_FieldScan_ball_positions(msg_);
  }

private:
  ::gateball_msgs::msg::FieldScan msg_;
};

class Init_FieldScan_ball_ids
{
public:
  explicit Init_FieldScan_ball_ids(::gateball_msgs::msg::FieldScan & msg)
  : msg_(msg)
  {}
  Init_FieldScan_ball_colors ball_ids(::gateball_msgs::msg::FieldScan::_ball_ids_type arg)
  {
    msg_.ball_ids = std::move(arg);
    return Init_FieldScan_ball_colors(msg_);
  }

private:
  ::gateball_msgs::msg::FieldScan msg_;
};

class Init_FieldScan_scan_trigger
{
public:
  explicit Init_FieldScan_scan_trigger(::gateball_msgs::msg::FieldScan & msg)
  : msg_(msg)
  {}
  Init_FieldScan_ball_ids scan_trigger(::gateball_msgs::msg::FieldScan::_scan_trigger_type arg)
  {
    msg_.scan_trigger = std::move(arg);
    return Init_FieldScan_ball_ids(msg_);
  }

private:
  ::gateball_msgs::msg::FieldScan msg_;
};

class Init_FieldScan_game_id
{
public:
  explicit Init_FieldScan_game_id(::gateball_msgs::msg::FieldScan & msg)
  : msg_(msg)
  {}
  Init_FieldScan_scan_trigger game_id(::gateball_msgs::msg::FieldScan::_game_id_type arg)
  {
    msg_.game_id = std::move(arg);
    return Init_FieldScan_scan_trigger(msg_);
  }

private:
  ::gateball_msgs::msg::FieldScan msg_;
};

class Init_FieldScan_header
{
public:
  Init_FieldScan_header()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_FieldScan_game_id header(::gateball_msgs::msg::FieldScan::_header_type arg)
  {
    msg_.header = std::move(arg);
    return Init_FieldScan_game_id(msg_);
  }

private:
  ::gateball_msgs::msg::FieldScan msg_;
};

}  // namespace builder

}  // namespace msg

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::msg::FieldScan>()
{
  return gateball_msgs::msg::builder::Init_FieldScan_header();
}

}  // namespace gateball_msgs

#endif  // GATEBALL_MSGS__MSG__DETAIL__FIELD_SCAN__BUILDER_HPP_
