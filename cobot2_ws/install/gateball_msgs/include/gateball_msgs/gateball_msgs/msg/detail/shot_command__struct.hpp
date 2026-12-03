// generated from rosidl_generator_cpp/resource/idl__struct.hpp.em
// with input from gateball_msgs:msg/ShotCommand.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/shot_command.hpp"


#ifndef GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__STRUCT_HPP_
#define GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__STRUCT_HPP_

#include <algorithm>
#include <array>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "rosidl_runtime_cpp/bounded_vector.hpp"
#include "rosidl_runtime_cpp/message_initialization.hpp"


#ifndef _WIN32
# define DEPRECATED__gateball_msgs__msg__ShotCommand __attribute__((deprecated))
#else
# define DEPRECATED__gateball_msgs__msg__ShotCommand __declspec(deprecated)
#endif

namespace gateball_msgs
{

namespace msg
{

// message struct
template<class ContainerAllocator>
struct ShotCommand_
{
  using Type = ShotCommand_<ContainerAllocator>;

  explicit ShotCommand_(rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  {
    if (rosidl_runtime_cpp::MessageInitialization::ALL == _init ||
      rosidl_runtime_cpp::MessageInitialization::ZERO == _init)
    {
      this->sender = "";
      this->player_id = "";
      this->aim_deg = 0.0;
      this->power_percent = 0.0;
      this->timestamp = 0.0;
    }
  }

  explicit ShotCommand_(const ContainerAllocator & _alloc, rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  : sender(_alloc),
    player_id(_alloc)
  {
    if (rosidl_runtime_cpp::MessageInitialization::ALL == _init ||
      rosidl_runtime_cpp::MessageInitialization::ZERO == _init)
    {
      this->sender = "";
      this->player_id = "";
      this->aim_deg = 0.0;
      this->power_percent = 0.0;
      this->timestamp = 0.0;
    }
  }

  // field types and members
  using _sender_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _sender_type sender;
  using _player_id_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _player_id_type player_id;
  using _aim_deg_type =
    double;
  _aim_deg_type aim_deg;
  using _power_percent_type =
    double;
  _power_percent_type power_percent;
  using _timestamp_type =
    double;
  _timestamp_type timestamp;

  // setters for named parameter idiom
  Type & set__sender(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->sender = _arg;
    return *this;
  }
  Type & set__player_id(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->player_id = _arg;
    return *this;
  }
  Type & set__aim_deg(
    const double & _arg)
  {
    this->aim_deg = _arg;
    return *this;
  }
  Type & set__power_percent(
    const double & _arg)
  {
    this->power_percent = _arg;
    return *this;
  }
  Type & set__timestamp(
    const double & _arg)
  {
    this->timestamp = _arg;
    return *this;
  }

  // constant declarations

  // pointer types
  using RawPtr =
    gateball_msgs::msg::ShotCommand_<ContainerAllocator> *;
  using ConstRawPtr =
    const gateball_msgs::msg::ShotCommand_<ContainerAllocator> *;
  using SharedPtr =
    std::shared_ptr<gateball_msgs::msg::ShotCommand_<ContainerAllocator>>;
  using ConstSharedPtr =
    std::shared_ptr<gateball_msgs::msg::ShotCommand_<ContainerAllocator> const>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::msg::ShotCommand_<ContainerAllocator>>>
  using UniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::msg::ShotCommand_<ContainerAllocator>, Deleter>;

  using UniquePtr = UniquePtrWithDeleter<>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::msg::ShotCommand_<ContainerAllocator>>>
  using ConstUniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::msg::ShotCommand_<ContainerAllocator> const, Deleter>;
  using ConstUniquePtr = ConstUniquePtrWithDeleter<>;

  using WeakPtr =
    std::weak_ptr<gateball_msgs::msg::ShotCommand_<ContainerAllocator>>;
  using ConstWeakPtr =
    std::weak_ptr<gateball_msgs::msg::ShotCommand_<ContainerAllocator> const>;

  // pointer types similar to ROS 1, use SharedPtr / ConstSharedPtr instead
  // NOTE: Can't use 'using' here because GNU C++ can't parse attributes properly
  typedef DEPRECATED__gateball_msgs__msg__ShotCommand
    std::shared_ptr<gateball_msgs::msg::ShotCommand_<ContainerAllocator>>
    Ptr;
  typedef DEPRECATED__gateball_msgs__msg__ShotCommand
    std::shared_ptr<gateball_msgs::msg::ShotCommand_<ContainerAllocator> const>
    ConstPtr;

  // comparison operators
  bool operator==(const ShotCommand_ & other) const
  {
    if (this->sender != other.sender) {
      return false;
    }
    if (this->player_id != other.player_id) {
      return false;
    }
    if (this->aim_deg != other.aim_deg) {
      return false;
    }
    if (this->power_percent != other.power_percent) {
      return false;
    }
    if (this->timestamp != other.timestamp) {
      return false;
    }
    return true;
  }
  bool operator!=(const ShotCommand_ & other) const
  {
    return !this->operator==(other);
  }
};  // struct ShotCommand_

// alias to use template instance with default allocator
using ShotCommand =
  gateball_msgs::msg::ShotCommand_<std::allocator<void>>;

// constant definitions

}  // namespace msg

}  // namespace gateball_msgs

#endif  // GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__STRUCT_HPP_
