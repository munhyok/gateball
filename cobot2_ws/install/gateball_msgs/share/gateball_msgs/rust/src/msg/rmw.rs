#[cfg(feature = "serde")]
use serde::{Deserialize, Serialize};


#[link(name = "gateball_msgs__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__msg__FieldScan() -> *const std::ffi::c_void;
}

#[link(name = "gateball_msgs__rosidl_generator_c")]
extern "C" {
    fn gateball_msgs__msg__FieldScan__init(msg: *mut FieldScan) -> bool;
    fn gateball_msgs__msg__FieldScan__Sequence__init(seq: *mut rosidl_runtime_rs::Sequence<FieldScan>, size: usize) -> bool;
    fn gateball_msgs__msg__FieldScan__Sequence__fini(seq: *mut rosidl_runtime_rs::Sequence<FieldScan>);
    fn gateball_msgs__msg__FieldScan__Sequence__copy(in_seq: &rosidl_runtime_rs::Sequence<FieldScan>, out_seq: *mut rosidl_runtime_rs::Sequence<FieldScan>) -> bool;
}

// Corresponds to gateball_msgs__msg__FieldScan
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]


// This struct is not documented.
#[allow(missing_docs)]

#[repr(C)]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct FieldScan {

    // This member is not documented.
    #[allow(missing_docs)]
    pub header: std_msgs::msg::rmw::Header,


    // This member is not documented.
    #[allow(missing_docs)]
    pub game_id: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub scan_trigger: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub ball_ids: rosidl_runtime_rs::Sequence<rosidl_runtime_rs::String>,


    // This member is not documented.
    #[allow(missing_docs)]
    pub ball_colors: rosidl_runtime_rs::Sequence<rosidl_runtime_rs::String>,


    // This member is not documented.
    #[allow(missing_docs)]
    pub ball_positions: rosidl_runtime_rs::Sequence<geometry_msgs::msg::rmw::Point>,


    // This member is not documented.
    #[allow(missing_docs)]
    pub balls_in_bounds: rosidl_runtime_rs::Sequence<bool>,


    // This member is not documented.
    #[allow(missing_docs)]
    pub gate_numbers: rosidl_runtime_rs::Sequence<i32>,


    // This member is not documented.
    #[allow(missing_docs)]
    pub gate_positions: rosidl_runtime_rs::Sequence<geometry_msgs::msg::rmw::Point>,


    // This member is not documented.
    #[allow(missing_docs)]
    pub gate_angles_deg: rosidl_runtime_rs::Sequence<f64>,

}



impl Default for FieldScan {
  fn default() -> Self {
    unsafe {
      let mut msg = std::mem::zeroed();
      if !gateball_msgs__msg__FieldScan__init(&mut msg as *mut _) {
        panic!("Call to gateball_msgs__msg__FieldScan__init() failed");
      }
      msg
    }
  }
}

impl rosidl_runtime_rs::SequenceAlloc for FieldScan {
  fn sequence_init(seq: &mut rosidl_runtime_rs::Sequence<Self>, size: usize) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__msg__FieldScan__Sequence__init(seq as *mut _, size) }
  }
  fn sequence_fini(seq: &mut rosidl_runtime_rs::Sequence<Self>) {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__msg__FieldScan__Sequence__fini(seq as *mut _) }
  }
  fn sequence_copy(in_seq: &rosidl_runtime_rs::Sequence<Self>, out_seq: &mut rosidl_runtime_rs::Sequence<Self>) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__msg__FieldScan__Sequence__copy(in_seq, out_seq as *mut _) }
  }
}

impl rosidl_runtime_rs::Message for FieldScan {
  type RmwMsg = Self;
  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> { msg_cow }
  fn from_rmw_message(msg: Self::RmwMsg) -> Self { msg }
}

impl rosidl_runtime_rs::RmwMessage for FieldScan where Self: Sized {
  const TYPE_NAME: &'static str = "gateball_msgs/msg/FieldScan";
  fn get_type_support() -> *const std::ffi::c_void {
    // SAFETY: No preconditions for this function.
    unsafe { rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__msg__FieldScan() }
  }
}


#[link(name = "gateball_msgs__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__msg__GameState() -> *const std::ffi::c_void;
}

