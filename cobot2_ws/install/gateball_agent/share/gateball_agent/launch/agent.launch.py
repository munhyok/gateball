from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument('llm_model', default_value='gpt-4o'),
        DeclareLaunchArgument('enable_tts', default_value='true'),
        DeclareLaunchArgument('tts_voice', default_value='ko-KR-SunHiNeural'),
        DeclareLaunchArgument('idle_timeout_sec', default_value='10.0'),
        Node(
            package='gateball_agent',
            executable='agent_node',
            name='gateball_agent_node',
            output='screen',
            parameters=[{
                'model': LaunchConfiguration('llm_model'),
                'enable_tts': LaunchConfiguration('enable_tts'),
                'tts_voice': LaunchConfiguration('tts_voice'),
                'idle_timeout_sec': LaunchConfiguration('idle_timeout_sec'),
            }],
        ),
    ])
