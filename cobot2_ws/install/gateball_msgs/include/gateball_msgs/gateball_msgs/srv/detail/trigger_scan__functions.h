// generated from rosidl_generator_c/resource/idl__functions.h.em
// with input from gateball_msgs:srv/TriggerScan.idl
// generated code does not contain a copyright notice

// IWYU pragma: private, include "gateball_msgs/srv/trigger_scan.h"


#ifndef GATEBALL_MSGS__SRV__DETAIL__TRIGGER_SCAN__FUNCTIONS_H_
#define GATEBALL_MSGS__SRV__DETAIL__TRIGGER_SCAN__FUNCTIONS_H_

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

#include "gateball_msgs/srv/detail/trigger_scan__struct.h"

/// Retrieve pointer to the hash of the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_type_hash_t *
gateball_msgs__srv__TriggerScan__get_type_hash(
  const rosidl_service_type_support_t * type_support);

/// Retrieve pointer to the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeDescription *
gateball_msgs__srv__TriggerScan__get_type_description(
  const rosidl_service_type_support_t * type_support);

/// Retrieve pointer to the single raw source text that defined this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeSource *
gateball_msgs__srv__TriggerScan__get_individual_type_description_source(
  const rosidl_service_type_support_t * type_support);

/// Retrieve pointer to the recursive raw sources that defined the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeSource__Sequence *
gateball_msgs__srv__TriggerScan__get_type_description_sources(
  const rosidl_service_type_support_t * type_support);

