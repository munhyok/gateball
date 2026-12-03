// generated from rosidl_generator_cpp/resource/idl__struct.hpp.em
// with input from gateball_msgs:msg/FieldScan.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/field_scan.hpp"


#ifndef GATEBALL_MSGS__MSG__DETAIL__FIELD_SCAN__STRUCT_HPP_
#define GATEBALL_MSGS__MSG__DETAIL__FIELD_SCAN__STRUCT_HPP_

#include <algorithm>
#include <array>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "rosidl_runtime_cpp/bounded_vector.hpp"
#include "rosidl_runtime_cpp/message_initialization.hpp"


// Include directives for member types
// Member 'header'
#include "std_msgs/msg/detail/header__struct.hpp"
// Member 'ball_positions'
// Member 'gate_positions'
#include "geometry_msgs/msg/detail/point__struct.hpp"

#ifndef _WIN32
# define DEPRECATED__gateball_msgs__msg__FieldScan __attribute__((deprecated))
#else
# define DEPRECATED__gateball_msgs__msg__FieldScan __declspec(deprecated)
#endif

namespace gateball_msgs
{

namespace msg
{

// message struct
template<class ContainerAllocator>
struct FieldScan_
{
  using Type = FieldScan_<ContainerAllocator>;

  explicit FieldScan_(rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  : header(_init)
  {
    if (rosidl_runtime_cpp::MessageInitialization::ALL == _init ||
      rosidl_runtime_cpp::MessageInitialization::ZERO == _init)
    {
      this->game_id = "";
      this->scan_trigger = "";
    }
  }

  explicit FieldScan_(const ContainerAllocator & _alloc, rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  : header(_alloc, _init),
    game_id(_alloc),
    scan_trigger(_alloc)
  {
    if (rosidl_runtime_cpp::MessageInitialization::ALL == _init ||
      rosidl_runtime_cpp::MessageInitialization::ZERO == _init)
    {
      this->game_id = "";
      this->scan_trigger = "";
    }
  }

  // field types and members
  using _header_type =
    std_msgs::msg::Header_<ContainerAllocator>;
  _header_type header;
  using _game_id_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _game_id_type game_id;
  using _scan_trigger_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _scan_trigger_type scan_trigger;
  using _ball_ids_type =
    std::vector<std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>>>;
  _ball_ids_type ball_ids;
  using _ball_colors_type =
    std::vector<std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>>>;
  _ball_colors_type ball_colors;
  using _ball_positions_type =
    std::vector<geometry_msgs::msg::Point_<ContainerAllocator>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<geometry_msgs::msg::Point_<ContainerAllocator>>>;
  _ball_positions_type ball_positions;
  using _balls_in_bounds_type =
    std::vector<bool, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<bool>>;
  _balls_in_bounds_type balls_in_bounds;
  using _gate_numbers_type =
    std::vector<int32_t, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<int32_t>>;
  _gate_numbers_type gate_numbers;
  using _gate_positions_type =
    std::vector<geometry_msgs::msg::Point_<ContainerAllocator>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<geometry_msgs::msg::Point_<ContainerAllocator>>>;
  _gate_positions_type gate_positions;
  using _gate_angles_deg_type =
    std::vector<double, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<double>>;
  _gate_angles_deg_type gate_angles_deg;

  // setters for named parameter idiom
  Type & set__header(
    const std_msgs::msg::Header_<ContainerAllocator> & _arg)
  {
    this->header = _arg;
    return *this;
  }
  Type & set__game_id(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->game_id = _arg;
    return *this;
  }
  Type & set__scan_trigger(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->scan_trigger = _arg;
    return *this;
  }
  Type & set__ball_ids(
    const std::vector<std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>>> & _arg)
  {
    this->ball_ids = _arg;
    return *this;
  }
  Type & set__ball_colors(
    const std::vector<std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>>> & _arg)
  {
    this->ball_colors = _arg;
    return *this;
  }
  Type & set__ball_positions(
    const std::vector<geometry_msgs::msg::Point_<ContainerAllocator>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<geometry_msgs::msg::Point_<ContainerAllocator>>> & _arg)
  {
    this->ball_positions = _arg;
    return *this;
  }
  Type & set__balls_in_bounds(
    const std::vector<bool, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<bool>> & _arg)
  {
    this->balls_in_bounds = _arg;
    return *this;
  }
  Type & set__gate_numbers(
    const std::vector<int32_t, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<int32_t>> & _arg)
  {
    this->gate_numbers = _arg;
    return *this;
  }
  Type & set__gate_positions(
    const std::vector<geometry_msgs::msg::Point_<ContainerAllocator>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<geometry_msgs::msg::Point_<ContainerAllocator>>> & _arg)
  {
    this->gate_positions = _arg;
    return *this;
  }
  Type & set__gate_angles_deg(
    const std::vector<double, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<double>> & _arg)
  {
    this->gate_angles_deg = _arg;
    return *this;
  }

  // constant declarations

  // pointer types
  using RawPtr =
    gateball_msgs::msg::FieldScan_<ContainerAllocator> *;
  using ConstRawPtr =
    const gateball_msgs::msg::FieldScan_<ContainerAllocator> *;
  using SharedPtr =
    std::shared_ptr<gateball_msgs::msg::FieldScan_<ContainerAllocator>>;
  using ConstSharedPtr =
    std::shared_ptr<gateball_msgs::msg::FieldScan_<ContainerAllocator> const>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::msg::FieldScan_<ContainerAllocator>>>
  using UniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::msg::FieldScan_<ContainerAllocator>, Deleter>;

  using UniquePtr = UniquePtrWithDeleter<>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::msg::FieldScan_<ContainerAllocator>>>
  using ConstUniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::msg::FieldScan_<ContainerAllocator> const, Deleter>;
  using ConstUniquePtr = ConstUniquePtrWithDeleter<>;

  using WeakPtr =
    std::weak_ptr<gateball_msgs::msg::FieldScan_<ContainerAllocator>>;
  using ConstWeakPtr =
    std::weak_ptr<gateball_msgs::msg::FieldScan_<ContainerAllocator> const>;

  // pointer types similar to ROS 1, use SharedPtr / ConstSharedPtr instead
  // NOTE: Can't use 'using' here because GNU C++ can't parse attributes properly
  typedef DEPRECATED__gateball_msgs__msg__FieldScan
    std::shared_ptr<gateball_msgs::msg::FieldScan_<ContainerAllocator>>
    Ptr;
  typedef DEPRECATED__gateball_msgs__msg__FieldScan
    std::shared_ptr<gateball_msgs::msg::FieldScan_<ContainerAllocator> const>
    ConstPtr;

  // comparison operators
  bool operator==(const FieldScan_ & other) const
  {
    if (this->header != other.header) {
      return false;
    }
    if (this->game_id != other.game_id) {
      return false;
    }
    if (this->scan_trigger != other.scan_trigger) {
      return false;
    }
    if (this->ball_ids != other.ball_ids) {
      return false;
    }
    if (this->ball_colors != other.ball_colors) {
      return false;
    }
    if (this->ball_positions != other.ball_positions) {
      return false;
    }
    if (this->balls_in_bounds != other.balls_in_bounds) {
      return false;
    }
    if (this->gate_numbers != other.gate_numbers) {
      return false;
    }
    if (this->gate_positions != other.gate_positions) {
      return false;
    }
    if (this->gate_angles_deg != other.gate_angles_deg) {
      return false;
    }
    return true;
  }
  bool operator!=(const FieldScan_ & other) const
  {
    return !this->operator==(other);
  }
};  // struct FieldScan_

// alias to use template instance with default allocator
using FieldScan =
  gateball_msgs::msg::FieldScan_<std::allocator<void>>;

// constant definitions

}  // namespace msg

}  // namespace gateball_msgs

#endif  // GATEBALL_MSGS__MSG__DETAIL__FIELD_SCAN__STRUCT_HPP_
