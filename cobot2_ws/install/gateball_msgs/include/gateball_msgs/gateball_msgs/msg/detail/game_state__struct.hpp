// generated from rosidl_generator_cpp/resource/idl__struct.hpp.em
// with input from gateball_msgs:msg/GameState.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/game_state.hpp"


#ifndef GATEBALL_MSGS__MSG__DETAIL__GAME_STATE__STRUCT_HPP_
#define GATEBALL_MSGS__MSG__DETAIL__GAME_STATE__STRUCT_HPP_

#include <algorithm>
#include <array>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "rosidl_runtime_cpp/bounded_vector.hpp"
#include "rosidl_runtime_cpp/message_initialization.hpp"


#ifndef _WIN32
# define DEPRECATED__gateball_msgs__msg__GameState __attribute__((deprecated))
#else
# define DEPRECATED__gateball_msgs__msg__GameState __declspec(deprecated)
#endif

namespace gateball_msgs
{

namespace msg
{

// message struct
template<class ContainerAllocator>
struct GameState_
{
  using Type = GameState_<ContainerAllocator>;

  explicit GameState_(rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  {
    if (rosidl_runtime_cpp::MessageInitialization::ALL == _init ||
      rosidl_runtime_cpp::MessageInitialization::ZERO == _init)
    {
      this->game_id = "";
      this->game_mode = "";
      this->status = "";
      this->turn_number = 0l;
      this->current_player_id = "";
      this->current_player_type = "";
      this->red_score = 0l;
      this->white_score = 0l;
      this->red_gate_progress = 0l;
      this->white_gate_progress = 0l;
      this->difficulty = "";
    }
  }

  explicit GameState_(const ContainerAllocator & _alloc, rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  : game_id(_alloc),
    game_mode(_alloc),
    status(_alloc),
    current_player_id(_alloc),
    current_player_type(_alloc),
    difficulty(_alloc)
  {
    if (rosidl_runtime_cpp::MessageInitialization::ALL == _init ||
      rosidl_runtime_cpp::MessageInitialization::ZERO == _init)
    {
      this->game_id = "";
      this->game_mode = "";
      this->status = "";
      this->turn_number = 0l;
      this->current_player_id = "";
      this->current_player_type = "";
      this->red_score = 0l;
      this->white_score = 0l;
      this->red_gate_progress = 0l;
      this->white_gate_progress = 0l;
      this->difficulty = "";
    }
  }

  // field types and members
  using _game_id_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _game_id_type game_id;
  using _game_mode_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _game_mode_type game_mode;
  using _status_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _status_type status;
  using _turn_number_type =
    int32_t;
  _turn_number_type turn_number;
  using _current_player_id_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _current_player_id_type current_player_id;
  using _current_player_type_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _current_player_type_type current_player_type;
  using _red_score_type =
    int32_t;
  _red_score_type red_score;
  using _white_score_type =
    int32_t;
  _white_score_type white_score;
  using _red_gate_progress_type =
    int32_t;
  _red_gate_progress_type red_gate_progress;
  using _white_gate_progress_type =
    int32_t;
  _white_gate_progress_type white_gate_progress;
  using _difficulty_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _difficulty_type difficulty;

  // setters for named parameter idiom
  Type & set__game_id(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->game_id = _arg;
    return *this;
  }
  Type & set__game_mode(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->game_mode = _arg;
    return *this;
  }
  Type & set__status(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->status = _arg;
    return *this;
  }
  Type & set__turn_number(
    const int32_t & _arg)
  {
    this->turn_number = _arg;
    return *this;
  }
  Type & set__current_player_id(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->current_player_id = _arg;
    return *this;
  }
  Type & set__current_player_type(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->current_player_type = _arg;
    return *this;
  }
  Type & set__red_score(
    const int32_t & _arg)
  {
    this->red_score = _arg;
    return *this;
  }
  Type & set__white_score(
    const int32_t & _arg)
  {
    this->white_score = _arg;
    return *this;
  }
  Type & set__red_gate_progress(
    const int32_t & _arg)
  {
    this->red_gate_progress = _arg;
    return *this;
  }
  Type & set__white_gate_progress(
    const int32_t & _arg)
  {
    this->white_gate_progress = _arg;
    return *this;
  }
  Type & set__difficulty(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->difficulty = _arg;
    return *this;
  }

  // constant declarations

  // pointer types
  using RawPtr =
    gateball_msgs::msg::GameState_<ContainerAllocator> *;
  using ConstRawPtr =
    const gateball_msgs::msg::GameState_<ContainerAllocator> *;
  using SharedPtr =
    std::shared_ptr<gateball_msgs::msg::GameState_<ContainerAllocator>>;
  using ConstSharedPtr =
    std::shared_ptr<gateball_msgs::msg::GameState_<ContainerAllocator> const>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::msg::GameState_<ContainerAllocator>>>
  using UniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::msg::GameState_<ContainerAllocator>, Deleter>;

  using UniquePtr = UniquePtrWithDeleter<>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::msg::GameState_<ContainerAllocator>>>
  using ConstUniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::msg::GameState_<ContainerAllocator> const, Deleter>;
  using ConstUniquePtr = ConstUniquePtrWithDeleter<>;

  using WeakPtr =
    std::weak_ptr<gateball_msgs::msg::GameState_<ContainerAllocator>>;
  using ConstWeakPtr =
    std::weak_ptr<gateball_msgs::msg::GameState_<ContainerAllocator> const>;

  // pointer types similar to ROS 1, use SharedPtr / ConstSharedPtr instead
  // NOTE: Can't use 'using' here because GNU C++ can't parse attributes properly
  typedef DEPRECATED__gateball_msgs__msg__GameState
    std::shared_ptr<gateball_msgs::msg::GameState_<ContainerAllocator>>
    Ptr;
  typedef DEPRECATED__gateball_msgs__msg__GameState
    std::shared_ptr<gateball_msgs::msg::GameState_<ContainerAllocator> const>
    ConstPtr;

  // comparison operators
  bool operator==(const GameState_ & other) const
  {
    if (this->game_id != other.game_id) {
      return false;
    }
    if (this->game_mode != other.game_mode) {
      return false;
    }
    if (this->status != other.status) {
      return false;
    }
    if (this->turn_number != other.turn_number) {
      return false;
    }
    if (this->current_player_id != other.current_player_id) {
      return false;
    }
    if (this->current_player_type != other.current_player_type) {
      return false;
    }
    if (this->red_score != other.red_score) {
      return false;
    }
    if (this->white_score != other.white_score) {
      return false;
    }
    if (this->red_gate_progress != other.red_gate_progress) {
      return false;
    }
    if (this->white_gate_progress != other.white_gate_progress) {
      return false;
    }
    if (this->difficulty != other.difficulty) {
      return false;
    }
    return true;
  }
  bool operator!=(const GameState_ & other) const
  {
    return !this->operator==(other);
  }
};  // struct GameState_

// alias to use template instance with default allocator
using GameState =
  gateball_msgs::msg::GameState_<std::allocator<void>>;

// constant definitions

}  // namespace msg

}  // namespace gateball_msgs

#endif  // GATEBALL_MSGS__MSG__DETAIL__GAME_STATE__STRUCT_HPP_
