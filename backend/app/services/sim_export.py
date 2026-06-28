"""Simulation export: URDF, SDF, Gazebo world, Webots PROTO."""

import json
import math
from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class SimExport:
    format: str
    filename: str
    content: str
    description: str
    size_bytes: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


def generate_urdf(config: dict, components: list | None = None) -> SimExport:
    """Generate a URDF robot description."""
    name = config.get("name", "robot")
    robot_type = config.get("robotType", "diff_drive")
    wheel_base = config.get("wheelbaseMm", 160) / 1000
    wheel_r = config.get("wheelRadiusMm", 32.5) / 1000
    height = config.get("heightMm", 40) / 1000
    width = config.get("widthMm", 140) / 1000
    depth = config.get("depthMm", 100) / 1000
    motor_count = config.get("motorCount", 2)
    mass_chassis = 0.5

    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<robot name="{name}">',
        "",
        "  <!-- Materials -->",
        "  <material name=\"chassis\">",
        '    <color rgba="0.3 0.3 0.3 1.0"/>',
        "  </material>",
        '  <material name="wheel">',
        '    <color rgba="0.1 0.1 0.1 1.0"/>',
        "  </material>",
        "  <material name=\"motor\">",
        '    <color rgba="0.2 0.6 0.8 1.0"/>',
        "  </material>",
        "",
        "  <!-- Chassis Link -->",
        '  <link name="chassis">',
        "    <visual>",
        "      <geometry>",
        f'        <box size="{depth} {width} {height}"/>',
        "      </geometry>",
        "      <material name=\"chassis\"/>",
        "    </visual>",
        "    <collision>",
        "      <geometry>",
        f'        <box size="{depth} {width} {height}"/>',
        "      </geometry>",
        "    </collision>",
        "    <inertial>",
        f"      <mass value=\"{mass_chassis}\"/>",
        f"      <inertia ixx=\"{mass_chassis * (width**2 + height**2) / 12:.6f}\" iyy=\"{mass_chassis * (depth**2 + height**2) / 12:.6f}\" izz=\"{mass_chassis * (depth**2 + width**2) / 12:.6f}\" ixy=\"0\" ixz=\"0\" iyz=\"0\"/>",
        "    </inertial>",
        "  </link>",
        "",
        "  <!-- Wheels -->",
    ]

    wheel_width = 0.02
    motor_len = 0.05
    motor_r = 0.018

    for i in range(motor_count):
        side = -1 if i % 2 == 0 else 1
        y_pos = side * wheel_base / 2
        prefix = f"wheel_{i}"

        lines += [
            f'  <link name="{prefix}">',
            "    <visual>",
            "      <geometry>",
            f'        <cylinder length="{wheel_width}" radius="{wheel_r}"/>',
            "      </geometry>",
            "      <origin xyz=\"0 0 0\" rpy=\"1.5708 0 0\"/>",
            "      <material name=\"wheel\"/>",
            "    </visual>",
            "    <collision>",
            "      <geometry>",
            f'        <cylinder length="{wheel_width}" radius="{wheel_r}"/>',
            "      </geometry>",
            "      <origin xyz=\"0 0 0\" rpy=\"1.5708 0 0\"/>",
            "    </collision>",
            "    <inertial>",
            f'      <mass value="0.05"/>',
            f'      <inertia ixx="0.0001" iyy="0.0001" izz="0.0002" ixy="0" ixz="0" iyz="0"/>',
            "    </inertial>",
            "  </link>",
            "",
            f'  <joint name="{prefix}_joint" type="continuous">',
            f'    <parent link="chassis"/>',
            f'    <child link="{prefix}"/>',
            f'    <origin xyz="0 {y_pos:.4f} {-height / 2 - wheel_r:.4f}" rpy="0 0 0"/>',
            f'    <axis xyz="0 1 0"/>',
            "  </joint>",
            "",
        ]

    # IMU sensor link
    if config.get("hasImu"):
        lines += [
            "  <!-- IMU Sensor -->",
            '  <link name="imu_link">',
            "    <visual>",
            "      <geometry>",
            '        <box size="0.02 0.02 0.01"/>',
            "      </geometry>",
            "      <material name=\"motor\"/>",
            "    </visual>",
            "    <inertial>",
            '      <mass value="0.01"/>',
            '      <inertia ixx="0.000001" iyy="0.000001" izz="0.000001" ixy="0" ixz="0" iyz="0"/>',
            "    </inertial>",
            "  </link>",
            "",
            '  <joint name="imu_joint" type="fixed">',
            '    <parent link="chassis"/>',
            '    <child link="imu_link"/>',
            f'    <origin xyz="{depth / 2:.4f} 0 {height / 2:.4f}" rpy="0 0 0"/>',
            "  </joint>",
            "",
            '  <gazebo reference="imu_link">',
            '    <sensor type="imu" name="imu">',
            "      <always_on>true</always_on>",
            "      <update_rate>100</update_rate>",
            '      <topic>/imu/data</topic>',
            "    </sensor>",
            "  </gazebo>",
            "",
        ]

    # Differential drive plugin
    if robot_type in ("diff_drive", "4wd"):
        left_wheel = "wheel_0"
        right_wheel = "wheel_1" if motor_count > 1 else "wheel_0"
        lines += [
            "  <!-- Gazebo Plugins -->",
            "  <gazebo>",
            '    <plugin name="differential_drive_controller" filename="libgazebo_ros_diff_drive.so">',
            f'      <left_joint>{left_wheel}_joint</left_joint>',
            f'      <right_joint>{right_wheel}_joint</right_joint>',
            f'      <wheel_separation>{wheel_base:.4f}</wheel_separation>',
            f'      <wheel_diameter>{wheel_r * 2:.4f}</wheel_diameter>',
            '      <robot_base_frame>chassis</robot_base_frame>',
            "      <odometry_topic>/odom</odometry_topic>",
            "      <cmd_vel_topic>/cmd_vel</cmd_vel_topic>",
            "    </plugin>",
            "</gazebo>",
            "",
        ]

    lines.append("</robot>")
    content = "\n".join(lines)
    return SimExport(
        format="urdf",
        filename=f"{name}.urdf.xacro",
        content=content,
        description="URDF robot description for ROS/Gazebo",
        size_bytes=len(content.encode()),
    )


