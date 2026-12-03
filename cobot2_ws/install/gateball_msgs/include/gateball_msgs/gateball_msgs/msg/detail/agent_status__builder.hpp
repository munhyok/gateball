// generated from rosidl_generator_cpp/resource/idl__builder.hpp.em
// with input from gateball_msgs:msg/AgentStatus.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/agent_status.hpp"


#ifndef GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__BUILDER_HPP_
#define GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__BUILDER_HPP_

#include <algorithm>
#include <utility>

#include "gateball_msgs/msg/detail/agent_status__struct.hpp"
#include "rosidl_runtime_cpp/message_initialization.hpp"


namespace gateball_msgs
{

namespace msg
{

namespace builder
{

class Init_AgentStatus_game_id
{
public:
  explicit Init_AgentStatus_game_id(::gateball_msgs::msg::AgentStatus & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::msg::AgentStatus game_id(::gateball_msgs::msg::AgentStatus::_game_id_type arg)
  {
    msg_.game_id = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::msg::AgentStatus msg_;
};

class Init_AgentStatus_text
{
public:
  explicit Init_AgentStatus_text(::gateball_msgs::msg::AgentStatus & msg)
  : msg_(msg)
  {}
  Init_AgentStatus_game_id text(::gateball_msgs::msg::AgentStatus::_text_type arg)
  {
    msg_.text = std::move(arg);
    return Init_AgentStatus_game_id(msg_);
  }

private:
  ::gateball_msgs::msg::AgentStatus msg_;
};

class Init_AgentStatus_source
{
public:
  explicit Init_AgentStatus_source(::gateball_msgs::msg::AgentStatus & msg)
  : msg_(msg)
  {}
  Init_AgentStatus_text source(::gateball_msgs::msg::AgentStatus::_source_type arg)
  {
    msg_.source = std::move(arg);
    return Init_AgentStatus_text(msg_);
  }

private:
  ::gateball_msgs::msg::AgentStatus msg_;
};

class Init_AgentStatus_state
{
public:
  Init_AgentStatus_state()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_AgentStatus_source state(::gateball_msgs::msg::AgentStatus::_state_type arg)
  {
    msg_.state = std::move(arg);
    return Init_AgentStatus_source(msg_);
  }

private:
  ::gateball_msgs::msg::AgentStatus msg_;
};

}  // namespace builder

}  // namespace msg

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::msg::AgentStatus>()
{
  return gateball_msgs::msg::builder::Init_AgentStatus_state();
}

}  // namespace gateball_msgs

#endif  // GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__BUILDER_HPP_
