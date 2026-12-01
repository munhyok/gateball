import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    agent_launch_path = os.path.join(
        get_package_share_directory('gateball_agent'),
        'launch',
        'agent.launch.py',
    )
    gui_launch_path = os.path.join(
        get_package_share_directory('gateball_gui'),
        'launch',
        'gui.launch.py',
    )

    return LaunchDescription([
        DeclareLaunchArgument('mode', default_value='dashboard'),
        DeclareLaunchArgument('enable_tts', default_value='true'),

        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(agent_launch_path),
            launch_arguments={
                'enable_tts': LaunchConfiguration('enable_tts'),
            }.items(),
        ),
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(gui_launch_path),
            launch_arguments={
                'mode': LaunchConfiguration('mode'),
            }.items(),
        ),
    ])