def generate_sdf(config: dict) -> SimExport:
    """Generate an SDF world with the robot."""
    name = config.get("name", "robot")
    wheel_base = config.get("wheelbaseMm", 160) / 1000
    wheel_r = config.get("wheelRadiusMm", 32.5) / 1000
    width = config.get("widthMm", 140) / 1000
    depth = config.get("depthMm", 100) / 1000
    height = config.get("heightMm", 40) / 1000
    wheel_width = 0.02
    content = f"""<?xml version="1.0" ?>
<sdf version="1.6">
  <world name="circuit_ai_world">

    <include><uri>model://ground_plane</uri></include>
    <include><uri>model://sun</uri></include>

    <physics name="1ms" type="ode">
      <max_step_size>0.001</max_step_size>
      <real_time_factor>1.0</real_time_factor>
      <real_time_update_rate>1000</real_time_update_rate>
    </physics>

    <model name="{name}">
      <static>false</static>
      <link name="chassis">
        <visual name="chassis_visual">
          <geometry><box><size>{depth} {width} {height}</size></box></geometry>
          <material><ambient>0.3 0.3 0.3 1</ambient></material>
        </visual>
        <collision name="chassis_collision">
          <geometry><box><size>{depth} {width} {height}</size></box></geometry>
        </collision>
        <pose>0 0 {height / 2 + 0.01:.4f} 0 0 0</pose>
      </link>

      <link name="wheel_0">
        <visual name="wheel_0_visual">
          <geometry><cylinder><radius>{wheel_r}</radius><length>{wheel_width}</length></cylinder></geometry>
          <material><ambient>0.1 0.1 0.1 1</ambient></material>
        </visual>
        <collision name="wheel_0_collision">
          <geometry><cylinder><radius>{wheel_r}</radius><length>{wheel_width}</length></cylinder></geometry>
        </collision>
        <pose>0 {-wheel_base / 2:.4f} {-wheel_r:.4f} 1.5708 0 0</pose>
      </link>

      <link name="wheel_1">
        <visual name="wheel_1_visual">
          <geometry><cylinder><radius>{wheel_r}</radius><length>{wheel_width}</length></cylinder></geometry>
          <material><ambient>0.1 0.1 0.1 1</ambient></material>
        </visual>
        <collision name="wheel_1_collision">
          <geometry><cylinder><radius>{wheel_r}</radius><length>{wheel_width}</length></cylinder></geometry>
        </collision>
        <pose>0 {wheel_base / 2:.4f} {-wheel_r:.4f} 1.5708 0 0</pose>
      </link>

      <joint name="wheel_0_joint" type="revolute">
        <parent>chassis</parent>
        <child>wheel_0</child>
        <axis><xyz>0 1 0</xyz></axis>
      </joint>
      <joint name="wheel_1_joint" type="revolute">
        <parent>chassis</parent>
        <child>wheel_1</child>
        <axis><xyz>0 1 0</xyz></axis>
      </joint>

    </model>

    <light type="directional" name="sun_light">
      <pose>0 0 10 0 0 0</pose>
      <diffuse>0.8 0.8 0.8 1</diffuse>
    </light>

  </world>
</sdf>"""
    return SimExport(
        format="sdf",
        filename=f"{name}.world",
        content=content,
        description="Gazebo SDF world file",
        size_bytes=len(content.encode()),
    )