/// Initialize srv/TriggerScan message.
/**
 * If the init function is called twice for the same message without
 * calling fini inbetween previously allocated memory will be leaked.
 * \param[in,out] msg The previously allocated message pointer.
 * Fields without a default value will not be initialized by this function.
 * You might want to call memset(msg, 0, sizeof(
 * gateball_msgs__srv__TriggerScan_Request
 * )) before or use
 * gateball_msgs__srv__TriggerScan_Request__create()
 * to allocate and initialize the message.
 * \return true if initialization was successful, otherwise false
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__srv__TriggerScan_Request__init(gateball_msgs__srv__TriggerScan_Request * msg);

/// Finalize srv/TriggerScan message.
/**
 * \param[in,out] msg The allocated message pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__srv__TriggerScan_Request__fini(gateball_msgs__srv__TriggerScan_Request * msg);

/// Create srv/TriggerScan message.
/**
 * It allocates the memory for the message, sets the memory to zero, and
 * calls
 * gateball_msgs__srv__TriggerScan_Request__init().
 * \return The pointer to the initialized message if successful,
 * otherwise NULL
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
gateball_msgs__srv__TriggerScan_Request *
gateball_msgs__srv__TriggerScan_Request__create(void);

/// Destroy srv/TriggerScan message.
/**
 * It calls
 * gateball_msgs__srv__TriggerScan_Request__fini()
 * and frees the memory of the message.
 * \param[in,out] msg The allocated message pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__srv__TriggerScan_Request__destroy(gateball_msgs__srv__TriggerScan_Request * msg);

/// Check for srv/TriggerScan message equality.
/**
 * \param[in] lhs The message on the left hand size of the equality operator.
 * \param[in] rhs The message on the right hand size of the equality operator.
 * \return true if messages are equal, otherwise false.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__srv__TriggerScan_Request__are_equal(const gateball_msgs__srv__TriggerScan_Request * lhs, const gateball_msgs__srv__TriggerScan_Request * rhs);

/// Copy a srv/TriggerScan message.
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
gateball_msgs__srv__TriggerScan_Request__copy(
  const gateball_msgs__srv__TriggerScan_Request * input,
  gateball_msgs__srv__TriggerScan_Request * output);

/// Retrieve pointer to the hash of the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_type_hash_t *
gateball_msgs__srv__TriggerScan_Request__get_type_hash(
  const rosidl_message_type_support_t * type_support);

/// Retrieve pointer to the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeDescription *
gateball_msgs__srv__TriggerScan_Request__get_type_description(
  const rosidl_message_type_support_t * type_support);

/// Retrieve pointer to the single raw source text that defined this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeSource *
gateball_msgs__srv__TriggerScan_Request__get_individual_type_description_source(
  const rosidl_message_type_support_t * type_support);

/// Retrieve pointer to the recursive raw sources that defined the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeSource__Sequence *
gateball_msgs__srv__TriggerScan_Request__get_type_description_sources(
  const rosidl_message_type_support_t * type_support);

/// Initialize array of srv/TriggerScan messages.
/**
 * It allocates the memory for the number of elements and calls
 * gateball_msgs__srv__TriggerScan_Request__init()
 * for each element of the array.
 * \param[in,out] array The allocated array pointer.
 * \param[in] size The size / capacity of the array.
 * \return true if initialization was successful, otherwise false
 * If the array pointer is valid and the size is zero it is guaranteed
 # to return true.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__srv__TriggerScan_Request__Sequence__init(gateball_msgs__srv__TriggerScan_Request__Sequence * array, size_t size);

/// Finalize array of srv/TriggerScan messages.
/**
 * It calls
 * gateball_msgs__srv__TriggerScan_Request__fini()
 * for each element of the array and frees the memory for the number of
 * elements.
 * \param[in,out] array The initialized array pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__srv__TriggerScan_Request__Sequence__fini(gateball_msgs__srv__TriggerScan_Request__Sequence * array);

/// Create array of srv/TriggerScan messages.
/**
 * It allocates the memory for the array and calls
 * gateball_msgs__srv__TriggerScan_Request__Sequence__init().
 * \param[in] size The size / capacity of the array.
 * \return The pointer to the initialized array if successful, otherwise NULL
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
gateball_msgs__srv__TriggerScan_Request__Sequence *
gateball_msgs__srv__TriggerScan_Request__Sequence__create(size_t size);

/// Destroy array of srv/TriggerScan messages.
/**
 * It calls
 * gateball_msgs__srv__TriggerScan_Request__Sequence__fini()
 * on the array,
 * and frees the memory of the array.
 * \param[in,out] array The initialized array pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__srv__TriggerScan_Request__Sequence__destroy(gateball_msgs__srv__TriggerScan_Request__Sequence * array);

/// Check for srv/TriggerScan message array equality.
/**
 * \param[in] lhs The message array on the left hand size of the equality operator.
 * \param[in] rhs The message array on the right hand size of the equality operator.
 * \return true if message arrays are equal in size and content, otherwise false.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__srv__TriggerScan_Request__Sequence__are_equal(const gateball_msgs__srv__TriggerScan_Request__Sequence * lhs, const gateball_msgs__srv__TriggerScan_Request__Sequence * rhs);

/// Copy an array of srv/TriggerScan messages.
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
gateball_msgs__srv__TriggerScan_Request__Sequence__copy(
  const gateball_msgs__srv__TriggerScan_Request__Sequence * input,
  gateball_msgs__srv__TriggerScan_Request__Sequence * output);

/// Initialize srv/TriggerScan message.
/**
 * If the init function is called twice for the same message without
 * calling fini inbetween previously allocated memory will be leaked.
 * \param[in,out] msg The previously allocated message pointer.
 * Fields without a default value will not be initialized by this function.
 * You might want to call memset(msg, 0, sizeof(
 * gateball_msgs__srv__TriggerScan_Response
 * )) before or use
 * gateball_msgs__srv__TriggerScan_Response__create()
 * to allocate and initialize the message.
 * \return true if initialization was successful, otherwise false
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__srv__TriggerScan_Response__init(gateball_msgs__srv__TriggerScan_Response * msg);

/// Finalize srv/TriggerScan message.
/**
 * \param[in,out] msg The allocated message pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__srv__TriggerScan_Response__fini(gateball_msgs__srv__TriggerScan_Response * msg);

/// Create srv/TriggerScan message.
/**
 * It allocates the memory for the message, sets the memory to zero, and
 * calls
 * gateball_msgs__srv__TriggerScan_Response__init().
 * \return The pointer to the initialized message if successful,
 * otherwise NULL
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
gateball_msgs__srv__TriggerScan_Response *
gateball_msgs__srv__TriggerScan_Response__create(void);

/// Destroy srv/TriggerScan message.
/**
 * It calls
 * gateball_msgs__srv__TriggerScan_Response__fini()
 * and frees the memory of the message.
 * \param[in,out] msg The allocated message pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__srv__TriggerScan_Response__destroy(gateball_msgs__srv__TriggerScan_Response * msg);

/// Check for srv/TriggerScan message equality.
/**
 * \param[in] lhs The message on the left hand size of the equality operator.
 * \param[in] rhs The message on the right hand size of the equality operator.
 * \return true if messages are equal, otherwise false.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__srv__TriggerScan_Response__are_equal(const gateball_msgs__srv__TriggerScan_Response * lhs, const gateball_msgs__srv__TriggerScan_Response * rhs);

/// Copy a srv/TriggerScan message.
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
gateball_msgs__srv__TriggerScan_Response__copy(
  const gateball_msgs__srv__TriggerScan_Response * input,
  gateball_msgs__srv__TriggerScan_Response * output);

/// Retrieve pointer to the hash of the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_type_hash_t *
gateball_msgs__srv__TriggerScan_Response__get_type_hash(
  const rosidl_message_type_support_t * type_support);

/// Retrieve pointer to the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeDescription *
gateball_msgs__srv__TriggerScan_Response__get_type_description(
  const rosidl_message_type_support_t * type_support);

/// Retrieve pointer to the single raw source text that defined this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeSource *
gateball_msgs__srv__TriggerScan_Response__get_individual_type_description_source(
  const rosidl_message_type_support_t * type_support);

/// Retrieve pointer to the recursive raw sources that defined the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeSource__Sequence *
gateball_msgs__srv__TriggerScan_Response__get_type_description_sources(
  const rosidl_message_type_support_t * type_support);

/// Initialize array of srv/TriggerScan messages.
/**
 * It allocates the memory for the number of elements and calls
 * gateball_msgs__srv__TriggerScan_Response__init()
 * for each element of the array.
 * \param[in,out] array The allocated array pointer.
 * \param[in] size The size / capacity of the array.
 * \return true if initialization was successful, otherwise false
 * If the array pointer is valid and the size is zero it is guaranteed
 # to return true.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__srv__TriggerScan_Response__Sequence__init(gateball_msgs__srv__TriggerScan_Response__Sequence * array, size_t size);

/// Finalize array of srv/TriggerScan messages.
/**
 * It calls
 * gateball_msgs__srv__TriggerScan_Response__fini()
 * for each element of the array and frees the memory for the number of
 * elements.
 * \param[in,out] array The initialized array pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__srv__TriggerScan_Response__Sequence__fini(gateball_msgs__srv__TriggerScan_Response__Sequence * array);

/// Create array of srv/TriggerScan messages.
/**
 * It allocates the memory for the array and calls
 * gateball_msgs__srv__TriggerScan_Response__Sequence__init().
 * \param[in] size The size / capacity of the array.
 * \return The pointer to the initialized array if successful, otherwise NULL
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
gateball_msgs__srv__TriggerScan_Response__Sequence *
gateball_msgs__srv__TriggerScan_Response__Sequence__create(size_t size);

/// Destroy array of srv/TriggerScan messages.
/**
 * It calls
 * gateball_msgs__srv__TriggerScan_Response__Sequence__fini()
 * on the array,
 * and frees the memory of the array.
 * \param[in,out] array The initialized array pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__srv__TriggerScan_Response__Sequence__destroy(gateball_msgs__srv__TriggerScan_Response__Sequence * array);

/// Check for srv/TriggerScan message array equality.
/**
 * \param[in] lhs The message array on the left hand size of the equality operator.
 * \param[in] rhs The message array on the right hand size of the equality operator.
 * \return true if message arrays are equal in size and content, otherwise false.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__srv__TriggerScan_Response__Sequence__are_equal(const gateball_msgs__srv__TriggerScan_Response__Sequence * lhs, const gateball_msgs__srv__TriggerScan_Response__Sequence * rhs);

/// Copy an array of srv/TriggerScan messages.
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
gateball_msgs__srv__TriggerScan_Response__Sequence__copy(
  const gateball_msgs__srv__TriggerScan_Response__Sequence * input,
  gateball_msgs__srv__TriggerScan_Response__Sequence * output);

/// Initialize srv/TriggerScan message.
/**
 * If the init function is called twice for the same message without
 * calling fini inbetween previously allocated memory will be leaked.
 * \param[in,out] msg The previously allocated message pointer.
 * Fields without a default value will not be initialized by this function.
 * You might want to call memset(msg, 0, sizeof(
 * gateball_msgs__srv__TriggerScan_Event
 * )) before or use
 * gateball_msgs__srv__TriggerScan_Event__create()
 * to allocate and initialize the message.
 * \return true if initialization was successful, otherwise false
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__srv__TriggerScan_Event__init(gateball_msgs__srv__TriggerScan_Event * msg);

/// Finalize srv/TriggerScan message.
/**
 * \param[in,out] msg The allocated message pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__srv__TriggerScan_Event__fini(gateball_msgs__srv__TriggerScan_Event * msg);

/// Create srv/TriggerScan message.
/**
 * It allocates the memory for the message, sets the memory to zero, and
 * calls
 * gateball_msgs__srv__TriggerScan_Event__init().
 * \return The pointer to the initialized message if successful,
 * otherwise NULL
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
gateball_msgs__srv__TriggerScan_Event *
gateball_msgs__srv__TriggerScan_Event__create(void);

/// Destroy srv/TriggerScan message.
/**
 * It calls
 * gateball_msgs__srv__TriggerScan_Event__fini()
 * and frees the memory of the message.
 * \param[in,out] msg The allocated message pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__srv__TriggerScan_Event__destroy(gateball_msgs__srv__TriggerScan_Event * msg);

/// Check for srv/TriggerScan message equality.
/**
 * \param[in] lhs The message on the left hand size of the equality operator.
 * \param[in] rhs The message on the right hand size of the equality operator.
 * \return true if messages are equal, otherwise false.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__srv__TriggerScan_Event__are_equal(const gateball_msgs__srv__TriggerScan_Event * lhs, const gateball_msgs__srv__TriggerScan_Event * rhs);

/// Copy a srv/TriggerScan message.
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
gateball_msgs__srv__TriggerScan_Event__copy(
  const gateball_msgs__srv__TriggerScan_Event * input,
  gateball_msgs__srv__TriggerScan_Event * output);

/// Retrieve pointer to the hash of the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_type_hash_t *
gateball_msgs__srv__TriggerScan_Event__get_type_hash(
  const rosidl_message_type_support_t * type_support);

/// Retrieve pointer to the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeDescription *
gateball_msgs__srv__TriggerScan_Event__get_type_description(
  const rosidl_message_type_support_t * type_support);

/// Retrieve pointer to the single raw source text that defined this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeSource *
gateball_msgs__srv__TriggerScan_Event__get_individual_type_description_source(
  const rosidl_message_type_support_t * type_support);

/// Retrieve pointer to the recursive raw sources that defined the description of this type.
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
const rosidl_runtime_c__type_description__TypeSource__Sequence *
gateball_msgs__srv__TriggerScan_Event__get_type_description_sources(
  const rosidl_message_type_support_t * type_support);

/// Initialize array of srv/TriggerScan messages.
/**
 * It allocates the memory for the number of elements and calls
 * gateball_msgs__srv__TriggerScan_Event__init()
 * for each element of the array.
 * \param[in,out] array The allocated array pointer.
 * \param[in] size The size / capacity of the array.
 * \return true if initialization was successful, otherwise false
 * If the array pointer is valid and the size is zero it is guaranteed
 # to return true.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__srv__TriggerScan_Event__Sequence__init(gateball_msgs__srv__TriggerScan_Event__Sequence * array, size_t size);

/// Finalize array of srv/TriggerScan messages.
/**
 * It calls
 * gateball_msgs__srv__TriggerScan_Event__fini()
 * for each element of the array and frees the memory for the number of
 * elements.
 * \param[in,out] array The initialized array pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__srv__TriggerScan_Event__Sequence__fini(gateball_msgs__srv__TriggerScan_Event__Sequence * array);

/// Create array of srv/TriggerScan messages.
/**
 * It allocates the memory for the array and calls
 * gateball_msgs__srv__TriggerScan_Event__Sequence__init().
 * \param[in] size The size / capacity of the array.
 * \return The pointer to the initialized array if successful, otherwise NULL
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
gateball_msgs__srv__TriggerScan_Event__Sequence *
gateball_msgs__srv__TriggerScan_Event__Sequence__create(size_t size);

/// Destroy array of srv/TriggerScan messages.
/**
 * It calls
 * gateball_msgs__srv__TriggerScan_Event__Sequence__fini()
 * on the array,
 * and frees the memory of the array.
 * \param[in,out] array The initialized array pointer.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
void
gateball_msgs__srv__TriggerScan_Event__Sequence__destroy(gateball_msgs__srv__TriggerScan_Event__Sequence * array);

/// Check for srv/TriggerScan message array equality.
/**
 * \param[in] lhs The message array on the left hand size of the equality operator.
 * \param[in] rhs The message array on the right hand size of the equality operator.
 * \return true if message arrays are equal in size and content, otherwise false.
 */
ROSIDL_GENERATOR_C_PUBLIC_gateball_msgs
bool
gateball_msgs__srv__TriggerScan_Event__Sequence__are_equal(const gateball_msgs__srv__TriggerScan_Event__Sequence * lhs, const gateball_msgs__srv__TriggerScan_Event__Sequence * rhs);

/// Copy an array of srv/TriggerScan messages.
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
gateball_msgs__srv__TriggerScan_Event__Sequence__copy(
  const gateball_msgs__srv__TriggerScan_Event__Sequence * input,
  gateball_msgs__srv__TriggerScan_Event__Sequence * output);
#ifdef __cplusplus
}
#endif

#endif  // GATEBALL_MSGS__SRV__DETAIL__TRIGGER_SCAN__FUNCTIONS_H_
