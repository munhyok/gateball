// generated from rosidl_generator_cpp/resource/idl__struct.hpp.em
// with input from gateball_msgs:msg/AgentStatus.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/agent_status.hpp"


#ifndef GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__STRUCT_HPP_
#define GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__STRUCT_HPP_

#include <algorithm>
#include <array>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "rosidl_runtime_cpp/bounded_vector.hpp"
#include "rosidl_runtime_cpp/message_initialization.hpp"


#ifndef _WIN32
# define DEPRECATED__gateball_msgs__msg__AgentStatus __attribute__((deprecated))
#else
# define DEPRECATED__gateball_msgs__msg__AgentStatus __declspec(deprecated)
#endif

namespace gateball_msgs
{

namespace msg
{

// message struct
template<class ContainerAllocator>
struct AgentStatus_
{
  using Type = AgentStatus_<ContainerAllocator>;

  explicit AgentStatus_(rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  {
    if (rosidl_runtime_cpp::MessageInitialization::ALL == _init ||
      rosidl_runtime_cpp::MessageInitialization::ZERO == _init)
    {
      this->state = "";
      this->source = "";
      this->text = "";
      this->game_id = "";
    }
  }

  explicit AgentStatus_(const ContainerAllocator & _alloc, rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  : state(_alloc),
    source(_alloc),
    text(_alloc),
    game_id(_alloc)
  {
    if (rosidl_runtime_cpp::MessageInitialization::ALL == _init ||
      rosidl_runtime_cpp::MessageInitialization::ZERO == _init)
    {
      this->state = "";
      this->source = "";
      this->text = "";
      this->game_id = "";
    }
  }

  // field types and members
  using _state_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _state_type state;
  using _source_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _source_type source;
  using _text_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _text_type text;
  using _game_id_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _game_id_type game_id;

  // setters for named parameter idiom
  Type & set__state(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->state = _arg;
    return *this;
  }
  Type & set__source(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->source = _arg;
    return *this;
  }
  Type & set__text(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->text = _arg;
    return *this;
  }
  Type & set__game_id(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->game_id = _arg;
    return *this;
  }

  // constant declarations

  // pointer types
  using RawPtr =
    gateball_msgs::msg::AgentStatus_<ContainerAllocator> *;
  using ConstRawPtr =
    const gateball_msgs::msg::AgentStatus_<ContainerAllocator> *;
  using SharedPtr =
    std::shared_ptr<gateball_msgs::msg::AgentStatus_<ContainerAllocator>>;
  using ConstSharedPtr =
    std::shared_ptr<gateball_msgs::msg::AgentStatus_<ContainerAllocator> const>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::msg::AgentStatus_<ContainerAllocator>>>
  using UniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::msg::AgentStatus_<ContainerAllocator>, Deleter>;

  using UniquePtr = UniquePtrWithDeleter<>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::msg::AgentStatus_<ContainerAllocator>>>
  using ConstUniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::msg::AgentStatus_<ContainerAllocator> const, Deleter>;
  using ConstUniquePtr = ConstUniquePtrWithDeleter<>;

  using WeakPtr =
    std::weak_ptr<gateball_msgs::msg::AgentStatus_<ContainerAllocator>>;
  using ConstWeakPtr =
    std::weak_ptr<gateball_msgs::msg::AgentStatus_<ContainerAllocator> const>;

  // pointer types similar to ROS 1, use SharedPtr / ConstSharedPtr instead
  // NOTE: Can't use 'using' here because GNU C++ can't parse attributes properly
  typedef DEPRECATED__gateball_msgs__msg__AgentStatus
    std::shared_ptr<gateball_msgs::msg::AgentStatus_<ContainerAllocator>>
    Ptr;
  typedef DEPRECATED__gateball_msgs__msg__AgentStatus
    std::shared_ptr<gateball_msgs::msg::AgentStatus_<ContainerAllocator> const>
    ConstPtr;

  // comparison operators
  bool operator==(const AgentStatus_ & other) const
  {
    if (this->state != other.state) {
      return false;
    }
    if (this->source != other.source) {
      return false;
    }
    if (this->text != other.text) {
      return false;
    }
    if (this->game_id != other.game_id) {
      return false;
    }
    return true;
  }
  bool operator!=(const AgentStatus_ & other) const
  {
    return !this->operator==(other);
  }
};  // struct AgentStatus_

// alias to use template instance with default allocator
using AgentStatus =
  gateball_msgs::msg::AgentStatus_<std::allocator<void>>;

// constant definitions

}  // namespace msg

}  // namespace gateball_msgs

#endif  // GATEBALL_MSGS__MSG__DETAIL__AGENT_STATUS__STRUCT_HPP_