def generate_gazebo_launch(config: dict) -> SimExport:
    """Generate a Gazebo launch file."""
    name = config.get("name", "robot")
    ros_ver = config.get("rosVersion", "humble")
    content = f"""import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import ExecuteProcess, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def generate_launch_description():
    pkg_share = get_package_share_directory('{name}_description')

    urdf_file = os.path.join(pkg_share, 'urdf', '{name}.urdf.xacro')
    with open(urdf_file, 'r') as f:
        robot_description = f.read()

    robot_state_publisher = Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        output='screen',
        parameters=[{{'robot_description': robot_description}}],
    )

    gazebo = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(get_package_share_directory('gazebo_ros'), 'launch', 'gazebo.launch.py')
        ),
        launch_arguments={{}}
    )

    spawn_entity = Node(
        package='gazebo_ros',
        executable='spawn_entity.py',
        arguments=['-entity', '{name}', '-topic', 'robot_description'],
        output='screen',
    )

    controller_manager = Node(
        package='controller_manager',
        executable='spawner',
        arguments=['joint_state_broadcaster', 'diff_drive_controller'],
        output='screen',
    )

    return LaunchDescription([
        robot_state_publisher,
        gazebo,
        spawn_entity,
        controller_manager,
    ])
"""
    return SimExport(
        format="launch",
        filename="launch_sim.launch.py",
        content=content,
        description="Gazebo launch file (ROS 2)",
        size_bytes=len(content.encode()),
    )


def generate_webots_proto(config: dict) -> SimExport:
    """Generate a Webots PROTO file."""
    name = config.get("name", "robot")
    wheel_base = config.get("wheelbaseMm", 160) / 1000
    wheel_r = config.get("wheelRadiusMm", 32.5) / 1000
    motor_count = config.get("motorCount", 2)

    content = f"""#VRML_ROBOT R2023b utf8

PROTO {name} [
  SFVec3f    translation  0 0 0
  SFRotation rotation     0 0 1 0
  SFString   name         "{name}"
  SFFloat    wheelRadius  {wheel_r}
  SFFloat    wheelBase    {wheel_base}
]

{{
  Robot {{
    name "{name}"
    children [
      DEF CHASSIS Solid {{
        translation IS translation
        rotation IS rotation
        children [
          DEF CHASSIS_SHAPE Shape {{
            appearance PBRAppearance {{
              baseColor 0.3 0.3 0.3
              roughness 0.8
              metalness 0.1
            }}
            geometry Box {{
              size 0.1 0.14 0.04
            }}
          }}
        ]
        name "chassis"
      }}

      DEF WHEEL_0 Solid {{
        translation 0 {-wheel_base / 2:.4f} {-wheel_r:.4f}
        children [
          DEF WHEEL_0_SHAPE Shape {{
            appearance PBRAppearance {{
              baseColor 0.1 0.1 0.1
              roughness 0.5
              metalness 0.3
            }}
            geometry Cylinder {{
              radius {wheel_r}
              height 0.02
            }}
          }}
        ]
        name "wheel_0"
      }}

      DEF WHEEL_1 Solid {{
        translation 0 {wheel_base / 2:.4f} {-wheel_r:.4f}
        children [
          DEF WHEEL_1_SHAPE Shape {{
            appearance PBRAppearance {{
              baseColor 0.1 0.1 0.1
              roughness 0.5
              metalness 0.3
            }}
            geometry Cylinder {{
              radius {wheel_r}
              height 0.02
            }}
          }}
        ]
        name "wheel_1"
      }}
    ]

    controller "differential_drive"
    name "{name}"
  }}
}}
"""
    return SimExport(
        format="webots",
        filename=f"{name}.proto",
        content=content,
        description="Webots PROTO robot file",
        size_bytes=len(content.encode()),
    )


def generate_simulation_files(config: dict, components: list | None = None) -> dict:
    """Generate all simulation export formats."""
    urdf = generate_urdf(config, components)
    sdf = generate_sdf(config)
    gazebo_launch = generate_gazebo_launch(config)
    webots = generate_webots_proto(config)

    return {
        "files": [urdf.to_dict(), sdf.to_dict(), gazebo_launch.to_dict(), webots.to_dict()],
        "summary": {
            "formats": ["URDF", "SDF", "Gazebo Launch", "Webots PROTO"],
            "total_size_kb": round(
                (urdf.size_bytes + sdf.size_bytes + gazebo_launch.size_bytes + webots.size_bytes) / 1024, 1
            ),
            "robot_name": config.get("name", "robot"),
            "robot_type": config.get("robotType", "diff_drive"),
        },
    }
