// generated from rosidl_generator_cpp/resource/idl__struct.hpp.em
// with input from gateball_msgs:srv/AskAgent.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/srv/ask_agent.hpp"


#ifndef GATEBALL_MSGS__SRV__DETAIL__ASK_AGENT__STRUCT_HPP_
#define GATEBALL_MSGS__SRV__DETAIL__ASK_AGENT__STRUCT_HPP_

#include <algorithm>
#include <array>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "rosidl_runtime_cpp/bounded_vector.hpp"
#include "rosidl_runtime_cpp/message_initialization.hpp"


#ifndef _WIN32
# define DEPRECATED__gateball_msgs__srv__AskAgent_Request __attribute__((deprecated))
#else
# define DEPRECATED__gateball_msgs__srv__AskAgent_Request __declspec(deprecated)
#endif

namespace gateball_msgs
{

namespace srv
{

// message struct
template<class ContainerAllocator>
struct AskAgent_Request_
{
  using Type = AskAgent_Request_<ContainerAllocator>;

  explicit AskAgent_Request_(rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  {
    if (rosidl_runtime_cpp::MessageInitialization::ALL == _init ||
      rosidl_runtime_cpp::MessageInitialization::ZERO == _init)
    {
      this->user_text = "";
      this->game_id = "";
      this->source = "";
    }
  }

  explicit AskAgent_Request_(const ContainerAllocator & _alloc, rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  : user_text(_alloc),
    game_id(_alloc),
    source(_alloc)
  {
    if (rosidl_runtime_cpp::MessageInitialization::ALL == _init ||
      rosidl_runtime_cpp::MessageInitialization::ZERO == _init)
    {
      this->user_text = "";
      this->game_id = "";
      this->source = "";
    }
  }

  // field types and members
  using _user_text_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _user_text_type user_text;
  using _game_id_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _game_id_type game_id;
  using _source_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _source_type source;

  // setters for named parameter idiom
  Type & set__user_text(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->user_text = _arg;
    return *this;
  }
  Type & set__game_id(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->game_id = _arg;
    return *this;
  }
  Type & set__source(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->source = _arg;
    return *this;
  }

  // constant declarations

  // pointer types
  using RawPtr =
    gateball_msgs::srv::AskAgent_Request_<ContainerAllocator> *;
  using ConstRawPtr =
    const gateball_msgs::srv::AskAgent_Request_<ContainerAllocator> *;
  using SharedPtr =
    std::shared_ptr<gateball_msgs::srv::AskAgent_Request_<ContainerAllocator>>;
  using ConstSharedPtr =
    std::shared_ptr<gateball_msgs::srv::AskAgent_Request_<ContainerAllocator> const>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::srv::AskAgent_Request_<ContainerAllocator>>>
  using UniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::srv::AskAgent_Request_<ContainerAllocator>, Deleter>;

  using UniquePtr = UniquePtrWithDeleter<>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::srv::AskAgent_Request_<ContainerAllocator>>>
  using ConstUniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::srv::AskAgent_Request_<ContainerAllocator> const, Deleter>;
  using ConstUniquePtr = ConstUniquePtrWithDeleter<>;

  using WeakPtr =
    std::weak_ptr<gateball_msgs::srv::AskAgent_Request_<ContainerAllocator>>;
  using ConstWeakPtr =
    std::weak_ptr<gateball_msgs::srv::AskAgent_Request_<ContainerAllocator> const>;

  // pointer types similar to ROS 1, use SharedPtr / ConstSharedPtr instead
  // NOTE: Can't use 'using' here because GNU C++ can't parse attributes properly
  typedef DEPRECATED__gateball_msgs__srv__AskAgent_Request
    std::shared_ptr<gateball_msgs::srv::AskAgent_Request_<ContainerAllocator>>
    Ptr;
  typedef DEPRECATED__gateball_msgs__srv__AskAgent_Request
    std::shared_ptr<gateball_msgs::srv::AskAgent_Request_<ContainerAllocator> const>
    ConstPtr;

  // comparison operators
  bool operator==(const AskAgent_Request_ & other) const
  {
    if (this->user_text != other.user_text) {
      return false;
    }
    if (this->game_id != other.game_id) {
      return false;
    }
    if (this->source != other.source) {
      return false;
    }
    return true;
  }
  bool operator!=(const AskAgent_Request_ & other) const
  {
    return !this->operator==(other);
  }
};  // struct AskAgent_Request_

// alias to use template instance with default allocator
using AskAgent_Request =
  gateball_msgs::srv::AskAgent_Request_<std::allocator<void>>;

// constant definitions

}  // namespace srv

}  // namespace gateball_msgs


#ifndef _WIN32
# define DEPRECATED__gateball_msgs__srv__AskAgent_Response __attribute__((deprecated))
#else
# define DEPRECATED__gateball_msgs__srv__AskAgent_Response __declspec(deprecated)
#endif

namespace gateball_msgs
{

namespace srv
{

// message struct
template<class ContainerAllocator>
struct AskAgent_Response_
{
  using Type = AskAgent_Response_<ContainerAllocator>;

