#[cfg(feature = "serde")]
use serde::{Deserialize, Serialize};



// Corresponds to gateball_msgs__msg__FieldScan

// This struct is not documented.
#[allow(missing_docs)]

#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct FieldScan {

    // This member is not documented.
    #[allow(missing_docs)]
    pub header: std_msgs::msg::Header,


    // This member is not documented.
    #[allow(missing_docs)]
    pub game_id: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub scan_trigger: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub ball_ids: Vec<std::string::String>,


    // This member is not documented.
    #[allow(missing_docs)]
    pub ball_colors: Vec<std::string::String>,


    // This member is not documented.
    #[allow(missing_docs)]
    pub ball_positions: Vec<geometry_msgs::msg::Point>,


    // This member is not documented.
    #[allow(missing_docs)]
    pub balls_in_bounds: Vec<bool>,


    // This member is not documented.
    #[allow(missing_docs)]
    pub gate_numbers: Vec<i32>,


    // This member is not documented.
    #[allow(missing_docs)]
    pub gate_positions: Vec<geometry_msgs::msg::Point>,


    // This member is not documented.
    #[allow(missing_docs)]
    pub gate_angles_deg: Vec<f64>,

}



impl Default for FieldScan {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::msg::rmw::FieldScan::default())
  }
}

impl rosidl_runtime_rs::Message for FieldScan {
  type RmwMsg = super::msg::rmw::FieldScan;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        header: std_msgs::msg::Header::into_rmw_message(std::borrow::Cow::Owned(msg.header)).into_owned(),
        game_id: msg.game_id.as_str().into(),
        scan_trigger: msg.scan_trigger.as_str().into(),
        ball_ids: msg.ball_ids
          .into_iter()
          .map(|elem| elem.as_str().into())
          .collect(),
        ball_colors: msg.ball_colors
          .into_iter()
          .map(|elem| elem.as_str().into())
          .collect(),
        ball_positions: msg.ball_positions
          .into_iter()
          .map(|elem| geometry_msgs::msg::Point::into_rmw_message(std::borrow::Cow::Owned(elem)).into_owned())
          .collect(),
        balls_in_bounds: msg.balls_in_bounds.as_slice().into(),
        gate_numbers: msg.gate_numbers.as_slice().into(),
        gate_positions: msg.gate_positions
          .into_iter()
          .map(|elem| geometry_msgs::msg::Point::into_rmw_message(std::borrow::Cow::Owned(elem)).into_owned())
          .collect(),
        gate_angles_deg: msg.gate_angles_deg.as_slice().into(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        header: std_msgs::msg::Header::into_rmw_message(std::borrow::Cow::Borrowed(&msg.header)).into_owned(),
        game_id: msg.game_id.as_str().into(),
        scan_trigger: msg.scan_trigger.as_str().into(),
        ball_ids: msg.ball_ids
          .iter()
          .map(|elem| elem.as_str().into())
          .collect(),
        ball_colors: msg.ball_colors
          .iter()
          .map(|elem| elem.as_str().into())
          .collect(),
        ball_positions: msg.ball_positions
          .iter()
          .map(|elem| geometry_msgs::msg::Point::into_rmw_message(std::borrow::Cow::Borrowed(elem)).into_owned())
          .collect(),
        balls_in_bounds: msg.balls_in_bounds.as_slice().into(),
        gate_numbers: msg.gate_numbers.as_slice().into(),
        gate_positions: msg.gate_positions
          .iter()
          .map(|elem| geometry_msgs::msg::Point::into_rmw_message(std::borrow::Cow::Borrowed(elem)).into_owned())
          .collect(),
        gate_angles_deg: msg.gate_angles_deg.as_slice().into(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      header: std_msgs::msg::Header::from_rmw_message(msg.header),
      game_id: msg.game_id.to_string(),
      scan_trigger: msg.scan_trigger.to_string(),
      ball_ids: msg.ball_ids
          .into_iter()
          .map(|elem| elem.to_string())
          .collect(),
      ball_colors: msg.ball_colors
          .into_iter()
          .map(|elem| elem.to_string())
          .collect(),
      ball_positions: msg.ball_positions
          .into_iter()
          .map(geometry_msgs::msg::Point::from_rmw_message)
          .collect(),
      balls_in_bounds: msg.balls_in_bounds.into(),
      gate_numbers: msg.gate_numbers.into(),
      gate_positions: msg.gate_positions
          .into_iter()
          .map(geometry_msgs::msg::Point::from_rmw_message)
          .collect(),
      gate_angles_deg: msg.gate_angles_deg.into(),
    }
  }
}


// Corresponds to gateball_msgs__msg__GameState

// This struct is not documented.
#[allow(missing_docs)]

