from glob import glob
import os
from setuptools import find_packages, setup

package_name = 'gateball_core'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),
        (os.path.join('share', package_name, 'config'), glob('config/*.yaml') + glob('config/*.xml')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='rokey',
    maintainer_email='rokey@todo.todo',
    description='Core backend and MongoDB layer for M0609 Mini Gateball',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            'game_db_node = gateball_core.game_db_node:main',
            'ai_strategy_node = gateball_core.ai_strategy_node:main',
            'motion_control_node = gateball_core.motion_control_node:main',
        ],
    },
)
