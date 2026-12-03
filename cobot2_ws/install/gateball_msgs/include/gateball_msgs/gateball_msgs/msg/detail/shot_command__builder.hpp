// generated from rosidl_generator_cpp/resource/idl__builder.hpp.em
// with input from gateball_msgs:msg/ShotCommand.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/shot_command.hpp"


#ifndef GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__BUILDER_HPP_
#define GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__BUILDER_HPP_

#include <algorithm>
#include <utility>

#include "gateball_msgs/msg/detail/shot_command__struct.hpp"
#include "rosidl_runtime_cpp/message_initialization.hpp"


namespace gateball_msgs
{

namespace msg
{

namespace builder
{

class Init_ShotCommand_timestamp
{
public:
  explicit Init_ShotCommand_timestamp(::gateball_msgs::msg::ShotCommand & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::msg::ShotCommand timestamp(::gateball_msgs::msg::ShotCommand::_timestamp_type arg)
  {
    msg_.timestamp = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::msg::ShotCommand msg_;
};

class Init_ShotCommand_power_percent
{
public:
  explicit Init_ShotCommand_power_percent(::gateball_msgs::msg::ShotCommand & msg)
  : msg_(msg)
  {}
  Init_ShotCommand_timestamp power_percent(::gateball_msgs::msg::ShotCommand::_power_percent_type arg)
  {
    msg_.power_percent = std::move(arg);
    return Init_ShotCommand_timestamp(msg_);
  }

private:
  ::gateball_msgs::msg::ShotCommand msg_;
};

class Init_ShotCommand_aim_deg
{
public:
  explicit Init_ShotCommand_aim_deg(::gateball_msgs::msg::ShotCommand & msg)
  : msg_(msg)
  {}
  Init_ShotCommand_power_percent aim_deg(::gateball_msgs::msg::ShotCommand::_aim_deg_type arg)
  {
    msg_.aim_deg = std::move(arg);
    return Init_ShotCommand_power_percent(msg_);
  }

private:
  ::gateball_msgs::msg::ShotCommand msg_;
};

class Init_ShotCommand_player_id
{
public:
  explicit Init_ShotCommand_player_id(::gateball_msgs::msg::ShotCommand & msg)
  : msg_(msg)
  {}
  Init_ShotCommand_aim_deg player_id(::gateball_msgs::msg::ShotCommand::_player_id_type arg)
  {
    msg_.player_id = std::move(arg);
    return Init_ShotCommand_aim_deg(msg_);
  }

private:
  ::gateball_msgs::msg::ShotCommand msg_;
};

class Init_ShotCommand_sender
{
public:
  Init_ShotCommand_sender()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_ShotCommand_player_id sender(::gateball_msgs::msg::ShotCommand::_sender_type arg)
  {
    msg_.sender = std::move(arg);
    return Init_ShotCommand_player_id(msg_);
  }

private:
  ::gateball_msgs::msg::ShotCommand msg_;
};

}  // namespace builder

}  // namespace msg

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::msg::ShotCommand>()
{
  return gateball_msgs::msg::builder::Init_ShotCommand_sender();
}

}  // namespace gateball_msgs

#endif  // GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__BUILDER_HPP_
