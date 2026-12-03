// generated from rosidl_generator_cpp/resource/idl__builder.hpp.em
// with input from gateball_msgs:srv/AskAgent.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/srv/ask_agent.hpp"


#ifndef GATEBALL_MSGS__SRV__DETAIL__ASK_AGENT__BUILDER_HPP_
#define GATEBALL_MSGS__SRV__DETAIL__ASK_AGENT__BUILDER_HPP_

#include <algorithm>
#include <utility>

#include "gateball_msgs/srv/detail/ask_agent__struct.hpp"
#include "rosidl_runtime_cpp/message_initialization.hpp"


namespace gateball_msgs
{

namespace srv
{

namespace builder
{

class Init_AskAgent_Request_source
{
public:
  explicit Init_AskAgent_Request_source(::gateball_msgs::srv::AskAgent_Request & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::srv::AskAgent_Request source(::gateball_msgs::srv::AskAgent_Request::_source_type arg)
  {
    msg_.source = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::srv::AskAgent_Request msg_;
};

class Init_AskAgent_Request_game_id
{
public:
  explicit Init_AskAgent_Request_game_id(::gateball_msgs::srv::AskAgent_Request & msg)
  : msg_(msg)
  {}
  Init_AskAgent_Request_source game_id(::gateball_msgs::srv::AskAgent_Request::_game_id_type arg)
  {
    msg_.game_id = std::move(arg);
    return Init_AskAgent_Request_source(msg_);
  }

private:
  ::gateball_msgs::srv::AskAgent_Request msg_;
};

class Init_AskAgent_Request_user_text
{
public:
  Init_AskAgent_Request_user_text()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_AskAgent_Request_game_id user_text(::gateball_msgs::srv::AskAgent_Request::_user_text_type arg)
  {
    msg_.user_text = std::move(arg);
    return Init_AskAgent_Request_game_id(msg_);
  }

private:
  ::gateball_msgs::srv::AskAgent_Request msg_;
};

}  // namespace builder

}  // namespace srv

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::srv::AskAgent_Request>()
{
  return gateball_msgs::srv::builder::Init_AskAgent_Request_user_text();
}

}  // namespace gateball_msgs


namespace gateball_msgs
{

namespace srv
{

namespace builder
{

class Init_AskAgent_Response_error_reason
{
public:
  explicit Init_AskAgent_Response_error_reason(::gateball_msgs::srv::AskAgent_Response & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::srv::AskAgent_Response error_reason(::gateball_msgs::srv::AskAgent_Response::_error_reason_type arg)
  {
    msg_.error_reason = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::srv::AskAgent_Response msg_;
};

class Init_AskAgent_Response_reply_text
{
public:
  explicit Init_AskAgent_Response_reply_text(::gateball_msgs::srv::AskAgent_Response & msg)
  : msg_(msg)
  {}
  Init_AskAgent_Response_error_reason reply_text(::gateball_msgs::srv::AskAgent_Response::_reply_text_type arg)
  {
    msg_.reply_text = std::move(arg);
    return Init_AskAgent_Response_error_reason(msg_);
  }

private:
  ::gateball_msgs::srv::AskAgent_Response msg_;
};

class Init_AskAgent_Response_success
{
public:
  Init_AskAgent_Response_success()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_AskAgent_Response_reply_text success(::gateball_msgs::srv::AskAgent_Response::_success_type arg)
  {
    msg_.success = std::move(arg);
    return Init_AskAgent_Response_reply_text(msg_);
  }

private:
  ::gateball_msgs::srv::AskAgent_Response msg_;
};

}  // namespace builder

}  // namespace srv

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::srv::AskAgent_Response>()
{
  return gateball_msgs::srv::builder::Init_AskAgent_Response_success();
}

}  // namespace gateball_msgs


namespace gateball_msgs
{

namespace srv
{

namespace builder
{

class Init_AskAgent_Event_response
{
public:
  explicit Init_AskAgent_Event_response(::gateball_msgs::srv::AskAgent_Event & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::srv::AskAgent_Event response(::gateball_msgs::srv::AskAgent_Event::_response_type arg)
  {
    msg_.response = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::srv::AskAgent_Event msg_;
};

class Init_AskAgent_Event_request
{
public:
  explicit Init_AskAgent_Event_request(::gateball_msgs::srv::AskAgent_Event & msg)
  : msg_(msg)
  {}
  Init_AskAgent_Event_response request(::gateball_msgs::srv::AskAgent_Event::_request_type arg)
  {
    msg_.request = std::move(arg);
    return Init_AskAgent_Event_response(msg_);
  }

private:
  ::gateball_msgs::srv::AskAgent_Event msg_;
};

class Init_AskAgent_Event_info
{
public:
  Init_AskAgent_Event_info()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_AskAgent_Event_request info(::gateball_msgs::srv::AskAgent_Event::_info_type arg)
  {
    msg_.info = std::move(arg);
    return Init_AskAgent_Event_request(msg_);
  }

private:
  ::gateball_msgs::srv::AskAgent_Event msg_;
};

}  // namespace builder

}  // namespace srv

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::srv::AskAgent_Event>()
{
  return gateball_msgs::srv::builder::Init_AskAgent_Event_info();
}

}  // namespace gateball_msgs

#endif  // GATEBALL_MSGS__SRV__DETAIL__ASK_AGENT__BUILDER_HPP_
