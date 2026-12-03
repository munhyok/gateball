
#[cfg(feature = "serde")]
use serde::{Deserialize, Serialize};



// Corresponds to gateball_msgs__action__StrikeBall_Goal

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct StrikeBall_Goal {

    // This member is not documented.
    #[allow(missing_docs)]
    pub player_id: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub target_x: f64,


    // This member is not documented.
    #[allow(missing_docs)]
    pub target_y: f64,


    // This member is not documented.
    #[allow(missing_docs)]
    pub aim_direction_deg: f64,


    // This member is not documented.
    #[allow(missing_docs)]
    pub intensity_percent: f64,

}



impl Default for StrikeBall_Goal {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::action::rmw::StrikeBall_Goal::default())
  }
}

impl rosidl_runtime_rs::Message for StrikeBall_Goal {
  type RmwMsg = super::action::rmw::StrikeBall_Goal;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        player_id: msg.player_id.as_str().into(),
        target_x: msg.target_x,
        target_y: msg.target_y,
        aim_direction_deg: msg.aim_direction_deg,
        intensity_percent: msg.intensity_percent,
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        player_id: msg.player_id.as_str().into(),
      target_x: msg.target_x,
      target_y: msg.target_y,
      aim_direction_deg: msg.aim_direction_deg,
      intensity_percent: msg.intensity_percent,
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      player_id: msg.player_id.to_string(),
      target_x: msg.target_x,
      target_y: msg.target_y,
      aim_direction_deg: msg.aim_direction_deg,
      intensity_percent: msg.intensity_percent,
    }
  }
}


// Corresponds to gateball_msgs__action__StrikeBall_Result

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct StrikeBall_Result {

    // This member is not documented.
    #[allow(missing_docs)]
    pub success: bool,


    // This member is not documented.
    #[allow(missing_docs)]
    pub contact_confirmed: bool,


    // This member is not documented.
    #[allow(missing_docs)]
    pub peak_force_n: f64,


    // This member is not documented.
    #[allow(missing_docs)]
    pub failure_reason: std::string::String,

}



impl Default for StrikeBall_Result {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::action::rmw::StrikeBall_Result::default())
  }
}

impl rosidl_runtime_rs::Message for StrikeBall_Result {
  type RmwMsg = super::action::rmw::StrikeBall_Result;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        success: msg.success,
        contact_confirmed: msg.contact_confirmed,
        peak_force_n: msg.peak_force_n,
        failure_reason: msg.failure_reason.as_str().into(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
      success: msg.success,
      contact_confirmed: msg.contact_confirmed,
      peak_force_n: msg.peak_force_n,
        failure_reason: msg.failure_reason.as_str().into(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      success: msg.success,
      contact_confirmed: msg.contact_confirmed,
      peak_force_n: msg.peak_force_n,
      failure_reason: msg.failure_reason.to_string(),
    }
  }
}


// Corresponds to gateball_msgs__action__StrikeBall_Feedback

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct StrikeBall_Feedback {

    // This member is not documented.
    #[allow(missing_docs)]
    pub current_phase: std::string::String,

}



impl Default for StrikeBall_Feedback {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::action::rmw::StrikeBall_Feedback::default())
  }
}

impl rosidl_runtime_rs::Message for StrikeBall_Feedback {
  type RmwMsg = super::action::rmw::StrikeBall_Feedback;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        current_phase: msg.current_phase.as_str().into(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        current_phase: msg.current_phase.as_str().into(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      current_phase: msg.current_phase.to_string(),
    }
  }
}


// Corresponds to gateball_msgs__action__StrikeBall_FeedbackMessage

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct StrikeBall_FeedbackMessage {

    // This member is not documented.
    #[allow(missing_docs)]
    pub goal_id: unique_identifier_msgs::msg::UUID,


    // This member is not documented.
    #[allow(missing_docs)]
    pub feedback: super::action::StrikeBall_Feedback,

}



impl Default for StrikeBall_FeedbackMessage {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::action::rmw::StrikeBall_FeedbackMessage::default())
  }
}

