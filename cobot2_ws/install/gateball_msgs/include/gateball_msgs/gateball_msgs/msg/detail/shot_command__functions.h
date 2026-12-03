// generated from rosidl_generator_c/resource/idl__functions.h.em
// with input from gateball_msgs:msg/ShotCommand.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/msg/shot_command.h"


#ifndef GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__FUNCTIONS_H_
#define GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__FUNCTIONS_H_

#ifdef __cplusplus
extern "C"
{
#endif

#include <stdbool.h>
#include <stdlib.h>

#include "rosidl_runtime_c/action_type_support_struct.h"
#include "rosidl_runtime_c/message_type_support_struct.h"
#include "rosidl_runtime_c/service_type_support_struct.h"
#include "rosidl_runtime_c/type_description/type_description__struct.h"
#include "rosidl_runtime_c/type_description/type_source__struct.h"
#include "rosidl_runtime_c/type_hash.h"
#include "rosidl_runtime_c/visibility_control.h"
#include "gateball_msgs/msg/rosidl_generator_c__visibility_control.h"

#include "gateball_msgs/msg/detail/shot_command__struct.h"

/// Initialize msg/ShotCommand message.
/**
 * If the init function is called twice for the same message without
 * calling fini inbetween previously allocated memory will be leaked.
 * \param[in,out] msg The previously allocated message pointer.
 * Fields without a default value will not be initialized by this function.
 * You might want to call memset(msg, 0, sizeof(
 * gateball_msgs__msg__ShotCommand
 * )) before or use
 * gateball_msgs__msg__ShotCommand__create()
 * to allocate and initialize the message.
 * \return true if initialization was successful, otherwise false
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__msg__ShotCommand__init(gateball_msgs__msg__ShotCommand * msg);

/// Finalize msg/ShotCommand message.
/**
 * \param[in,out] msg The allocated message pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__msg__ShotCommand__fini(gateball_msgs__msg__ShotCommand * msg);

/// Create msg/ShotCommand message.
/**
 * It allocates the memory for the message, sets the memory to zero, and
 * calls
 * gateball_msgs__msg__ShotCommand__init().
 * \return The pointer to the initialized message if successful,
 * otherwise NULL
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
gateball_msgs__msg__ShotCommand *
gateball_msgs__msg__ShotCommand__create(void);

/// Destroy msg/ShotCommand message.
/**
 * It calls
 * gateball_msgs__msg__ShotCommand__fini()
 * and frees the memory of the message.
 * \param[in,out] msg The allocated message pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__msg__ShotCommand__destroy(gateball_msgs__msg__ShotCommand * msg);

/// Check for msg/ShotCommand message equality.
/**
 * \param[in] lhs The message on the left hand size of the equality operator.
 * \param[in] rhs The message on the right hand size of the equality operator.
 * \return true if messages are equal, otherwise false.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__msg__ShotCommand__are_equal(const gateball_msgs__msg__ShotCommand * lhs, const gateball_msgs__msg__ShotCommand * rhs);

/// Copy a msg/ShotCommand message.
/**
 * This functions performs a deep copy, as opposed to the shallow copy that
 * plain assignment yields.
 *
 * \param[in] input The source message pointer.
 * \param[out] output The target message pointer, which must
 *   have been initialized before calling this function.
 * \return true if successful, or false if either pointer is null
 *   or memory allocation fails.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__msg__ShotCommand__copy(
  const gateball_msgs__msg__ShotCommand * input,
  gateball_msgs__msg__ShotCommand * output);

/// Retrieve pointer to the hash of the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_type_hash_t *
gateball_msgs__msg__ShotCommand__get_type_hash(
  const rosidl_message_type_support_t * type_support);

/// Retrieve pointer to the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeDescription *
gateball_msgs__msg__ShotCommand__get_type_description(
  const rosidl_message_type_support_t * type_support);

/// Retrieve pointer to the single raw source text that defined this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeSource *
gateball_msgs__msg__ShotCommand__get_individual_type_description_source(
  const rosidl_message_type_support_t * type_support);

/// Retrieve pointer to the recursive raw sources that defined the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeSource__Sequence *
gateball_msgs__msg__ShotCommand__get_type_description_sources(
  const rosidl_message_type_support_t * type_support);

/// Initialize array of msg/ShotCommand messages.
/**
 * It allocates the memory for the number of elements and calls
 * gateball_msgs__msg__ShotCommand__init()
 * for each element of the array.
 * \param[in,out] array The allocated array pointer.
 * \param[in] size The size / capacity of the array.
 * \return true if initialization was successful, otherwise false
 * If the array pointer is valid and the size is zero it is guaranteed
 # to return true.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__msg__ShotCommand__Sequence__init(gateball_msgs__msg__ShotCommand__Sequence * array, size_t size);

/// Finalize array of msg/ShotCommand messages.
/**
 * It calls
 * gateball_msgs__msg__ShotCommand__fini()
 * for each element of the array and frees the memory for the number of
 * elements.
 * \param[in,out] array The initialized array pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__msg__ShotCommand__Sequence__fini(gateball_msgs__msg__ShotCommand__Sequence * array);

/// Create array of msg/ShotCommand messages.
/**
 * It allocates the memory for the array and calls
 * gateball_msgs__msg__ShotCommand__Sequence__init().
 * \param[in] size The size / capacity of the array.
 * \return The pointer to the initialized array if successful, otherwise NULL
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
gateball_msgs__msg__ShotCommand__Sequence *
gateball_msgs__msg__ShotCommand__Sequence__create(size_t size);

/// Destroy array of msg/ShotCommand messages.
/**
 * It calls
 * gateball_msgs__msg__ShotCommand__Sequence__fini()
 * on the array,
 * and frees the memory of the array.
 * \param[in,out] array The initialized array pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__msg__ShotCommand__Sequence__destroy(gateball_msgs__msg__ShotCommand__Sequence * array);

/// Check for msg/ShotCommand message array equality.
/**
 * \param[in] lhs The message array on the left hand size of the equality operator.
 * \param[in] rhs The message array on the right hand size of the equality operator.
 * \return true if message arrays are equal in size and content, otherwise false.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__msg__ShotCommand__Sequence__are_equal(const gateball_msgs__msg__ShotCommand__Sequence * lhs, const gateball_msgs__msg__ShotCommand__Sequence * rhs);

/// Copy an array of msg/ShotCommand messages.
/**
 * This functions performs a deep copy, as opposed to the shallow copy that
 * plain assignment yields.
 *
 * \param[in] input The source array pointer.
 * \param[out] output The target array pointer, which must
 *   have been initialized before calling this function.
 * \return true if successful, or false if either pointer
 *   is null or memory allocation fails.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__msg__ShotCommand__Sequence__copy(
  const gateball_msgs__msg__ShotCommand__Sequence * input,
  gateball_msgs__msg__ShotCommand__Sequence * output);

#ifdef __cplusplus
}
#endif

#endif  // GATEBALL_MSGS__MSG__DETAIL__SHOT_COMMAND__FUNCTIONS_H_
