from glob import glob
import os
from setuptools import find_packages, setup

package_name = 'gateball_gui'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    package_data={
        'gateball_gui': ['ui/*.qss'],
    },
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'resource'), glob('resource/*')),
        (os.path.join('share', package_name, 'launch'), glob('launch/*.launch.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='rokey',
    maintainer_email='rokey@todo.todo',
    description='PyQt5 dashboard with integrated voice input and ROS 2 bridge for M0609 Mini Gateball',
    license='Apache-2.0',
    entry_points={
        'console_scripts': [
            'gui_app = gateball_gui.main_app:main',
        ],
    },
)