impl rosidl_runtime_rs::Message for StrikeBall_FeedbackMessage {
  type RmwMsg = super::action::rmw::StrikeBall_FeedbackMessage;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        goal_id: unique_identifier_msgs::msg::UUID::into_rmw_message(std::borrow::Cow::Owned(msg.goal_id)).into_owned(),
        feedback: super::action::StrikeBall_Feedback::into_rmw_message(std::borrow::Cow::Owned(msg.feedback)).into_owned(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        goal_id: unique_identifier_msgs::msg::UUID::into_rmw_message(std::borrow::Cow::Borrowed(&msg.goal_id)).into_owned(),
        feedback: super::action::StrikeBall_Feedback::into_rmw_message(std::borrow::Cow::Borrowed(&msg.feedback)).into_owned(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      goal_id: unique_identifier_msgs::msg::UUID::from_rmw_message(msg.goal_id),
      feedback: super::action::StrikeBall_Feedback::from_rmw_message(msg.feedback),
    }
  }
}






// Corresponds to gateball_msgs__action__StrikeBall_SendGoal_Request

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct StrikeBall_SendGoal_Request {

    // This member is not documented.
    #[allow(missing_docs)]
    pub goal_id: unique_identifier_msgs::msg::UUID,


    // This member is not documented.
    #[allow(missing_docs)]
    pub goal: super::action::StrikeBall_Goal,

}



impl Default for StrikeBall_SendGoal_Request {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::action::rmw::StrikeBall_SendGoal_Request::default())
  }
}

impl rosidl_runtime_rs::Message for StrikeBall_SendGoal_Request {
  type RmwMsg = super::action::rmw::StrikeBall_SendGoal_Request;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        goal_id: unique_identifier_msgs::msg::UUID::into_rmw_message(std::borrow::Cow::Owned(msg.goal_id)).into_owned(),
        goal: super::action::StrikeBall_Goal::into_rmw_message(std::borrow::Cow::Owned(msg.goal)).into_owned(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        goal_id: unique_identifier_msgs::msg::UUID::into_rmw_message(std::borrow::Cow::Borrowed(&msg.goal_id)).into_owned(),
        goal: super::action::StrikeBall_Goal::into_rmw_message(std::borrow::Cow::Borrowed(&msg.goal)).into_owned(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      goal_id: unique_identifier_msgs::msg::UUID::from_rmw_message(msg.goal_id),
      goal: super::action::StrikeBall_Goal::from_rmw_message(msg.goal),
    }
  }
}


// Corresponds to gateball_msgs__action__StrikeBall_SendGoal_Response

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct StrikeBall_SendGoal_Response {

    // This member is not documented.
    #[allow(missing_docs)]
    pub accepted: bool,


    // This member is not documented.
    #[allow(missing_docs)]
    pub stamp: builtin_interfaces::msg::Time,

}



impl Default for StrikeBall_SendGoal_Response {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::action::rmw::StrikeBall_SendGoal_Response::default())
  }
}

impl rosidl_runtime_rs::Message for StrikeBall_SendGoal_Response {
  type RmwMsg = super::action::rmw::StrikeBall_SendGoal_Response;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        accepted: msg.accepted,
        stamp: builtin_interfaces::msg::Time::into_rmw_message(std::borrow::Cow::Owned(msg.stamp)).into_owned(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
      accepted: msg.accepted,
        stamp: builtin_interfaces::msg::Time::into_rmw_message(std::borrow::Cow::Borrowed(&msg.stamp)).into_owned(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      accepted: msg.accepted,
      stamp: builtin_interfaces::msg::Time::from_rmw_message(msg.stamp),
    }
  }
}


// Corresponds to gateball_msgs__action__StrikeBall_GetResult_Request

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct StrikeBall_GetResult_Request {

    // This member is not documented.
    #[allow(missing_docs)]
    pub goal_id: unique_identifier_msgs::msg::UUID,

}



