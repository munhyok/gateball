import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, SetEnvironmentVariable
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    actions = [
        DeclareLaunchArgument(
            'mode',
            default_value='game',
            description='GUI mode: auto (game+rokey), game, or dashboard',
        ),
        DeclareLaunchArgument('use_cyclone_config', default_value='true'),
    ]

    try:
        cyclone_xml_path = os.path.join(
            get_package_share_directory('gateball_core'),
            'config',
            'cyclonedds.xml',
        )
        if os.path.isfile(cyclone_xml_path):
            actions.append(
                SetEnvironmentVariable(
                    name='CYCLONEDDS_URI',
                    value=f'file://{cyclone_xml_path}',
                    condition=IfCondition(LaunchConfiguration('use_cyclone_config')),
                )
            )
    except Exception:
        pass

    actions.append(
        Node(
            package='gateball_gui',
            executable='gui_app',
            name='gateball_gui_app',
            output='screen',
            arguments=['--mode', LaunchConfiguration('mode')],
        )
    )

    return LaunchDescription(actions)
