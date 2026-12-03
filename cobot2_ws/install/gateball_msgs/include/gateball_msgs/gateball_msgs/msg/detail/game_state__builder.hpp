// generated from rosidl_generator_cpp/resource/idl__builder.hpp.em
// with input from gateball_msgs:msg/GameState.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/game_state.hpp"


#ifndef GATEBALL_MSGS__MSG__DETAIL__GAME_STATE__BUILDER_HPP_
#define GATEBALL_MSGS__MSG__DETAIL__GAME_STATE__BUILDER_HPP_

#include <algorithm>
#include <utility>

#include "gateball_msgs/msg/detail/game_state__struct.hpp"
#include "rosidl_runtime_cpp/message_initialization.hpp"


namespace gateball_msgs
{

namespace msg
{

namespace builder
{

class Init_GameState_difficulty
{
public:
  explicit Init_GameState_difficulty(::gateball_msgs::msg::GameState & msg)
  : msg_(msg)
  {}
  ::gateball_msgs::msg::GameState difficulty(::gateball_msgs::msg::GameState::_difficulty_type arg)
  {
    msg_.difficulty = std::move(arg);
    return std::move(msg_);
  }

private:
  ::gateball_msgs::msg::GameState msg_;
};

class Init_GameState_white_gate_progress
{
public:
  explicit Init_GameState_white_gate_progress(::gateball_msgs::msg::GameState & msg)
  : msg_(msg)
  {}
  Init_GameState_difficulty white_gate_progress(::gateball_msgs::msg::GameState::_white_gate_progress_type arg)
  {
    msg_.white_gate_progress = std::move(arg);
    return Init_GameState_difficulty(msg_);
  }

private:
  ::gateball_msgs::msg::GameState msg_;
};

class Init_GameState_red_gate_progress
{
public:
  explicit Init_GameState_red_gate_progress(::gateball_msgs::msg::GameState & msg)
  : msg_(msg)
  {}
  Init_GameState_white_gate_progress red_gate_progress(::gateball_msgs::msg::GameState::_red_gate_progress_type arg)
  {
    msg_.red_gate_progress = std::move(arg);
    return Init_GameState_white_gate_progress(msg_);
  }

private:
  ::gateball_msgs::msg::GameState msg_;
};

class Init_GameState_white_score
{
public:
  explicit Init_GameState_white_score(::gateball_msgs::msg::GameState & msg)
  : msg_(msg)
  {}
  Init_GameState_red_gate_progress white_score(::gateball_msgs::msg::GameState::_white_score_type arg)
  {
    msg_.white_score = std::move(arg);
    return Init_GameState_red_gate_progress(msg_);
  }

private:
  ::gateball_msgs::msg::GameState msg_;
};

class Init_GameState_red_score
{
public:
  explicit Init_GameState_red_score(::gateball_msgs::msg::GameState & msg)
  : msg_(msg)
  {}
  Init_GameState_white_score red_score(::gateball_msgs::msg::GameState::_red_score_type arg)
  {
    msg_.red_score = std::move(arg);
    return Init_GameState_white_score(msg_);
  }

private:
  ::gateball_msgs::msg::GameState msg_;
};

class Init_GameState_current_player_type
{
public:
  explicit Init_GameState_current_player_type(::gateball_msgs::msg::GameState & msg)
  : msg_(msg)
  {}
  Init_GameState_red_score current_player_type(::gateball_msgs::msg::GameState::_current_player_type_type arg)
  {
    msg_.current_player_type = std::move(arg);
    return Init_GameState_red_score(msg_);
  }

private:
  ::gateball_msgs::msg::GameState msg_;
};

class Init_GameState_current_player_id
{
public:
  explicit Init_GameState_current_player_id(::gateball_msgs::msg::GameState & msg)
  : msg_(msg)
  {}
  Init_GameState_current_player_type current_player_id(::gateball_msgs::msg::GameState::_current_player_id_type arg)
  {
    msg_.current_player_id = std::move(arg);
    return Init_GameState_current_player_type(msg_);
  }

private:
  ::gateball_msgs::msg::GameState msg_;
};

class Init_GameState_turn_number
{
public:
  explicit Init_GameState_turn_number(::gateball_msgs::msg::GameState & msg)
  : msg_(msg)
  {}
  Init_GameState_current_player_id turn_number(::gateball_msgs::msg::GameState::_turn_number_type arg)
  {
    msg_.turn_number = std::move(arg);
    return Init_GameState_current_player_id(msg_);
  }

private:
  ::gateball_msgs::msg::GameState msg_;
};

class Init_GameState_status
{
public:
  explicit Init_GameState_status(::gateball_msgs::msg::GameState & msg)
  : msg_(msg)
  {}
  Init_GameState_turn_number status(::gateball_msgs::msg::GameState::_status_type arg)
  {
    msg_.status = std::move(arg);
    return Init_GameState_turn_number(msg_);
  }

private:
  ::gateball_msgs::msg::GameState msg_;
};

class Init_GameState_game_mode
{
public:
  explicit Init_GameState_game_mode(::gateball_msgs::msg::GameState & msg)
  : msg_(msg)
  {}
  Init_GameState_status game_mode(::gateball_msgs::msg::GameState::_game_mode_type arg)
  {
    msg_.game_mode = std::move(arg);
    return Init_GameState_status(msg_);
  }

private:
  ::gateball_msgs::msg::GameState msg_;
};

class Init_GameState_game_id
{
public:
  Init_GameState_game_id()
  : msg_(::rosidl_runtime_cpp::MessageInitialization::SKIP)
  {}
  Init_GameState_game_mode game_id(::gateball_msgs::msg::GameState::_game_id_type arg)
  {
    msg_.game_id = std::move(arg);
    return Init_GameState_game_mode(msg_);
  }

private:
  ::gateball_msgs::msg::GameState msg_;
};

}  // namespace builder

}  // namespace msg

template<typename MessageType>
auto build();

template<>
inline
auto build<::gateball_msgs::msg::GameState>()
{
  return gateball_msgs::msg::builder::Init_GameState_game_id();
}

}  // namespace gateball_msgs

#endif  // GATEBALL_MSGS__MSG__DETAIL__GAME_STATE__BUILDER_HPP_
