import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    nodes_launch_path = os.path.join(
        get_package_share_directory('gateball_core'),
        'launch',
        'nodes.launch.py',
    )
    gui_launch_path = os.path.join(
        get_package_share_directory('gateball_gui'),
        'launch',
        'gui.launch.py',
    )

    return LaunchDescription([
        DeclareLaunchArgument('use_cyclone_config', default_value='true'),
        DeclareLaunchArgument('use_realsense', default_value='true'),
        DeclareLaunchArgument('use_db', default_value='true'),
        DeclareLaunchArgument('use_ai', default_value='true'),
        DeclareLaunchArgument('use_robot', default_value='false'),
        DeclareLaunchArgument('robot_dry_run', default_value='false'),
        DeclareLaunchArgument('use_robot_bringup', default_value='false'),
        DeclareLaunchArgument('robot_name', default_value='dsr01'),
        DeclareLaunchArgument('robot_model', default_value='m0609'),
        DeclareLaunchArgument('robot_mode', default_value='real'),
        DeclareLaunchArgument('robot_host', default_value=''),
        DeclareLaunchArgument('robot_port', default_value='12345'),
        DeclareLaunchArgument('robot_gui', default_value='false'),
        DeclareLaunchArgument('use_agent', default_value='true'),
        DeclareLaunchArgument('use_gui', default_value='true'),
        DeclareLaunchArgument('mode', default_value='auto'),
        DeclareLaunchArgument('llm_model', default_value='gpt-4o'),
        DeclareLaunchArgument('enable_tts', default_value='true'),
        DeclareLaunchArgument('tts_voice', default_value='ko-KR-SunHiNeural'),
        DeclareLaunchArgument('idle_timeout_sec', default_value='10.0'),

        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(nodes_launch_path),
            launch_arguments={
                'use_cyclone_config': LaunchConfiguration('use_cyclone_config'),
                'use_realsense': LaunchConfiguration('use_realsense'),
                'use_db': LaunchConfiguration('use_db'),
                'use_ai': LaunchConfiguration('use_ai'),
                'use_robot': LaunchConfiguration('use_robot'),
                'robot_dry_run': LaunchConfiguration('robot_dry_run'),
                'use_robot_bringup': LaunchConfiguration('use_robot_bringup'),
                'robot_name': LaunchConfiguration('robot_name'),
                'robot_model': LaunchConfiguration('robot_model'),
                'robot_mode': LaunchConfiguration('robot_mode'),
                'robot_host': LaunchConfiguration('robot_host'),
                'robot_port': LaunchConfiguration('robot_port'),
                'robot_gui': LaunchConfiguration('robot_gui'),
                'use_agent': LaunchConfiguration('use_agent'),
                'llm_model': LaunchConfiguration('llm_model'),
                'enable_tts': LaunchConfiguration('enable_tts'),
                'tts_voice': LaunchConfiguration('tts_voice'),
                'idle_timeout_sec': LaunchConfiguration('idle_timeout_sec'),
            }.items(),
        ),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(gui_launch_path),
            condition=IfCondition(LaunchConfiguration('use_gui')),
            launch_arguments={
                'use_cyclone_config': LaunchConfiguration('use_cyclone_config'),
                'mode': LaunchConfiguration('mode'),
            }.items(),
        ),
    ])
