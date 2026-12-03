import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, GroupAction, IncludeLaunchDescription, SetEnvironmentVariable
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    core_share = get_package_share_directory('gateball_core')
    agent_launch_path = os.path.join(
        get_package_share_directory('gateball_agent'),
        'launch',
        'agent.launch.py',
    )
    cyclone_xml_path = os.path.join(core_share, 'config', 'cyclonedds.xml')

    actions = [
        DeclareLaunchArgument('use_cyclone_config', default_value='true'),
        SetEnvironmentVariable(
            name='CYCLONEDDS_URI',
            value=f'file://{cyclone_xml_path}',
            condition=IfCondition(LaunchConfiguration('use_cyclone_config')),
        ),
        DeclareLaunchArgument('use_realsense', default_value='true'),
        DeclareLaunchArgument('use_db', default_value='true'),
        DeclareLaunchArgument('use_ai', default_value='true'),
        DeclareLaunchArgument('use_robot', default_value='true'),
        DeclareLaunchArgument('robot_dry_run', default_value='false'),
        DeclareLaunchArgument('use_robot_bringup', default_value='true'),
        DeclareLaunchArgument('robot_name', default_value='dsr01'),
        DeclareLaunchArgument('robot_model', default_value='m0609'),
        DeclareLaunchArgument('robot_mode', default_value='real'),
        DeclareLaunchArgument('robot_host', default_value=''),
        DeclareLaunchArgument('robot_port', default_value='12345'),
        DeclareLaunchArgument('robot_gui', default_value='false'),
        DeclareLaunchArgument('use_agent', default_value='true'),
        DeclareLaunchArgument('llm_model', default_value='gpt-4o'),
        DeclareLaunchArgument('enable_tts', default_value='true'),
        DeclareLaunchArgument('tts_voice', default_value='ko-KR-SunHiNeural'),
        DeclareLaunchArgument('idle_timeout_sec', default_value='10.0'),
    ]

    try:
        rs_launch_path = os.path.join(
            get_package_share_directory('realsense2_camera'),
            'launch',
            'rs_launch.py',
        )
        if os.path.isfile(rs_launch_path):
            actions.append(
                IncludeLaunchDescription(
                    PythonLaunchDescriptionSource(rs_launch_path),
                    condition=IfCondition(LaunchConfiguration('use_realsense')),
                    launch_arguments={
                        'enable_depth': 'true',
                        'align_depth.enable': 'true',
                    }.items(),
                )
            )
    except Exception:
        pass

    try:
        dsr_launch_path = os.path.join(
            get_package_share_directory('dsr_bringup2'),
            'launch',
            'dsr_bringup2_rviz.launch.py',
        )
        resolved_robot_host = PythonExpression([
            "'",
            LaunchConfiguration('robot_host'),
            "' if '",
            LaunchConfiguration('robot_host'),
            "' != '' else ('127.0.0.1' if '",
            LaunchConfiguration('robot_mode'),
            "' == 'virtual' else '192.168.1.100')",
        ])
        if os.path.isfile(dsr_launch_path):
            # scoped=True를 쓰면 OnProcessExit(robot_controller_spawner) 시점에 LaunchConfiguration('name')이 소멸하므로 비스코프 유지
            actions.append(
                GroupAction(
                    scoped=False,
                    condition=IfCondition(LaunchConfiguration('use_robot_bringup')),
                    actions=[
                        IncludeLaunchDescription(
                            PythonLaunchDescriptionSource(dsr_launch_path),
                            launch_arguments={
                                'name': LaunchConfiguration('robot_name'),
                                'model': LaunchConfiguration('robot_model'),
                                'mode': LaunchConfiguration('robot_mode'),
                                'host': resolved_robot_host,
                                'port': LaunchConfiguration('robot_port'),
                                'gui': LaunchConfiguration('robot_gui'),
                            }.items(),
                        )
                    ],
                )
            )
    except Exception:
        pass

    actions.extend([
        Node(
            package='gateball_core',
            executable='game_db_node',
            name='gateball_db_node',
            output='screen',
            condition=IfCondition(LaunchConfiguration('use_db')),
        ),
        Node(
            package='gateball_core',
            executable='ai_strategy_node',
            name='ai_strategy_node',
            output='screen',
            condition=IfCondition(LaunchConfiguration('use_ai')),
            parameters=[{
                'model': LaunchConfiguration('llm_model'),
            }],
        ),
        Node(
            package='gateball_core',
            executable='motion_control_node',
            name='motion_control_node',
            output='screen',
            condition=IfCondition(LaunchConfiguration('use_robot')),
            parameters=[{
                'dry_run': ParameterValue(LaunchConfiguration('robot_dry_run'), value_type=bool),
            }],
        ),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(agent_launch_path),
            condition=IfCondition(LaunchConfiguration('use_agent')),
            launch_arguments={
                'llm_model': LaunchConfiguration('llm_model'),
                'enable_tts': LaunchConfiguration('enable_tts'),
                'tts_voice': LaunchConfiguration('tts_voice'),
                'idle_timeout_sec': LaunchConfiguration('idle_timeout_sec'),
            }.items(),
        ),
    ])

    return LaunchDescription(actions)