#[link(name = "gateball_msgs__rosidl_generator_c")]
extern "C" {
    fn gateball_msgs__msg__GameState__init(msg: *mut GameState) -> bool;
    fn gateball_msgs__msg__GameState__Sequence__init(seq: *mut rosidl_runtime_rs::Sequence<GameState>, size: usize) -> bool;
    fn gateball_msgs__msg__GameState__Sequence__fini(seq: *mut rosidl_runtime_rs::Sequence<GameState>);
    fn gateball_msgs__msg__GameState__Sequence__copy(in_seq: &rosidl_runtime_rs::Sequence<GameState>, out_seq: *mut rosidl_runtime_rs::Sequence<GameState>) -> bool;
}

// Corresponds to gateball_msgs__msg__GameState
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]


// This struct is not documented.
#[allow(missing_docs)]

#[repr(C)]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct GameState {

    // This member is not documented.
    #[allow(missing_docs)]
    pub game_id: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub game_mode: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub status: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub turn_number: i32,


    // This member is not documented.
    #[allow(missing_docs)]
    pub current_player_id: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub current_player_type: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub red_score: i32,


    // This member is not documented.
    #[allow(missing_docs)]
    pub white_score: i32,


    // This member is not documented.
    #[allow(missing_docs)]
    pub red_gate_progress: i32,


    // This member is not documented.
    #[allow(missing_docs)]
    pub white_gate_progress: i32,


    // This member is not documented.
    #[allow(missing_docs)]
    pub difficulty: rosidl_runtime_rs::String,

}



impl Default for GameState {
  fn default() -> Self {
    unsafe {
      let mut msg = std::mem::zeroed();
      if !gateball_msgs__msg__GameState__init(&mut msg as *mut _) {
        panic!("Call to gateball_msgs__msg__GameState__init() failed");
      }
      msg
    }
  }
}

impl rosidl_runtime_rs::SequenceAlloc for GameState {
  fn sequence_init(seq: &mut rosidl_runtime_rs::Sequence<Self>, size: usize) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__msg__GameState__Sequence__init(seq as *mut _, size) }
  }
  fn sequence_fini(seq: &mut rosidl_runtime_rs::Sequence<Self>) {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__msg__GameState__Sequence__fini(seq as *mut _) }
  }
  fn sequence_copy(in_seq: &rosidl_runtime_rs::Sequence<Self>, out_seq: &mut rosidl_runtime_rs::Sequence<Self>) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__msg__GameState__Sequence__copy(in_seq, out_seq as *mut _) }
  }
}

impl rosidl_runtime_rs::Message for GameState {
  type RmwMsg = Self;
  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> { msg_cow }
  fn from_rmw_message(msg: Self::RmwMsg) -> Self { msg }
}

impl rosidl_runtime_rs::RmwMessage for GameState where Self: Sized {
  const TYPE_NAME: &'static str = "gateball_msgs/msg/GameState";
  fn get_type_support() -> *const std::ffi::c_void {
    // SAFETY: No preconditions for this function.
    unsafe { rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__msg__GameState() }
  }
}


#[link(name = "gateball_msgs__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__msg__ShotCommand() -> *const std::ffi::c_void;
}

#[link(name = "gateball_msgs__rosidl_generator_c")]
extern "C" {
    fn gateball_msgs__msg__ShotCommand__init(msg: *mut ShotCommand) -> bool;
    fn gateball_msgs__msg__ShotCommand__Sequence__init(seq: *mut rosidl_runtime_rs::Sequence<ShotCommand>, size: usize) -> bool;
    fn gateball_msgs__msg__ShotCommand__Sequence__fini(seq: *mut rosidl_runtime_rs::Sequence<ShotCommand>);
    fn gateball_msgs__msg__ShotCommand__Sequence__copy(in_seq: &rosidl_runtime_rs::Sequence<ShotCommand>, out_seq: *mut rosidl_runtime_rs::Sequence<ShotCommand>) -> bool;
}

// Corresponds to gateball_msgs__msg__ShotCommand
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]


// This struct is not documented.
#[allow(missing_docs)]

#[repr(C)]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct ShotCommand {

    // This member is not documented.
    #[allow(missing_docs)]
    pub sender: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub player_id: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub aim_deg: f64,


    // This member is not documented.
    #[allow(missing_docs)]
    pub power_percent: f64,


    // This member is not documented.
    #[allow(missing_docs)]
    pub timestamp: f64,

}



impl Default for ShotCommand {
  fn default() -> Self {
    unsafe {
      let mut msg = std::mem::zeroed();
      if !gateball_msgs__msg__ShotCommand__init(&mut msg as *mut _) {
        panic!("Call to gateball_msgs__msg__ShotCommand__init() failed");
      }
      msg
    }
  }
}