  explicit AskAgent_Response_(rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  {
    if (rosidl_runtime_cpp::MessageInitialization::ALL == _init ||
      rosidl_runtime_cpp::MessageInitialization::ZERO == _init)
    {
      this->success = false;
      this->reply_text = "";
      this->error_reason = "";
    }
  }

  explicit AskAgent_Response_(const ContainerAllocator & _alloc, rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  : reply_text(_alloc),
    error_reason(_alloc)
  {
    if (rosidl_runtime_cpp::MessageInitialization::ALL == _init ||
      rosidl_runtime_cpp::MessageInitialization::ZERO == _init)
    {
      this->success = false;
      this->reply_text = "";
      this->error_reason = "";
    }
  }

  // field types and members
  using _success_type =
    bool;
  _success_type success;
  using _reply_text_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _reply_text_type reply_text;
  using _error_reason_type =
    std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>>;
  _error_reason_type error_reason;

  // setters for named parameter idiom
  Type & set__success(
    const bool & _arg)
  {
    this->success = _arg;
    return *this;
  }
  Type & set__reply_text(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->reply_text = _arg;
    return *this;
  }
  Type & set__error_reason(
    const std::basic_string<char, std::char_traits<char>, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<char>> & _arg)
  {
    this->error_reason = _arg;
    return *this;
  }

  // constant declarations

  // pointer types
  using RawPtr =
    gateball_msgs::srv::AskAgent_Response_<ContainerAllocator> *;
  using ConstRawPtr =
    const gateball_msgs::srv::AskAgent_Response_<ContainerAllocator> *;
  using SharedPtr =
    std::shared_ptr<gateball_msgs::srv::AskAgent_Response_<ContainerAllocator>>;
  using ConstSharedPtr =
    std::shared_ptr<gateball_msgs::srv::AskAgent_Response_<ContainerAllocator> const>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::srv::AskAgent_Response_<ContainerAllocator>>>
  using UniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::srv::AskAgent_Response_<ContainerAllocator>, Deleter>;

  using UniquePtr = UniquePtrWithDeleter<>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::srv::AskAgent_Response_<ContainerAllocator>>>
  using ConstUniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::srv::AskAgent_Response_<ContainerAllocator> const, Deleter>;
  using ConstUniquePtr = ConstUniquePtrWithDeleter<>;

  using WeakPtr =
    std::weak_ptr<gateball_msgs::srv::AskAgent_Response_<ContainerAllocator>>;
  using ConstWeakPtr =
    std::weak_ptr<gateball_msgs::srv::AskAgent_Response_<ContainerAllocator> const>;

  // pointer types similar to ROS 1, use SharedPtr / ConstSharedPtr instead
  // NOTE: Can't use 'using' here because GNU C++ can't parse attributes properly
  typedef DEPRECATED__gateball_msgs__srv__AskAgent_Response
    std::shared_ptr<gateball_msgs::srv::AskAgent_Response_<ContainerAllocator>>
    Ptr;
  typedef DEPRECATED__gateball_msgs__srv__AskAgent_Response
    std::shared_ptr<gateball_msgs::srv::AskAgent_Response_<ContainerAllocator> const>
    ConstPtr;

  // comparison operators
  bool operator==(const AskAgent_Response_ & other) const
  {
    if (this->success != other.success) {
      return false;
    }
    if (this->reply_text != other.reply_text) {
      return false;
    }
    if (this->error_reason != other.error_reason) {
      return false;
    }
    return true;
  }
  bool operator!=(const AskAgent_Response_ & other) const
  {
    return !this->operator==(other);
  }
};  // struct AskAgent_Response_

// alias to use template instance with default allocator
using AskAgent_Response =
  gateball_msgs::srv::AskAgent_Response_<std::allocator<void>>;

// constant definitions

}  // namespace srv

}  // namespace gateball_msgs


// Include directives for member types
// Member 'info'
#include "service_msgs/msg/detail/service_event_info__struct.hpp"

#ifndef _WIN32
# define DEPRECATED__gateball_msgs__srv__AskAgent_Event __attribute__((deprecated))
#else
# define DEPRECATED__gateball_msgs__srv__AskAgent_Event __declspec(deprecated)
#endif

namespace gateball_msgs
{

namespace srv
{

// message struct
template<class ContainerAllocator>
struct AskAgent_Event_
{
  using Type = AskAgent_Event_<ContainerAllocator>;

