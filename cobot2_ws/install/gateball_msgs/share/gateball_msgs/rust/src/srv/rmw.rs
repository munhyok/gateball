#[cfg(feature = "serde")]
use serde::{Deserialize, Serialize};



#[link(name = "gateball_msgs__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__srv__TriggerScan_Request() -> *const std::ffi::c_void;
}

#[link(name = "gateball_msgs__rosidl_generator_c")]
extern "C" {
    fn gateball_msgs__srv__TriggerScan_Request__init(msg: *mut TriggerScan_Request) -> bool;
    fn gateball_msgs__srv__TriggerScan_Request__Sequence__init(seq: *mut rosidl_runtime_rs::Sequence<TriggerScan_Request>, size: usize) -> bool;
    fn gateball_msgs__srv__TriggerScan_Request__Sequence__fini(seq: *mut rosidl_runtime_rs::Sequence<TriggerScan_Request>);
    fn gateball_msgs__srv__TriggerScan_Request__Sequence__copy(in_seq: &rosidl_runtime_rs::Sequence<TriggerScan_Request>, out_seq: *mut rosidl_runtime_rs::Sequence<TriggerScan_Request>) -> bool;
}

// Corresponds to gateball_msgs__srv__TriggerScan_Request
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]


// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[repr(C)]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct TriggerScan_Request {

    // This member is not documented.
    #[allow(missing_docs)]
    pub game_id: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub scan_trigger: rosidl_runtime_rs::String,

}



impl Default for TriggerScan_Request {
  fn default() -> Self {
    unsafe {
      let mut msg = std::mem::zeroed();
      if !gateball_msgs__srv__TriggerScan_Request__init(&mut msg as *mut _) {
        panic!("Call to gateball_msgs__srv__TriggerScan_Request__init() failed");
      }
      msg
    }
  }
}

impl rosidl_runtime_rs::SequenceAlloc for TriggerScan_Request {
  fn sequence_init(seq: &mut rosidl_runtime_rs::Sequence<Self>, size: usize) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__srv__TriggerScan_Request__Sequence__init(seq as *mut _, size) }
  }
  fn sequence_fini(seq: &mut rosidl_runtime_rs::Sequence<Self>) {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__srv__TriggerScan_Request__Sequence__fini(seq as *mut _) }
  }
  fn sequence_copy(in_seq: &rosidl_runtime_rs::Sequence<Self>, out_seq: &mut rosidl_runtime_rs::Sequence<Self>) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__srv__TriggerScan_Request__Sequence__copy(in_seq, out_seq as *mut _) }
  }
}

impl rosidl_runtime_rs::Message for TriggerScan_Request {
  type RmwMsg = Self;
  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> { msg_cow }
  fn from_rmw_message(msg: Self::RmwMsg) -> Self { msg }
}

impl rosidl_runtime_rs::RmwMessage for TriggerScan_Request where Self: Sized {
  const TYPE_NAME: &'static str = "gateball_msgs/srv/TriggerScan_Request";
  fn get_type_support() -> *const std::ffi::c_void {
    // SAFETY: No preconditions for this function.
    unsafe { rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__srv__TriggerScan_Request() }
  }
}


#[link(name = "gateball_msgs__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__srv__TriggerScan_Response() -> *const std::ffi::c_void;
}

#[link(name = "gateball_msgs__rosidl_generator_c")]
extern "C" {
    fn gateball_msgs__srv__TriggerScan_Response__init(msg: *mut TriggerScan_Response) -> bool;
    fn gateball_msgs__srv__TriggerScan_Response__Sequence__init(seq: *mut rosidl_runtime_rs::Sequence<TriggerScan_Response>, size: usize) -> bool;
    fn gateball_msgs__srv__TriggerScan_Response__Sequence__fini(seq: *mut rosidl_runtime_rs::Sequence<TriggerScan_Response>);
    fn gateball_msgs__srv__TriggerScan_Response__Sequence__copy(in_seq: &rosidl_runtime_rs::Sequence<TriggerScan_Response>, out_seq: *mut rosidl_runtime_rs::Sequence<TriggerScan_Response>) -> bool;
}

// Corresponds to gateball_msgs__srv__TriggerScan_Response
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]


// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[repr(C)]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct TriggerScan_Response {

    // This member is not documented.
    #[allow(missing_docs)]
    pub success: bool,


    // This member is not documented.
    #[allow(missing_docs)]
    pub scan_id: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub message: rosidl_runtime_rs::String,

}