impl Default for StrikeBall_GetResult_Request {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::action::rmw::StrikeBall_GetResult_Request::default())
  }
}

impl rosidl_runtime_rs::Message for StrikeBall_GetResult_Request {
  type RmwMsg = super::action::rmw::StrikeBall_GetResult_Request;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        goal_id: unique_identifier_msgs::msg::UUID::into_rmw_message(std::borrow::Cow::Owned(msg.goal_id)).into_owned(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        goal_id: unique_identifier_msgs::msg::UUID::into_rmw_message(std::borrow::Cow::Borrowed(&msg.goal_id)).into_owned(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      goal_id: unique_identifier_msgs::msg::UUID::from_rmw_message(msg.goal_id),
    }
  }
}


// Corresponds to gateball_msgs__action__StrikeBall_GetResult_Response

// This struct is not documented.
#[allow(missing_docs)]

#[allow(non_camel_case_types)]
#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct StrikeBall_GetResult_Response {

    // This member is not documented.
    #[allow(missing_docs)]
    pub status: i8,


    // This member is not documented.
    #[allow(missing_docs)]
    pub result: super::action::StrikeBall_Result,

}



impl Default for StrikeBall_GetResult_Response {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::action::rmw::StrikeBall_GetResult_Response::default())
  }
}

impl rosidl_runtime_rs::Message for StrikeBall_GetResult_Response {
  type RmwMsg = super::action::rmw::StrikeBall_GetResult_Response;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        status: msg.status,
        result: super::action::StrikeBall_Result::into_rmw_message(std::borrow::Cow::Owned(msg.result)).into_owned(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
      status: msg.status,
        result: super::action::StrikeBall_Result::into_rmw_message(std::borrow::Cow::Borrowed(&msg.result)).into_owned(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      status: msg.status,
      result: super::action::StrikeBall_Result::from_rmw_message(msg.result),
    }
  }
}






#[link(name = "gateball_msgs__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_service_type_support_handle__gateball_msgs__action__StrikeBall_SendGoal() -> *const std::ffi::c_void;
}

// Corresponds to gateball_msgs__action__StrikeBall_SendGoal
#[allow(missing_docs, non_camel_case_types)]
pub struct StrikeBall_SendGoal;

impl rosidl_runtime_rs::Service for StrikeBall_SendGoal {
    type Request = StrikeBall_SendGoal_Request;
    type Response = StrikeBall_SendGoal_Response;

    fn get_type_support() -> *const std::ffi::c_void {
        // SAFETY: No preconditions for this function.
        unsafe { rosidl_typesupport_c__get_service_type_support_handle__gateball_msgs__action__StrikeBall_SendGoal() }
    }
}




#[link(name = "gateball_msgs__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_service_type_support_handle__gateball_msgs__action__StrikeBall_GetResult() -> *const std::ffi::c_void;
}

// Corresponds to gateball_msgs__action__StrikeBall_GetResult
#[allow(missing_docs, non_camel_case_types)]
pub struct StrikeBall_GetResult;

impl rosidl_runtime_rs::Service for StrikeBall_GetResult {
    type Request = StrikeBall_GetResult_Request;
    type Response = StrikeBall_GetResult_Response;

    fn get_type_support() -> *const std::ffi::c_void {
        // SAFETY: No preconditions for this function.
        unsafe { rosidl_typesupport_c__get_service_type_support_handle__gateball_msgs__action__StrikeBall_GetResult() }
    }
}






#[link(name = "gateball_msgs__rosidl_typesupport_c")]
extern "C" {
    fn rosidl_typesupport_c__get_action_type_support_handle__gateball_msgs__action__StrikeBall() -> *const std::ffi::c_void;
}

// Corresponds to gateball_msgs__action__StrikeBall
#[allow(missing_docs, non_camel_case_types)]
pub struct StrikeBall;

impl rosidl_runtime_rs::Action for StrikeBall {
  // --- Associated types for client library users ---
  /// The goal message defined in the action definition.
  type Goal = StrikeBall_Goal;

  /// The result message defined in the action definition.
  type Result = StrikeBall_Result;

