#[cfg(feature = "serde")]
use serde::{Deserialize, Serialize};



#[link(name = "od_msg__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_message_type_support_handle__od_msg__srv__SrvDepthPosition_Request() -> *const std::ffi::c_void;
}

#[link(name = "od_msg__rosidl_generator_c")]
extern "C" {
    fn od_msg__srv__SrvDepthPosition_Request__init(msg: *mut SrvDepthPosition_Request) -> bool;
    fn od_msg__srv__SrvDepthPosition_Request__Sequence__init(seq: *mut rosidl_runtime_rs::Sequence<SrvDepthPosition_Request>, size: usize) -> bool;
    fn od_msg__srv__SrvDepthPosition_Request__Sequence__fini(seq: *mut rosidl_runtime_rs::Sequence<SrvDepthPosition_Request>);
    fn od_msg__srv__SrvDepthPosition_Request__Sequence__copy(in_seq: &rosidl_runtime_rs::Sequence<SrvDepthPosition_Request>, out_seq: *mut rosidl_runtime_rs::Sequence<SrvDepthPosition_Request>) -> bool;
}

// Corresponds to od_msg__srv__SrvDepthPosition_Request
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]


// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[repr(C)]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct SrvDepthPosition_Request {

    // This member is not documented.
    #[allow(missing_docs)]
    pub target: rosidl_runtime_rs::String,

}



impl Default for SrvDepthPosition_Request {
  fn default() -> Self {
    unsafe {
      let mut msg = std::mem::zeroed();
      if !od_msg__srv__SrvDepthPosition_Request__init(&mut msg as *mut _) {
        panic!("Call to od_msg__srv__SrvDepthPosition_Request__init() failed");
      }
      msg
    }
  }
}

impl rosidl_runtime_rs::SequenceAlloc for SrvDepthPosition_Request {
  fn sequence_init(seq: &mut rosidl_runtime_rs::Sequence<Self>, size: usize) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { od_msg__srv__SrvDepthPosition_Request__Sequence__init(seq as *mut _, size) }
  }
  fn sequence_fini(seq: &mut rosidl_runtime_rs::Sequence<Self>) {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { od_msg__srv__SrvDepthPosition_Request__Sequence__fini(seq as *mut _) }
  }
  fn sequence_copy(in_seq: &rosidl_runtime_rs::Sequence<Self>, out_seq: &mut rosidl_runtime_rs::Sequence<Self>) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { od_msg__srv__SrvDepthPosition_Request__Sequence__copy(in_seq, out_seq as *mut _) }
  }
}

impl rosidl_runtime_rs::Message for SrvDepthPosition_Request {
  type RmwMsg = Self;
  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> { msg_cow }
  fn from_rmw_message(msg: Self::RmwMsg) -> Self { msg }
}

impl rosidl_runtime_rs::RmwMessage for SrvDepthPosition_Request where Self: Sized {
  const TYPE_NAME: &'static str = "od_msg/srv/SrvDepthPosition_Request";
  fn get_type_support() -> *const std::ffi::c_void {
    // SAFETY: No preconditions for this function.
    unsafe { rosidl_typesupport_c__get_message_type_support_handle__od_msg__srv__SrvDepthPosition_Request() }
  }
}


#[link(name = "od_msg__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_message_type_support_handle__od_msg__srv__SrvDepthPosition_Response() -> *const std::ffi::c_void;
}

#[link(name = "od_msg__rosidl_generator_c")]
extern "C" {
    fn od_msg__srv__SrvDepthPosition_Response__init(msg: *mut SrvDepthPosition_Response) -> bool;
    fn od_msg__srv__SrvDepthPosition_Response__Sequence__init(seq: *mut rosidl_runtime_rs::Sequence<SrvDepthPosition_Response>, size: usize) -> bool;
    fn od_msg__srv__SrvDepthPosition_Response__Sequence__fini(seq: *mut rosidl_runtime_rs::Sequence<SrvDepthPosition_Response>);
    fn od_msg__srv__SrvDepthPosition_Response__Sequence__copy(in_seq: &rosidl_runtime_rs::Sequence<SrvDepthPosition_Response>, out_seq: *mut rosidl_runtime_rs::Sequence<SrvDepthPosition_Response>) -> bool;
}

// Corresponds to od_msg__srv__SrvDepthPosition_Response
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]


// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[repr(C)]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct SrvDepthPosition_Response {

    // This member is not documented.
    #[allow(missing_docs)]
    pub depth_position: rosidl_runtime_rs::Sequence<f64>,

}



impl Default for SrvDepthPosition_Response {
  fn default() -> Self {
    unsafe {
      let mut msg = std::mem::zeroed();
      if !od_msg__srv__SrvDepthPosition_Response__init(&mut msg as *mut _) {
        panic!("Call to od_msg__srv__SrvDepthPosition_Response__init() failed");
      }
      msg
    }
  }
}

impl rosidl_runtime_rs::SequenceAlloc for SrvDepthPosition_Response {
  fn sequence_init(seq: &mut rosidl_runtime_rs::Sequence<Self>, size: usize) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { od_msg__srv__SrvDepthPosition_Response__Sequence__init(seq as *mut _, size) }
  }
  fn sequence_fini(seq: &mut rosidl_runtime_rs::Sequence<Self>) {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { od_msg__srv__SrvDepthPosition_Response__Sequence__fini(seq as *mut _) }
  }
  fn sequence_copy(in_seq: &rosidl_runtime_rs::Sequence<Self>, out_seq: &mut rosidl_runtime_rs::Sequence<Self>) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { od_msg__srv__SrvDepthPosition_Response__Sequence__copy(in_seq, out_seq as *mut _) }
  }
}

impl rosidl_runtime_rs::Message for SrvDepthPosition_Response {
  type RmwMsg = Self;
  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> { msg_cow }
  fn from_rmw_message(msg: Self::RmwMsg) -> Self { msg }
}

impl rosidl_runtime_rs::RmwMessage for SrvDepthPosition_Response where Self: Sized {
  const TYPE_NAME: &'static str = "od_msg/srv/SrvDepthPosition_Response";
  fn get_type_support() -> *const std::ffi::c_void {
    // SAFETY: No preconditions for this function.
    unsafe { rosidl_typesupport_c__get_message_type_support_handle__od_msg__srv__SrvDepthPosition_Response() }
  }
}






#[link(name = "od_msg__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_service_type_support_handle__od_msg__srv__SrvDepthPosition() -> *const std::ffi::c_void;
}

// Corresponds to od_msg__srv__SrvDepthPosition
#[allow(missing_docs, non_camel_case_types)]
pub struct SrvDepthPosition;

impl rosidl_runtime_rs::Service for SrvDepthPosition {
    type Request = SrvDepthPosition_Request;
    type Response = SrvDepthPosition_Response;

    fn get_type_support() -> *const std::ffi::c_void {
        // SAFETY: No preconditions for this function.
        unsafe { rosidl_typesupport_c__get_service_type_support_handle__od_msg__srv__SrvDepthPosition() }
    }
}


