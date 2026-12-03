#[cfg(feature = "serde")]
use serde::{Deserialize, Serialize};




// Corresponds to gateball_msgs__srv__TriggerScan_Request

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct TriggerScan_Request {

    // This member is not documented.
    #[allow(missing_docs)]
    pub game_id: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub scan_trigger: std::string::String,

}



impl Default for TriggerScan_Request {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::srv::rmw::TriggerScan_Request::default())
  }
}

impl rosidl_runtime_rs::Message for TriggerScan_Request {
  type RmwMsg = super::srv::rmw::TriggerScan_Request;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        game_id: msg.game_id.as_str().into(),
        scan_trigger: msg.scan_trigger.as_str().into(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        game_id: msg.game_id.as_str().into(),
        scan_trigger: msg.scan_trigger.as_str().into(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      game_id: msg.game_id.to_string(),
      scan_trigger: msg.scan_trigger.to_string(),
    }
  }
}


// Corresponds to gateball_msgs__srv__TriggerScan_Response

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct TriggerScan_Response {

    // This member is not documented.
    #[allow(missing_docs)]
    pub success: bool,


    // This member is not documented.
    #[allow(missing_docs)]
    pub scan_id: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub message: std::string::String,

}



impl Default for TriggerScan_Response {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::srv::rmw::TriggerScan_Response::default())
  }
}

impl rosidl_runtime_rs::Message for TriggerScan_Response {
  type RmwMsg = super::srv::rmw::TriggerScan_Response;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        success: msg.success,
        scan_id: msg.scan_id.as_str().into(),
        message: msg.message.as_str().into(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
      success: msg.success,
        scan_id: msg.scan_id.as_str().into(),
        message: msg.message.as_str().into(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      success: msg.success,
      scan_id: msg.scan_id.to_string(),
      message: msg.message.to_string(),
    }
  }
}


// Corresponds to gateball_msgs__srv__AskAgent_Request

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct AskAgent_Request {

    // This member is not documented.
    #[allow(missing_docs)]
    pub user_text: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub game_id: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub source: std::string::String,

}



impl Default for AskAgent_Request {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::srv::rmw::AskAgent_Request::default())
  }
}

impl rosidl_runtime_rs::Message for AskAgent_Request {
  type RmwMsg = super::srv::rmw::AskAgent_Request;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        user_text: msg.user_text.as_str().into(),
        game_id: msg.game_id.as_str().into(),
        source: msg.source.as_str().into(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        user_text: msg.user_text.as_str().into(),
        game_id: msg.game_id.as_str().into(),
        source: msg.source.as_str().into(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      user_text: msg.user_text.to_string(),
      game_id: msg.game_id.to_string(),
      source: msg.source.to_string(),
    }
  }
}


// Corresponds to gateball_msgs__srv__AskAgent_Response

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct AskAgent_Response {

    // This member is not documented.
    #[allow(missing_docs)]
    pub success: bool,


    // This member is not documented.
    #[allow(missing_docs)]
    pub reply_text: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub error_reason: std::string::String,

}



impl Default for AskAgent_Response {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::srv::rmw::AskAgent_Response::default())
  }
}

impl rosidl_runtime_rs::Message for AskAgent_Response {
  type RmwMsg = super::srv::rmw::AskAgent_Response;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        success: msg.success,
        reply_text: msg.reply_text.as_str().into(),
        error_reason: msg.error_reason.as_str().into(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
      success: msg.success,
        reply_text: msg.reply_text.as_str().into(),
        error_reason: msg.error_reason.as_str().into(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      success: msg.success,
      reply_text: msg.reply_text.to_string(),
      error_reason: msg.error_reason.to_string(),
    }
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