#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct GameState {

    // This member is not documented.
    #[allow(missing_docs)]
    pub game_id: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub game_mode: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub status: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub turn_number: i32,


    // This member is not documented.
    #[allow(missing_docs)]
    pub current_player_id: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub current_player_type: std::string::String,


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
    pub difficulty: std::string::String,

}



impl Default for GameState {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::msg::rmw::GameState::default())
  }
}

impl rosidl_runtime_rs::Message for GameState {
  type RmwMsg = super::msg::rmw::GameState;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        game_id: msg.game_id.as_str().into(),
        game_mode: msg.game_mode.as_str().into(),
        status: msg.status.as_str().into(),
        turn_number: msg.turn_number,
        current_player_id: msg.current_player_id.as_str().into(),
        current_player_type: msg.current_player_type.as_str().into(),
        red_score: msg.red_score,
        white_score: msg.white_score,
        red_gate_progress: msg.red_gate_progress,
        white_gate_progress: msg.white_gate_progress,
        difficulty: msg.difficulty.as_str().into(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        game_id: msg.game_id.as_str().into(),
        game_mode: msg.game_mode.as_str().into(),
        status: msg.status.as_str().into(),
      turn_number: msg.turn_number,
        current_player_id: msg.current_player_id.as_str().into(),
        current_player_type: msg.current_player_type.as_str().into(),
      red_score: msg.red_score,
      white_score: msg.white_score,
      red_gate_progress: msg.red_gate_progress,
      white_gate_progress: msg.white_gate_progress,
        difficulty: msg.difficulty.as_str().into(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      game_id: msg.game_id.to_string(),
      game_mode: msg.game_mode.to_string(),
      status: msg.status.to_string(),
      turn_number: msg.turn_number,
      current_player_id: msg.current_player_id.to_string(),
      current_player_type: msg.current_player_type.to_string(),
      red_score: msg.red_score,
      white_score: msg.white_score,
      red_gate_progress: msg.red_gate_progress,
      white_gate_progress: msg.white_gate_progress,
      difficulty: msg.difficulty.to_string(),
    }
  }
}


// Corresponds to gateball_msgs__msg__ShotCommand

// This struct is not documented.
#[allow(missing_docs)]

#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct ShotCommand {

    // This member is not documented.
    #[allow(missing_docs)]
    pub sender: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub player_id: std::string::String,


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
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::msg::rmw::ShotCommand::default())
  }
}

impl rosidl_runtime_rs::Message for ShotCommand {
  type RmwMsg = super::msg::rmw::ShotCommand;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        sender: msg.sender.as_str().into(),
        player_id: msg.player_id.as_str().into(),
        aim_deg: msg.aim_deg,
        power_percent: msg.power_percent,
        timestamp: msg.timestamp,
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        sender: msg.sender.as_str().into(),
        player_id: msg.player_id.as_str().into(),
      aim_deg: msg.aim_deg,
      power_percent: msg.power_percent,
      timestamp: msg.timestamp,
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      sender: msg.sender.to_string(),
      player_id: msg.player_id.to_string(),
      aim_deg: msg.aim_deg,
      power_percent: msg.power_percent,
      timestamp: msg.timestamp,
    }
  }
}


// Corresponds to gateball_msgs__msg__AgentStatus

// This struct is not documented.
#[allow(missing_docs)]

#[cfg_attr(feature = "serde", derive(Deserialize, Serialize))]
#[derive(Clone, Debug, PartialEq, PartialOrd)]
pub struct AgentStatus {

    // This member is not documented.
    #[allow(missing_docs)]
    pub state: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub source: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub text: std::string::String,


    // This member is not documented.
    #[allow(missing_docs)]
    pub game_id: std::string::String,

}



impl Default for AgentStatus {
  fn default() -> Self {
    <Self as rosidl_runtime_rs::Message>::from_rmw_message(super::msg::rmw::AgentStatus::default())
  }
}

impl rosidl_runtime_rs::Message for AgentStatus {
  type RmwMsg = super::msg::rmw::AgentStatus;

  fn into_rmw_message(msg_cow: std::borrow::Cow<'_, Self>) -> std::borrow::Cow<'_, Self::RmwMsg> {
    match msg_cow {
      std::borrow::Cow::Owned(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        state: msg.state.as_str().into(),
        source: msg.source.as_str().into(),
        text: msg.text.as_str().into(),
        game_id: msg.game_id.as_str().into(),
      }),
      std::borrow::Cow::Borrowed(msg) => std::borrow::Cow::Owned(Self::RmwMsg {
        state: msg.state.as_str().into(),
        source: msg.source.as_str().into(),
        text: msg.text.as_str().into(),
        game_id: msg.game_id.as_str().into(),
      })
    }
  }

  fn from_rmw_message(msg: Self::RmwMsg) -> Self {
    Self {
      state: msg.state.to_string(),
      source: msg.source.to_string(),
      text: msg.text.to_string(),
      game_id: msg.game_id.to_string(),
    }
  }
}