  /// The feedback message defined in the action definition.
  type Feedback = StrikeBall_Feedback;

  // --- Associated types for client library implementation ---
  /// The feedback message with generic fields which wraps the feedback message.
  type FeedbackMessage = super::action::StrikeBall_FeedbackMessage;

  /// The send_goal service using a wrapped version of the goal message as a request.
  type SendGoalService = super::action::StrikeBall_SendGoal;

  /// The generic service to cancel a goal.
  type CancelGoalService = action_msgs::srv::rmw::CancelGoal;

  /// The get_result service using a wrapped version of the result message as a response.
  type GetResultService = super::action::StrikeBall_GetResult;

  // --- Methods for client library implementation ---
  fn get_type_support() -> *const std::ffi::c_void {
    // SAFETY: No preconditions for this function.
    unsafe { rosidl_typesupport_c__get_action_type_support_handle__gateball_msgs__action__StrikeBall() }
  }

  fn create_goal_request(
    goal_id: &[u8; 16],
    goal: super::action::rmw::StrikeBall_Goal,
  ) -> super::action::rmw::StrikeBall_SendGoal_Request {
   super::action::rmw::StrikeBall_SendGoal_Request {
      goal_id: unique_identifier_msgs::msg::rmw::UUID { uuid: *goal_id },
      goal,
    }
  }

  fn split_goal_request(
    request: super::action::rmw::StrikeBall_SendGoal_Request,
  ) -> (
    [u8; 16],
   super::action::rmw::StrikeBall_Goal,
  ) {
    (request.goal_id.uuid, request.goal)
  }

  fn create_goal_response(
    accepted: bool,
    stamp: (i32, u32),
  ) -> super::action::rmw::StrikeBall_SendGoal_Response {
   super::action::rmw::StrikeBall_SendGoal_Response {
      accepted,
      stamp: builtin_interfaces::msg::rmw::Time {
        sec: stamp.0,
        nanosec: stamp.1,
      },
    }
  }

  fn get_goal_response_accepted(
    response: &super::action::rmw::StrikeBall_SendGoal_Response,
  ) -> bool {
    response.accepted
  }

  fn get_goal_response_stamp(
    response: &super::action::rmw::StrikeBall_SendGoal_Response,
  ) -> (i32, u32) {
    (response.stamp.sec, response.stamp.nanosec)
  }

  fn create_feedback_message(
    goal_id: &[u8; 16],
    feedback: super::action::rmw::StrikeBall_Feedback,
  ) -> super::action::rmw::StrikeBall_FeedbackMessage {
    let mut message = super::action::rmw::StrikeBall_FeedbackMessage::default();
    message.goal_id.uuid = *goal_id;
    message.feedback = feedback;
    message
  }

  fn split_feedback_message(
    feedback: super::action::rmw::StrikeBall_FeedbackMessage,
  ) -> (
    [u8; 16],
   super::action::rmw::StrikeBall_Feedback,
  ) {
    (feedback.goal_id.uuid, feedback.feedback)
  }

  fn create_result_request(
    goal_id: &[u8; 16],
  ) -> super::action::rmw::StrikeBall_GetResult_Request {
   super::action::rmw::StrikeBall_GetResult_Request {
      goal_id: unique_identifier_msgs::msg::rmw::UUID { uuid: *goal_id },
    }
  }

  fn get_result_request_uuid(
    request: &super::action::rmw::StrikeBall_GetResult_Request,
  ) -> &[u8; 16] {
    &request.goal_id.uuid
  }

  fn create_result_response(
    status: i8,
    result: super::action::rmw::StrikeBall_Result,
  ) -> super::action::rmw::StrikeBall_GetResult_Response {
   super::action::rmw::StrikeBall_GetResult_Response {
      status,
      result,
    }
  }

  fn split_result_response(
    response: super::action::rmw::StrikeBall_GetResult_Response
  ) -> (
    i8,
   super::action::rmw::StrikeBall_Result,
  ) {
    (response.status, response.result)
  }
}