  explicit AskAgent_Event_(rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  : info(_init)
  {
    (void)_init;
  }

  explicit AskAgent_Event_(const ContainerAllocator & _alloc, rosidl_runtime_cpp::MessageInitialization _init = rosidl_runtime_cpp::MessageInitialization::ALL)
  : info(_alloc, _init)
  {
    (void)_init;
  }

  // field types and members
  using _info_type =
    service_msgs::msg::ServiceEventInfo_<ContainerAllocator>;
  _info_type info;
  using _request_type =
    rosidl_runtime_cpp::BoundedVector<gateball_msgs::srv::AskAgent_Request_<ContainerAllocator>, 1, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<gateball_msgs::srv::AskAgent_Request_<ContainerAllocator>>>;
  _request_type request;
  using _response_type =
    rosidl_runtime_cpp::BoundedVector<gateball_msgs::srv::AskAgent_Response_<ContainerAllocator>, 1, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<gateball_msgs::srv::AskAgent_Response_<ContainerAllocator>>>;
  _response_type response;

  // setters for named parameter idiom
  Type & set__info(
    const service_msgs::msg::ServiceEventInfo_<ContainerAllocator> & _arg)
  {
    this->info = _arg;
    return *this;
  }
  Type & set__request(
    const rosidl_runtime_cpp::BoundedVector<gateball_msgs::srv::AskAgent_Request_<ContainerAllocator>, 1, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<gateball_msgs::srv::AskAgent_Request_<ContainerAllocator>>> & _arg)
  {
    this->request = _arg;
    return *this;
  }
  Type & set__response(
    const rosidl_runtime_cpp::BoundedVector<gateball_msgs::srv::AskAgent_Response_<ContainerAllocator>, 1, typename std::allocator_traits<ContainerAllocator>::template rebind_alloc<gateball_msgs::srv::AskAgent_Response_<ContainerAllocator>>> & _arg)
  {
    this->response = _arg;
    return *this;
  }

  // constant declarations

  // pointer types
  using RawPtr =
    gateball_msgs::srv::AskAgent_Event_<ContainerAllocator> *;
  using ConstRawPtr =
    const gateball_msgs::srv::AskAgent_Event_<ContainerAllocator> *;
  using SharedPtr =
    std::shared_ptr<gateball_msgs::srv::AskAgent_Event_<ContainerAllocator>>;
  using ConstSharedPtr =
    std::shared_ptr<gateball_msgs::srv::AskAgent_Event_<ContainerAllocator> const>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::srv::AskAgent_Event_<ContainerAllocator>>>
  using UniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::srv::AskAgent_Event_<ContainerAllocator>, Deleter>;

  using UniquePtr = UniquePtrWithDeleter<>;

  template<typename Deleter = std::default_delete<
      gateball_msgs::srv::AskAgent_Event_<ContainerAllocator>>>
  using ConstUniquePtrWithDeleter =
    std::unique_ptr<gateball_msgs::srv::AskAgent_Event_<ContainerAllocator> const, Deleter>;
  using ConstUniquePtr = ConstUniquePtrWithDeleter<>;

  using WeakPtr =
    std::weak_ptr<gateball_msgs::srv::AskAgent_Event_<ContainerAllocator>>;
  using ConstWeakPtr =
    std::weak_ptr<gateball_msgs::srv::AskAgent_Event_<ContainerAllocator> const>;

  // pointer types similar to ROS 1, use SharedPtr / ConstSharedPtr instead
  // NOTE: Can't use 'using' here because GNU C++ can't parse attributes properly
  typedef DEPRECATED__gateball_msgs__srv__AskAgent_Event
    std::shared_ptr<gateball_msgs::srv::AskAgent_Event_<ContainerAllocator>>
    Ptr;
  typedef DEPRECATED__gateball_msgs__srv__AskAgent_Event
    std::shared_ptr<gateball_msgs::srv::AskAgent_Event_<ContainerAllocator> const>
    ConstPtr;

  // comparison operators
  bool operator==(const AskAgent_Event_ & other) const
  {
    if (this->info != other.info) {
      return false;
    }
    if (this->request != other.request) {
      return false;
    }
    if (this->response != other.response) {
      return false;
    }
    return true;
  }
  bool operator!=(const AskAgent_Event_ & other) const
  {
    return !this->operator==(other);
  }
};  // struct AskAgent_Event_

// alias to use template instance with default allocator
using AskAgent_Event =
  gateball_msgs::srv::AskAgent_Event_<std::allocator<void>>;

// constant definitions

}  // namespace srv

}  // namespace gateball_msgs

namespace gateball_msgs
{

namespace srv
{

struct AskAgent
{
  using Request = gateball_msgs::srv::AskAgent_Request;
  using Response = gateball_msgs::srv::AskAgent_Response;
  using Event = gateball_msgs::srv::AskAgent_Event;
};

}  // namespace srv

}  // namespace gateball_msgs

#endif  // GATEBALL_MSGS__SRV__DETAIL__ASK_AGENT__STRUCT_HPP_