impl rosidl_runtime_rs::SequenceAlloc for ShotCommand {
  fn sequence_init(seq: &mut rosidl_runtime_rs::Sequence<Self>, size: usize) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__msg__ShotCommand__Sequence__init(seq as *mut _, size) }
  }
  fn sequence_fini(seq: &mut rosidl_runtime_rs::Sequence<Self>) {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__msg__ShotCommand__Sequence__fini(seq as *mut _) }
  }
  fn sequence_copy(in_seq: &rosidl_runtime_rs::Sequence<Self>, out_seq: &mut rosidl_runtime_rs::Sequence<Self>) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__msg__ShotCommand__Sequence__copy(in_seq, out_seq as *mut _) }
  }
}

impl rosidl_runtime_rs::Message for ShotCommand {
  type RmwMsg = Self;
  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> { msg_cow }
  fn from_rmw_message(msg: Self::RmwMsg) -> Self { msg }
}

impl rosidl_runtime_rs::RmwMessage for ShotCommand where Self: Sized {
  const TYPE_NAME: &'static str = "gateball_msgs/msg/ShotCommand";
  fn get_type_support() -> *const std::ffi::c_void {
    // SAFETY: No preconditions for this function.
    unsafe { rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__msg__ShotCommand() }
  }
}


#[link(name = "gateball_msgs__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__msg__AgentStatus() -> *const std::ffi::c_void;
}

#[link(name = "gateball_msgs__rosidl_generator_c")]
extern "C" {
    fn gateball_msgs__msg__AgentStatus__init(msg: *mut AgentStatus) -> bool;
    fn gateball_msgs__msg__AgentStatus__Sequence__init(seq: *mut rosidl_runtime_rs::Sequence<AgentStatus>, size: usize) -> bool;
    fn gateball_msgs__msg__AgentStatus__Sequence__fini(seq: *mut rosidl_runtime_rs::Sequence<AgentStatus>);
    fn gateball_msgs__msg__AgentStatus__Sequence__copy(in_seq: &rosidl_runtime_rs::Sequence<AgentStatus>, out_seq: *mut rosidl_runtime_rs::Sequence<AgentStatus>) -> bool;
}

// Corresponds to gateball_msgs__msg__AgentStatus
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]


// This struct is not documented.
#[allow(missing_docs)]

#[repr(C)]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct AgentStatus {

    // This member is not documented.
    #[allow(missing_docs)]
    pub state: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub source: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub text: rosidl_runtime_rs::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub game_id: rosidl_runtime_rs::String,

}



impl Default for AgentStatus {
  fn default() -> Self {
    unsafe {
      let mut msg = std::mem::zeroed();
      if !gateball_msgs__msg__AgentStatus__init(&mut msg as *mut _) {
        panic!("Call to gateball_msgs__msg__AgentStatus__init() failed");
      }
      msg
    }
  }
}

impl rosidl_runtime_rs::SequenceAlloc for AgentStatus {
  fn sequence_init(seq: &mut rosidl_runtime_rs::Sequence<Self>, size: usize) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__msg__AgentStatus__Sequence__init(seq as *mut _, size) }
  }
  fn sequence_fini(seq: &mut rosidl_runtime_rs::Sequence<Self>) {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__msg__AgentStatus__Sequence__fini(seq as *mut _) }
  }
  fn sequence_copy(in_seq: &rosidl_runtime_rs::Sequence<Self>, out_seq: &mut rosidl_runtime_rs::Sequence<Self>) -> bool {
    // SAFETY: This is safe since the pointer is guaranteed to be valid/initialized.
    unsafe { gateball_msgs__msg__AgentStatus__Sequence__copy(in_seq, out_seq as *mut _) }
  }
}

impl rosidl_runtime_rs::Message for AgentStatus {
  type RmwMsg = Self;
  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> { msg_cow }
  fn from_rmw_message(msg: Self::RmwMsg) -> Self { msg }
}

impl rosidl_runtime_rs::RmwMessage for AgentStatus where Self: Sized {
  const TYPE_NAME: &'static str = "gateball_msgs/msg/AgentStatus";
  fn get_type_support() -> *const std::ffi::c_void {
    // SAFETY: No preconditions for this function.
    unsafe { rosidl_typesupport_c__get_message_type_support_handle__gateball_msgs__msg__AgentStatus() }
  }
}


