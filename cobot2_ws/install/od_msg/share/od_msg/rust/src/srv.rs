#[cfg(feature = "serde")]
use serde::{Deserialize, Serialize};




// Corresponds to od_msg__srv__SrvDepthPosition_Request

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct SrvDepthPosition_Request {

    // This member is not documented.
    #[allow(missing_docs)]
    pub target: std::string::String,

}



impl Default for SrvDepthPosition_Request {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::srv::rmw::SrvDepthPosition_Request::default())
  }
}

impl rosidl_runtime_rs::Message for SrvDepthPosition_Request {
  type RmwMsg = super::srv::rmw::SrvDepthPosition_Request;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        target: msg.target.as_str().into(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        target: msg.target.as_str().into(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      target: msg.target.to_string(),
    }
  }
}


// Corresponds to od_msg__srv__SrvDepthPosition_Response

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct SrvDepthPosition_Response {

    // This member is not documented.
    #[allow(missing_docs)]
    pub depth_position: Vec<f64>,

}



impl Default for SrvDepthPosition_Response {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::srv::rmw::SrvDepthPosition_Response::default())
  }
}

impl rosidl_runtime_rs::Message for SrvDepthPosition_Response {
  type RmwMsg = super::srv::rmw::SrvDepthPosition_Response;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        depth_position: msg.depth_position.as_slice().into(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        depth_position: msg.depth_position.as_slice().into(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      depth_position: msg.depth_position.into(),
    }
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


