// generated from rosidl_generator_cpp/resource/idl__builder.hpp.em
// with input from gateball_msgs:action/StrikeBall.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/action/strike_ball.hpp"


#ifndef GATEBALL_MSGS__ACTION__DETAIL__STRIKE_BALL__BUILDER_HPP_
#define GATEBALL_MSGS__ACTION__DETAIL__STRIKE_BALL__BUILDER_HPP_

#include <algorithm>
#include <utility>

#include "gateball_msgs/action/detail/strike_ball__struct.hpp"
#include "rosidl_runtime_cpp/message_initialization.hpp"


namespace gateball_msgs
{

namespace action
{

namespace builder
{

class Init_StrikeBall_Goal_intensity_percent
{
public:
  explicit Init_StrikeBall_Goal_intensity_percent(::gateball_msgs::action::StrikeBall_Goal & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::action::StrikeBall_Goal intensity_percent(::gateball_msgs::action::StrikeBall_Goal::_intensity_percent_type arg)
  {
    msg_.intensity_percent = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_Goal msg_;
};

class Init_StrikeBall_Goal_aim_direction_deg
{
public:
  explicit Init_StrikeBall_Goal_aim_direction_deg(::gateball_msgs::action::StrikeBall_Goal & msg)
  : msg_(msg)
  {}
  Init_StrikeBall_Goal_intensity_percent aim_direction_deg(::gateball_msgs::action::StrikeBall_Goal::_aim_direction_deg_type arg)
  {
    msg_.aim_direction_deg = std::move(arg);
    return Init_StrikeBall_Goal_intensity_percent(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_Goal msg_;
};

class Init_StrikeBall_Goal_target_y
{
public:
  explicit Init_StrikeBall_Goal_target_y(::gateball_msgs::action::StrikeBall_Goal & msg)
  : msg_(msg)
  {}
  Init_StrikeBall_Goal_aim_direction_deg target_y(::gateball_msgs::action::StrikeBall_Goal::_target_y_type arg)
  {
    msg_.target_y = std::move(arg);
    return Init_StrikeBall_Goal_aim_direction_deg(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_Goal msg_;
};

class Init_StrikeBall_Goal_target_x
{
public:
  explicit Init_StrikeBall_Goal_target_x(::gateball_msgs::action::StrikeBall_Goal & msg)
  : msg_(msg)
  {}
  Init_StrikeBall_Goal_target_y target_x(::gateball_msgs::action::StrikeBall_Goal::_target_x_type arg)
  {
    msg_.target_x = std::move(arg);
    return Init_StrikeBall_Goal_target_y(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_Goal msg_;
};

class Init_StrikeBall_Goal_player_id
{
public:
  Init_StrikeBall_Goal_player_id()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_StrikeBall_Goal_target_x player_id(::gateball_msgs::action::StrikeBall_Goal::_player_id_type arg)
  {
    msg_.player_id = std::move(arg);
    return Init_StrikeBall_Goal_target_x(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_Goal msg_;
};

}  // namespace builder

}  // namespace action

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::action::StrikeBall_Goal>()
{
  return gateball_msgs::action::builder::Init_StrikeBall_Goal_player_id();
}

}  // namespace gateball_msgs


namespace gateball_msgs
{

namespace action
{

namespace builder
{

class Init_StrikeBall_Result_failure_reason
{
public:
  explicit Init_StrikeBall_Result_failure_reason(::gateball_msgs::action::StrikeBall_Result & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::action::StrikeBall_Result failure_reason(::gateball_msgs::action::StrikeBall_Result::_failure_reason_type arg)
  {
    msg_.failure_reason = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_Result msg_;
};

class Init_StrikeBall_Result_peak_force_n
{
public:
  explicit Init_StrikeBall_Result_peak_force_n(::gateball_msgs::action::StrikeBall_Result & msg)
  : msg_(msg)
  {}
  Init_StrikeBall_Result_failure_reason peak_force_n(::gateball_msgs::action::StrikeBall_Result::_peak_force_n_type arg)
  {
    msg_.peak_force_n = std::move(arg);
    return Init_StrikeBall_Result_failure_reason(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_Result msg_;
};

class Init_StrikeBall_Result_contact_confirmed
{
public:
  explicit Init_StrikeBall_Result_contact_confirmed(::gateball_msgs::action::StrikeBall_Result & msg)
  : msg_(msg)
  {}
  Init_StrikeBall_Result_peak_force_n contact_confirmed(::gateball_msgs::action::StrikeBall_Result::_contact_confirmed_type arg)
  {
    msg_.contact_confirmed = std::move(arg);
    return Init_StrikeBall_Result_peak_force_n(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_Result msg_;
};

class Init_StrikeBall_Result_success
{
public:
  Init_StrikeBall_Result_success()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_StrikeBall_Result_contact_confirmed success(::gateball_msgs::action::StrikeBall_Result::_success_type arg)
  {
    msg_.success = std::move(arg);
    return Init_StrikeBall_Result_contact_confirmed(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_Result msg_;
};

}  // namespace builder

}  // namespace action

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::action::StrikeBall_Result>()
{
  return gateball_msgs::action::builder::Init_StrikeBall_Result_success();
}

}  // namespace gateball_msgs


namespace gateball_msgs
{

namespace action
{

namespace builder
{

class Init_StrikeBall_Feedback_current_phase
{
public:
  Init_StrikeBall_Feedback_current_phase()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  ::gateball_msgs::action::StrikeBall_Feedback current_phase(::gateball_msgs::action::StrikeBall_Feedback::_current_phase_type arg)
  {
    msg_.current_phase = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_Feedback msg_;
};

}  // namespace builder

}  // namespace action

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::action::StrikeBall_Feedback>()
{
  return gateball_msgs::action::builder::Init_StrikeBall_Feedback_current_phase();
}

}  // namespace gateball_msgs


namespace gateball_msgs
{

namespace action
{

namespace builder
{

class Init_StrikeBall_SendGoal_Request_goal
{
public:
  explicit Init_StrikeBall_SendGoal_Request_goal(::gateball_msgs::action::StrikeBall_SendGoal_Request & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::action::StrikeBall_SendGoal_Request goal(::gateball_msgs::action::StrikeBall_SendGoal_Request::_goal_type arg)
  {
    msg_.goal = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_SendGoal_Request msg_;
};

class Init_StrikeBall_SendGoal_Request_goal_id
{
public:
  Init_StrikeBall_SendGoal_Request_goal_id()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_StrikeBall_SendGoal_Request_goal goal_id(::gateball_msgs::action::StrikeBall_SendGoal_Request::_goal_id_type arg)
  {
    msg_.goal_id = std::move(arg);
    return Init_StrikeBall_SendGoal_Request_goal(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_SendGoal_Request msg_;
};

}  // namespace builder

}  // namespace action

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::action::StrikeBall_SendGoal_Request>()
{
  return gateball_msgs::action::builder::Init_StrikeBall_SendGoal_Request_goal_id();
}

}  // namespace gateball_msgs


namespace gateball_msgs
{

namespace action
{

namespace builder
{

class Init_StrikeBall_SendGoal_Response_stamp
{
public:
  explicit Init_StrikeBall_SendGoal_Response_stamp(::gateball_msgs::action::StrikeBall_SendGoal_Response & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::action::StrikeBall_SendGoal_Response stamp(::gateball_msgs::action::StrikeBall_SendGoal_Response::_stamp_type arg)
  {
    msg_.stamp = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_SendGoal_Response msg_;
};

class Init_StrikeBall_SendGoal_Response_accepted
{
public:
  Init_StrikeBall_SendGoal_Response_accepted()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_StrikeBall_SendGoal_Response_stamp accepted(::gateball_msgs::action::StrikeBall_SendGoal_Response::_accepted_type arg)
  {
    msg_.accepted = std::move(arg);
    return Init_StrikeBall_SendGoal_Response_stamp(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_SendGoal_Response msg_;
};

}  // namespace builder

}  // namespace action

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::action::StrikeBall_SendGoal_Response>()
{
  return gateball_msgs::action::builder::Init_StrikeBall_SendGoal_Response_accepted();
}

}  // namespace gateball_msgs


namespace gateball_msgs
{

namespace action
{

namespace builder
{

class Init_StrikeBall_SendGoal_Event_response
{
public:
  explicit Init_StrikeBall_SendGoal_Event_response(::gateball_msgs::action::StrikeBall_SendGoal_Event & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::action::StrikeBall_SendGoal_Event response(::gateball_msgs::action::StrikeBall_SendGoal_Event::_response_type arg)
  {
    msg_.response = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_SendGoal_Event msg_;
};

class Init_StrikeBall_SendGoal_Event_request
{
public:
  explicit Init_StrikeBall_SendGoal_Event_request(::gateball_msgs::action::StrikeBall_SendGoal_Event & msg)
  : msg_(msg)
  {}
  Init_StrikeBall_SendGoal_Event_response request(::gateball_msgs::action::StrikeBall_SendGoal_Event::_request_type arg)
  {
    msg_.request = std::move(arg);
    return Init_StrikeBall_SendGoal_Event_response(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_SendGoal_Event msg_;
};

class Init_StrikeBall_SendGoal_Event_info
{
public:
  Init_StrikeBall_SendGoal_Event_info()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_StrikeBall_SendGoal_Event_request info(::gateball_msgs::action::StrikeBall_SendGoal_Event::_info_type arg)
  {
    msg_.info = std::move(arg);
    return Init_StrikeBall_SendGoal_Event_request(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_SendGoal_Event msg_;
};

}  // namespace builder

}  // namespace action

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::action::StrikeBall_SendGoal_Event>()
{
  return gateball_msgs::action::builder::Init_StrikeBall_SendGoal_Event_info();
}

}  // namespace gateball_msgs


namespace gateball_msgs
{

namespace action
{

namespace builder
{

class Init_StrikeBall_GetResult_Request_goal_id
{
public:
  Init_StrikeBall_GetResult_Request_goal_id()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  ::gateball_msgs::action::StrikeBall_GetResult_Request goal_id(::gateball_msgs::action::StrikeBall_GetResult_Request::_goal_id_type arg)
  {
    msg_.goal_id = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_GetResult_Request msg_;
};

}  // namespace builder

}  // namespace action

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::action::StrikeBall_GetResult_Request>()
{
  return gateball_msgs::action::builder::Init_StrikeBall_GetResult_Request_goal_id();
}

}  // namespace gateball_msgs


namespace gateball_msgs
{

namespace action
{

namespace builder
{

class Init_StrikeBall_GetResult_Response_result
{
public:
  explicit Init_StrikeBall_GetResult_Response_result(::gateball_msgs::action::StrikeBall_GetResult_Response & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::action::StrikeBall_GetResult_Response result(::gateball_msgs::action::StrikeBall_GetResult_Response::_result_type arg)
  {
    msg_.result = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_GetResult_Response msg_;
};

class Init_StrikeBall_GetResult_Response_status
{
public:
  Init_StrikeBall_GetResult_Response_status()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_StrikeBall_GetResult_Response_result status(::gateball_msgs::action::StrikeBall_GetResult_Response::_status_type arg)
  {
    msg_.status = std::move(arg);
    return Init_StrikeBall_GetResult_Response_result(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_GetResult_Response msg_;
};

}  // namespace builder

}  // namespace action

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::action::StrikeBall_GetResult_Response>()
{
  return gateball_msgs::action::builder::Init_StrikeBall_GetResult_Response_status();
}

}  // namespace gateball_msgs


namespace gateball_msgs
{

namespace action
{

namespace builder
{

class Init_StrikeBall_GetResult_Event_response
{
public:
  explicit Init_StrikeBall_GetResult_Event_response(::gateball_msgs::action::StrikeBall_GetResult_Event & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::action::StrikeBall_GetResult_Event response(::gateball_msgs::action::StrikeBall_GetResult_Event::_response_type arg)
  {
    msg_.response = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_GetResult_Event msg_;
};

class Init_StrikeBall_GetResult_Event_request
{
public:
  explicit Init_StrikeBall_GetResult_Event_request(::gateball_msgs::action::StrikeBall_GetResult_Event & msg)
  : msg_(msg)
  {}
  Init_StrikeBall_GetResult_Event_response request(::gateball_msgs::action::StrikeBall_GetResult_Event::_request_type arg)
  {
    msg_.request = std::move(arg);
    return Init_StrikeBall_GetResult_Event_response(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_GetResult_Event msg_;
};

class Init_StrikeBall_GetResult_Event_info
{
public:
  Init_StrikeBall_GetResult_Event_info()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_StrikeBall_GetResult_Event_request info(::gateball_msgs::action::StrikeBall_GetResult_Event::_info_type arg)
  {
    msg_.info = std::move(arg);
    return Init_StrikeBall_GetResult_Event_request(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_GetResult_Event msg_;
};

}  // namespace builder

}  // namespace action

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::action::StrikeBall_GetResult_Event>()
{
  return gateball_msgs::action::builder::Init_StrikeBall_GetResult_Event_info();
}

}  // namespace gateball_msgs


namespace gateball_msgs
{

namespace action
{

namespace builder
{

class Init_StrikeBall_FeedbackMessage_feedback
{
public:
  explicit Init_StrikeBall_FeedbackMessage_feedback(::gateball_msgs::action::StrikeBall_FeedbackMessage & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::action::StrikeBall_FeedbackMessage feedback(::gateball_msgs::action::StrikeBall_FeedbackMessage::_feedback_type arg)
  {
    msg_.feedback = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_FeedbackMessage msg_;
};

class Init_StrikeBall_FeedbackMessage_goal_id
{
public:
  Init_StrikeBall_FeedbackMessage_goal_id()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_StrikeBall_FeedbackMessage_feedback goal_id(::gateball_msgs::action::StrikeBall_FeedbackMessage::_goal_id_type arg)
  {
    msg_.goal_id = std::move(arg);
    return Init_StrikeBall_FeedbackMessage_feedback(msg_);
  }

private:
  ::gateball_msgs::action::StrikeBall_FeedbackMessage msg_;
};

}  // namespace builder

}  // namespace action

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::action::StrikeBall_FeedbackMessage>()
{
  return gateball_msgs::action::builder::Init_StrikeBall_FeedbackMessage_goal_id();
}

}  // namespace gateball_msgs

#endif  // GATEBALL_MSGS__ACTION__DETAIL__STRIKE_BALL__BUILDER_HPP_