impl Default for TriggerScan_Response {
  fn default() -> Self {
    unsafe {
      let mut msg = std::mem::zeroed();
      if !gateball_msgs__srv__TriggerScan_Response__init(&mut msg as *mut _) {
        panic!("Call to gateball_msgs__srv__TriggerScan_Response__init() failed");
      }
      msg
    }
  }
}

impl rosidl_runtime_rs::SequenceAlloc for TriggerScan_Response {
  fn sequence_init(seq: &mut rosidl_runtime_rs::Sequence<Self>, size: usize) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__srv__TriggerScan_Response__Sequence__init(seq as *mut _, size) }
  }
  fn sequence_fini(seq: &mut rosidl_runtime_rs::Sequence<Self>) {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__srv__TriggerScan_Response__Sequence__fini(seq as *mut _) }
  }
  fn sequence_copy(in_seq: &rosidl_runtime_rs::Sequence<Self>, out_seq: &mut rosidl_runtime_rs::Sequence<Self>) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__srv__TriggerScan_Response__Sequence__copy(in_seq, out_seq as *mut _) }
  }
}

impl rosidl_runtime_rs::Message for TriggerScan_Response {
  type RmwMsg = Self;
  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> { msg_cow }
  fn from_rmw_message(msg: Self::RmwMsg) -> Self { msg }
}

impl rosidl_runtime_rs::RmwMessage for TriggerScan_Response where Self: Sized {
  const TYPE_NAME: &'static str = "gateball_msgs/srv/TriggerScan_Response";
  fn get_type_support() -> *const std::ffi::c_void {
    // SAFETY: No preconditions for this function.
    unsafe { rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__srv__TriggerScan_Response() }
  }
}


#[link(name = "gateball_msgs__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__srv__AskAgent_Request() -> *const std::ffi::c_void;
}

#[link(name = "gateball_msgs__rosidl_generator_c")]
extern "C" {
    fn gateball_msgs__srv__AskAgent_Request__init(msg: *mut AskAgent_Request) -> bool;
    fn gateball_msgs__srv__AskAgent_Request__Sequence__init(seq: *mut rosidl_runtime_rs::Sequence<AskAgent_Request>, size: usize) -> bool;
    fn gateball_msgs__srv__AskAgent_Request__Sequence__fini(seq: *mut rosidl_runtime_rs::Sequence<AskAgent_Request>);
    fn gateball_msgs__srv__AskAgent_Request__Sequence__copy(in_seq: &rosidl_runtime_rs::Sequence<AskAgent_Request>, out_seq: *mut rosidl_runtime_rs::Sequence<AskAgent_Request>) -> bool;
}

// Corresponds to gateball_msgs__srv__AskAgent_Request
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]


// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[repr(C)]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct AskAgent_Request {

    // This member is not documented.
    #[allow(missing_docs)]
    pub user_text: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub game_id: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub source: rosidl_runtime_rs::String,

}



impl Default for AskAgent_Request {
  fn default() -> Self {
    unsafe {
      let mut msg = std::mem::zeroed();
      if !gateball_msgs__srv__AskAgent_Request__init(&mut msg as *mut _) {
        panic!("Call to gateball_msgs__srv__AskAgent_Request__init() failed");
      }
      msg
    }
  }
}

impl rosidl_runtime_rs::SequenceAlloc for AskAgent_Request {
  fn sequence_init(seq: &mut rosidl_runtime_rs::Sequence<Self>, size: usize) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__srv__AskAgent_Request__Sequence__init(seq as *mut _, size) }
  }
  fn sequence_fini(seq: &mut rosidl_runtime_rs::Sequence<Self>) {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__srv__AskAgent_Request__Sequence__fini(seq as *mut _) }
  }
  fn sequence_copy(in_seq: &rosidl_runtime_rs::Sequence<Self>, out_seq: &mut rosidl_runtime_rs::Sequence<Self>) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__srv__AskAgent_Request__Sequence__copy(in_seq, out_seq as *mut _) }
  }
}

impl rosidl_runtime_rs::Message for AskAgent_Request {
  type RmwMsg = Self;
  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> { msg_cow }
  fn from_rmw_message(msg: Self::RmwMsg) -> Self { msg }
}

impl rosidl_runtime_rs::RmwMessage for AskAgent_Request where Self: Sized {
  const TYPE_NAME: &'static str = "gateball_msgs/srv/AskAgent_Request";
  fn get_type_support() -> *const std::ffi::c_void {
    // SAFETY: No preconditions for this function.
    unsafe { rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__srv__AskAgent_Request() }
  }
}


