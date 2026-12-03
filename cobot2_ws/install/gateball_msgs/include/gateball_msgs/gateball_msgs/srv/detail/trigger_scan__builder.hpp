// generated from rosidl_generator_cpp/resource/idl__builder.hpp.em
// with input from gateball_msgs:srv/TriggerScan.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/srv/trigger_scan.hpp"


#ifndef GATEBALL_MSGS__SRV__DETAIL__TRIGGER_SCAN__BUILDER_HPP_
#define GATEBALL_MSGS__SRV__DETAIL__TRIGGER_SCAN__BUILDER_HPP_

#include <algorithm>
#include <utility>

#include "gateball_msgs/srv/detail/trigger_scan__struct.hpp"
#include "rosidl_runtime_cpp/message_initialization.hpp"


namespace gateball_msgs
{

namespace srv
{

namespace builder
{

class Init_TriggerScan_Request_scan_trigger
{
public:
  explicit Init_TriggerScan_Request_scan_trigger(::gateball_msgs::srv::TriggerScan_Request & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::srv::TriggerScan_Request scan_trigger(::gateball_msgs::srv::TriggerScan_Request::_scan_trigger_type arg)
  {
    msg_.scan_trigger = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::srv::TriggerScan_Request msg_;
};

class Init_TriggerScan_Request_game_id
{
public:
  Init_TriggerScan_Request_game_id()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_TriggerScan_Request_scan_trigger game_id(::gateball_msgs::srv::TriggerScan_Request::_game_id_type arg)
  {
    msg_.game_id = std::move(arg);
    return Init_TriggerScan_Request_scan_trigger(msg_);
  }

private:
  ::gateball_msgs::srv::TriggerScan_Request msg_;
};

}  // namespace builder

}  // namespace srv

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::srv::TriggerScan_Request>()
{
  return gateball_msgs::srv::builder::Init_TriggerScan_Request_game_id();
}

}  // namespace gateball_msgs


namespace gateball_msgs
{

namespace srv
{

namespace builder
{

class Init_TriggerScan_Response_message
{
public:
  explicit Init_TriggerScan_Response_message(::gateball_msgs::srv::TriggerScan_Response & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::srv::TriggerScan_Response message(::gateball_msgs::srv::TriggerScan_Response::_message_type arg)
  {
    msg_.message = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::srv::TriggerScan_Response msg_;
};

class Init_TriggerScan_Response_scan_id
{
public:
  explicit Init_TriggerScan_Response_scan_id(::gateball_msgs::srv::TriggerScan_Response & msg)
  : msg_(msg)
  {}
  Init_TriggerScan_Response_message scan_id(::gateball_msgs::srv::TriggerScan_Response::_scan_id_type arg)
  {
    msg_.scan_id = std::move(arg);
    return Init_TriggerScan_Response_message(msg_);
  }

private:
  ::gateball_msgs::srv::TriggerScan_Response msg_;
};

class Init_TriggerScan_Response_success
{
public:
  Init_TriggerScan_Response_success()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_TriggerScan_Response_scan_id success(::gateball_msgs::srv::TriggerScan_Response::_success_type arg)
  {
    msg_.success = std::move(arg);
    return Init_TriggerScan_Response_scan_id(msg_);
  }

private:
  ::gateball_msgs::srv::TriggerScan_Response msg_;
};

}  // namespace builder

}  // namespace srv

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::srv::TriggerScan_Response>()
{
  return gateball_msgs::srv::builder::Init_TriggerScan_Response_success();
}

}  // namespace gateball_msgs


namespace gateball_msgs
{

namespace srv
{

namespace builder
{

class Init_TriggerScan_Event_response
{
public:
  explicit Init_TriggerScan_Event_response(::gateball_msgs::srv::TriggerScan_Event & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::srv::TriggerScan_Event response(::gateball_msgs::srv::TriggerScan_Event::_response_type arg)
  {
    msg_.response = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::srv::TriggerScan_Event msg_;
};

class Init_TriggerScan_Event_request
{
public:
  explicit Init_TriggerScan_Event_request(::gateball_msgs::srv::TriggerScan_Event & msg)
  : msg_(msg)
  {}
  Init_TriggerScan_Event_response request(::gateball_msgs::srv::TriggerScan_Event::_request_type arg)
  {
    msg_.request = std::move(arg);
    return Init_TriggerScan_Event_response(msg_);
  }

private:
  ::gateball_msgs::srv::TriggerScan_Event msg_;
};

class Init_TriggerScan_Event_info
{
public:
  Init_TriggerScan_Event_info()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_TriggerScan_Event_request info(::gateball_msgs::srv::TriggerScan_Event::_info_type arg)
  {
    msg_.info = std::move(arg);
    return Init_TriggerScan_Event_request(msg_);
  }

private:
  ::gateball_msgs::srv::TriggerScan_Event msg_;
};

}  // namespace builder

}  // namespace srv

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::srv::TriggerScan_Event>()
{
  return gateball_msgs::srv::builder::Init_TriggerScan_Event_info();
}

}  // namespace gateball_msgs

#endif  // GATEBALL_MSGS__SRV__DETAIL__TRIGGER_SCAN__BUILDER_HPP_