#[link(name = "gateball_msgs__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__srv__AskAgent_Response() -> *const std::ffi::c_void;
}

#[link(name = "gateball_msgs__rosidl_generator_c")]
extern "C" {
    fn gateball_msgs__srv__AskAgent_Response__init(msg: *mut AskAgent_Response) -> bool;
    fn gateball_msgs__srv__AskAgent_Response__Sequence__init(seq: *mut rosidl_runtime_rs::Sequence<AskAgent_Response>, size: usize) -> bool;
    fn gateball_msgs__srv__AskAgent_Response__Sequence__fini(seq: *mut rosidl_runtime_rs::Sequence<AskAgent_Response>);
    fn gateball_msgs__srv__AskAgent_Response__Sequence__copy(in_seq: &rosidl_runtime_rs::Sequence<AskAgent_Response>, out_seq: *mut rosidl_runtime_rs::Sequence<AskAgent_Response>) -> bool;
}

// Corresponds to gateball_msgs__srv__AskAgent_Response
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]


// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[repr(C)]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct AskAgent_Response {

    // This member is not documented.
    #[allow(missing_docs)]
    pub success: bool,


    // This member is not documented.
    #[allow(missing_docs)]
    pub reply_text: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub error_reason: rosidl_runtime_rs::String,

}



impl Default for AskAgent_Response {
  fn default() -> Self {
    unsafe {
      let mut msg = std::mem::zeroed();
      if !gateball_msgs__srv__AskAgent_Response__init(&mut msg as *mut _) {
        panic!("Call to gateball_msgs__srv__AskAgent_Response__init() failed");
      }
      msg
    }
  }
}

impl rosidl_runtime_rs::SequenceAlloc for AskAgent_Response {
  fn sequence_init(seq: &mut rosidl_runtime_rs::Sequence<Self>, size: usize) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__srv__AskAgent_Response__Sequence__init(seq as *mut _, size) }
  }
  fn sequence_fini(seq: &mut rosidl_runtime_rs::Sequence<Self>) {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__srv__AskAgent_Response__Sequence__fini(seq as *mut _) }
  }
  fn sequence_copy(in_seq: &rosidl_runtime_rs::Sequence<Self>, out_seq: &mut rosidl_runtime_rs::Sequence<Self>) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__srv__AskAgent_Response__Sequence__copy(in_seq, out_seq as *mut _) }
  }
}

impl rosidl_runtime_rs::Message for AskAgent_Response {
  type RmwMsg = Self;
  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> { msg_cow }
  fn from_rmw_message(msg: Self::RmwMsg) -> Self { msg }
}

impl rosidl_runtime_rs::RmwMessage for AskAgent_Response where Self: Sized {
  const TYPE_NAME: &'static str = "gateball_msgs/srv/AskAgent_Response";
  fn get_type_support() -> *const std::ffi::c_void {
    // SAFETY: No preconditions for this function.
    unsafe { rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__srv__AskAgent_Response() }
  }
}






#[link(name = "gateball_msgs__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_service_type_support_handle__gateball_msgs__srv__TriggerScan() -> *const std::ffi::c_void;
}

// Corresponds to gateball_msgs__srv__TriggerScan
#[allow(missing_docs, non_camel_case_types)]
pub struct TriggerScan;

impl rosidl_runtime_rs::Service for TriggerScan {
    type Request = TriggerScan_Request;
    type Response = TriggerScan_Response;

    fn get_type_support() -> *const std::ffi::c_void {
        // SAFETY: No preconditions for this function.
        unsafe { rosidl_typesupport_c__get_service_type_support_handle__gateball_msgs__srv__TriggerScan() }
    }
}




#[link(name = "gateball_msgs__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_service_type_support_handle__gateball_msgs__srv__AskAgent() -> *const std::ffi::c_void;
}

// Corresponds to gateball_msgs__srv__AskAgent
#[allow(missing_docs, non_camel_case_types)]
pub struct AskAgent;

impl rosidl_runtime_rs::Service for AskAgent {
    type Request = AskAgent_Request;
    type Response = AskAgent_Response;

    fn get_type_support() -> *const std::ffi::c_void {
        // SAFETY: No preconditions for this function.
        unsafe { rosidl_typesupport_c__get_service_type_support_handle__gateball_msgs__srv__AskAgent() }
    }
}


