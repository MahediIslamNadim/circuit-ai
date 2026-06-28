"""Firmware Generation Engine — Arduino, ESP-IDF, micro-ROS, ROS 2.

Generates complete firmware code for robotics systems:
  - Differential drive motor controllers (Arduino/ESP-IDF)
  - micro-ROS nodes (sensor publishers, motor subscribers, odometry)
  - ROS 2 launch files, URDF models, Nav2 config
"""
import json
from typing import Optional


# ── Robot configuration input ──────────────────────────────────────────────

class RobotConfig:
    def __init__(self, robot_type: str = "differential",
                 mcu: str = "ESP32", wheel_radius_mm: float = 32.5,
                 wheelbase_mm: float = 160.0, max_rpm: float = 130.0,
                 encoder_cpr: int = 0, imu_model: str = "",
                 sensors: Optional[list[str]] = None,
                 ros_version: str = "micro_ros",
                 motor_driver: str = "DRV8833",
                 battery_cells: int = 2,
                 motor_count: int = 2,
                 motor_current_a: float = 2.0,
                 has_imu: bool = True,
                 has_encoders: bool = True,
                 servo_count: int = 0,
                 voltage: float = 12.0):
        self.robot_type = robot_type
        self.mcu = mcu
        self.wheel_radius_mm = wheel_radius_mm
        self.wheelbase_mm = wheelbase_mm
        self.max_rpm = max_rpm
        self.encoder_cpr = encoder_cpr
        self.imu_model = imu_model
        self.sensors = sensors or []
        self.ros_version = ros_version
        self.motor_driver = motor_driver
        self.battery_cells = battery_cells
        self.motor_count = motor_count
        self.motor_current_a = motor_current_a
        self.has_imu = has_imu
        self.has_encoders = has_encoders
        self.servo_count = servo_count
        self.voltage = voltage


# ── Template functions ─────────────────────────────────────────────────────

def _gen_arduino_diff_drive(cfg: RobotConfig) -> str:
    """Generate Arduino differential drive motor controller with optional encoder + IMU."""
    has_encoders = cfg.encoder_cpr > 0
    has_imu = bool(cfg.imu_model)
    enc_dec = f"const float WHEEL_CIRCUM_MM = 2.0 * PI * {cfg.wheel_radius_mm}; // mm/rev"
    max_rpm_line = f"const float MAX_RPM = {cfg.max_rpm};"
    enc_line = f"const int ENCODER_CPR = {cfg.encoder_cpr}; // pulses per revolution"

    NL = chr(10)  # newline char for f-string expressions

    enc_code = ""
    enc_pins_code = ""
    enc_setup_code = ""
    enc_loop_code = ""
    if has_encoders:
        enc_code = (
            "volatile long encLeft = 0, encRight = 0;" + NL
            + "void encLeftISR() { encLeft++; }" + NL
            + "void encRightISR() { encRight++; }" + NL
            + "" + NL
            + "float readRPM(volatile long &count, unsigned long dt_ms) {" + NL
            + "  long c = count; count = 0;" + NL
            + "  float revs = (float)c / ENCODER_CPR;" + NL
            + "  return (revs / (dt_ms / 60000.0));" + NL
            + "}" + NL
            + "" + NL
            + "float readSpeed(volatile long &count, unsigned long dt_ms) {" + NL
            + "  long c = count; count = 0;" + NL
            + "  float revs = (float)c / ENCODER_CPR;" + NL
            + "  return (revs * WHEEL_CIRCUM_MM) / (dt_ms / 1000.0);" + NL
            + "}" + NL
        )
        enc_pins_code = (
            f"const int ENCODER_LEFT_A = 34;{NL}"
            + f"const int ENCODER_LEFT_B = 35;{NL}"
            + f"const int ENCODER_RIGHT_A = 36;{NL}"
            + f"const int ENCODER_RIGHT_B = 39;{NL}"
        )
        enc_setup_code = (
            f"pinMode(ENCODER_LEFT_A, INPUT_PULLUP);{NL}"
            + f"  pinMode(ENCODER_RIGHT_A, INPUT_PULLUP);{NL}"
            + "  attachInterrupt(digitalPinToInterrupt(ENCODER_LEFT_A), encLeftISR, RISING);" + NL
            + "  attachInterrupt(digitalPinToInterrupt(ENCODER_RIGHT_A), encRightISR, RISING);" + NL
        )
        enc_loop_code = (
            "unsigned long dt_ms = 100;" + NL
            + f"  float rpmL = readRPM(encLeft, dt_ms);{NL}"
            + f"  float rpmR = readRPM(encRight, dt_ms);{NL}"
            + f"  float speedL = readSpeed(encLeft, dt_ms);{NL}"
            + f"  float speedR = readSpeed(encRight, dt_ms);{NL}"
            + '  Serial.printf("ODOM: L=%.2fmm/s R=%.2fmm/s' + NL + '", speedL, speedR);' + NL
        )

    imu_code = ""
    imu_setup_code = ""
    imu_loop_code = ""
    if has_imu:
        if "BNO" in cfg.imu_model:
            imu_code = (
                "#include <Adafruit_BNO055.h>" + NL
                + "#include <Adafruit_Sensor.h>" + NL
                + "Adafruit_BNO055 bno = Adafruit_BNO055(-1, 0x28);" + NL
                + "imu::Quaternion quat;" + NL
                + "imu::Vector<3> euler;" + NL
            )
            imu_setup_code = 'if (!bno.begin()) { Serial.println("BNO055 not found"); }' + NL
            imu_loop_code = (
                'if (bno.begin()) { quat = bno.getQuat(); euler = bno.getEuler();'
                + ' Serial.printf("IMU: qw=%.3f qx=%.3f qy=%.3f qz=%.3f' + NL + '",'
                + ' quat.w(), quat.x(), quat.y(), quat.z()); delay(100); }' + NL
            )
        else:
            imu_code = (
                "#include <MPU6050_tockn.h>" + NL
                + "MPU6050 mpu(Wire);" + NL
                + "float accelX, accelY, accelZ, gyroX, gyroY, gyroZ;" + NL
            )
            imu_setup_code = "mpu.begin(); mpu.calcGyroOffsets(true);" + NL
            imu_loop_code = ""

    sen_code = ""
    sonar_setup_code = ""
    sonar_i = 0
    for s in cfg.sensors:
        if "sonar" in s.lower() or "ultrasonic" in s.lower() or "HC-SR04" in s:
            sonar_i += 1
            pin_t = f"TRIG_PIN_{sonar_i}"
            pin_e = f"ECHO_PIN_{sonar_i}"
            sen_code += f"const int {pin_t} = {5 + sonar_i * 2}, {pin_e} = {6 + sonar_i * 2};{NL}"
            sen_code += (
                f"float readSonar{sonar_i}() {{"
                + f" digitalWrite({pin_t}, LOW); delayMicroseconds(2);"
                + f" digitalWrite({pin_t}, HIGH); delayMicroseconds(10);"
                + f" digitalWrite({pin_t}, LOW);"
                + f" return pulseIn({pin_e}, HIGH) * 0.034 / 2; }}{NL}"
            )
            sonar_setup_code += f"pinMode({pin_t}, OUTPUT); pinMode({pin_e}, INPUT);{NL}"
        if "tof" in s.lower() or "VL53" in s:
            sen_code += (
                "#include <VL53L1X.h>" + NL
                + "VL53L1X tof;" + NL
            )

    return f"""// {cfg.mcu} — Differential Drive Robot Firmware
// Generated by Circuit AI Robotics Studio
// Robot: {cfg.robot_type}, Driver: {cfg.motor_driver}, ROS: {cfg.ros_version}

#include <Arduino.h>
{imu_code}{sen_code}
// Pin Definitions
const int MOTOR_LEFT_PWM = 5;
const int MOTOR_LEFT_DIR = 18;
const int MOTOR_RIGHT_PWM = 19;
const int MOTOR_RIGHT_DIR = 21;
{enc_pins_code}
// Robot Parameters
{enc_dec}
{max_rpm_line}
{enc_line}
const float WHEELBASE_MM = {cfg.wheelbase_mm};
const float MAX_LIN_SPEED = (MAX_RPM / 60.0) * WHEEL_CIRCUM_MM; // mm/s

// Motor Control
void setMotor(int pwmPin, int dirPin, float speed) {{
  if (speed >= 0) {{
    digitalWrite(dirPin, HIGH);
    analogWrite(pwmPin, (int)(speed * 255));
  }} else {{
    digitalWrite(dirPin, LOW);
    analogWrite(pwmPin, (int)(-speed * 255));
  }}
}}

void setSpeeds(float left, float right) {{
  setMotor(MOTOR_LEFT_PWM, MOTOR_LEFT_DIR, left);
  setMotor(MOTOR_RIGHT_PWM, MOTOR_RIGHT_DIR, right);
}}

void stop() {{ setSpeeds(0, 0); }}

void driveTwist(float linear, float angular) {{
  float left = (linear - angular * WHEELBASE_MM / 2.0) / MAX_LIN_SPEED;
  float right = (linear + angular * WHEELBASE_MM / 2.0) / MAX_LIN_SPEED;
  setSpeeds(constrain(left, -1.0, 1.0), constrain(right, -1.0, 1.0));
}}

void setup() {{
  Serial.begin(115200);
  pinMode(MOTOR_LEFT_PWM, OUTPUT);
  pinMode(MOTOR_LEFT_DIR, OUTPUT);
  pinMode(MOTOR_RIGHT_PWM, OUTPUT);
  pinMode(MOTOR_RIGHT_DIR, OUTPUT);
  {enc_setup_code}  {imu_setup_code}  {sonar_setup_code}  Serial.println("Drive ready. Send linear,angular via Serial.");
}}

void loop() {{
  if (Serial.available() > 0) {{
    String cmd = Serial.readStringUntil('\\n');
    int comma = cmd.indexOf(',');
    if (comma > 0) {{
      float linear = cmd.substring(0, comma).toFloat();
      float angular = cmd.substring(comma + 1).toFloat();
      driveTwist(linear, angular);
    }}
  }}
  {enc_loop_code}  {imu_loop_code}
  delay(50);
}}
"""


def _gen_micro_ros_node(cfg: RobotConfig) -> str:
    """Generate a micro-ROS node for the robot."""
    has_imu = bool(cfg.imu_model)
    has_sonar = any("sonar" in s.lower() or "SR" in s or "ultrasonic" in s.lower() for s in cfg.sensors)
    topics = []
    if has_imu:
        topics.append("  publisher_ = node.create_publisher<sensor_msgs::msg::Imu>(\"imu\", 10);")
    if has_sonar:
        topics.append("  sonar_pub_ = node.create_publisher<sensor_msgs::msg::Range>(\"sonar\", 10);")

    pub_init = "\n".join(topics) or "  // No publishers configured"

    return f"""// micro-ROS Node for {cfg.robot_type} Robot
// Generated by Circuit AI Robotics Studio
// MCU: {cfg.mcu}, ROS 2 via micro-ROS

#include <micro_ros_arduino.h>
#include <rcl/rcl.h>
#include <rclc/rclc.h>
#include <rclc/executor.h>
#include <geometry_msgs/msg/twist.h>
#include <nav_msgs/msg/odometry.h>
{"#include <sensor_msgs/msg/imu.h>" if has_imu else ""}
{"#include <sensor_msgs/msg/range.h>" if has_sonar else ""}

rclc_support_t support;
rcl_node_t node;
rcl_subscription_t twist_sub;
rcl_publisher_t odom_pub;
{"rcl_publisher_t imu_pub;" if has_imu else ""}
{"rcl_publisher_t sonar_pub;" if has_sonar else ""}
rclc_executor_t executor;
geometry_msgs__msg__Twist twist_msg;
nav_msgs__msg__Odometry odom_msg;

// Motor control (from diff drive firmware)
extern void driveTwist(float linear, float angular);
extern void stop();

void twistCallback(const void *msg) {{
  const geometry_msgs__msg__Twist *twist = (const geometry_msgs__msg__Twist *)msg;
  driveTwist(twist->linear.x, twist->angular.z);
}}

void setup() {{
  Serial.begin(115200);
  set_microros_serial_transports(Serial);
  delay(2000);

  rclc_support_init(&support, 0, NULL);
  rclc_node_init_default(&node, "{cfg.mcu}_robot_node", "", &support);
  rclc_subscription_init_default(&twist_sub, &node,
    ROSIDL_GET_MSG_TYPE_SUPPORT(geometry_msgs, msg, Twist), "cmd_vel");
  rclc_publisher_init_default(&odom_pub, &node,
    ROSIDL_GET_MSG_TYPE_SUPPORT(nav_msgs, msg, Odometry), "odom");
{pub_init}
  rclc_executor_init(&executor, &support.context, 1, &allocator);
  rclc_executor_add_subscription(&executor, &twist_sub, &twist_msg, &twistCallback, ON_NEW_DATA);
}}

void loop() {{
  delay(10);
  rclc_executor_spin_some(&executor, RCL_MS_TO_NS(10));
}}
"""


def _gen_ros2_launch(cfg: RobotConfig) -> str:
    """Generate ROS 2 launch file for the robot."""
    return f"""# ROS 2 Launch file for {cfg.robot_type} robot
# Generated by Circuit AI Robotics Studio

from launch import LaunchDescription
from launch_ros.actions import Node
from launch.actions import ExecuteProcess


def generate_launch_description():
    return LaunchDescription([
        Node(
            package='robot_state_publisher',
            executable='robot_state_publisher',
            name='robot_state_publisher',
            output='screen',
            parameters=[{{'robot_description': open('{cfg.robot_type}_robot.urdf').read()}}]
        ),
        Node(
            package='micro_ros_agent',
            executable='micro_ros_agent',
            name='micro_ros_agent',
            arguments=['serial', '--dev', '/dev/ttyUSB0', '-b', '115200']
        ),
        Node(
            package='teleop_twist_keyboard',
            executable='teleop_twist_keyboard',
            name='teleop_twist_keyboard',
            prefix='xterm -e',
            output='screen'
        ),
    ])
"""


def _gen_urdf(cfg: RobotConfig) -> str:
    """Generate URDF robot model."""
    wheel_r = cfg.wheel_radius_mm / 1000.0
    wheelbase = cfg.wheelbase_mm / 1000.0
    return f"""<?xml version="1.0" encoding="utf-8"?>
<!-- URDF model for {cfg.robot_type} robot -->
<!-- Generated by Circuit AI Robotics Studio -->
<robot name="{cfg.robot_type}_robot">
  <link name="base_link">
    <visual>
      <geometry><box size="0.2 0.15 0.05"/></geometry>
      <material name="blue"><color rgba="0.2 0.2 0.8 1.0"/></material>
    </visual>
  </link>
  <link name="left_wheel">
    <visual>
      <geometry><cylinder radius="{wheel_r}" length="0.025"/></geometry>
      <material name="black"><color rgba="0.1 0.1 0.1 1.0"/></material>
    </visual>
  </link>
  <link name="right_wheel">
    <visual>
      <geometry><cylinder radius="{wheel_r}" length="0.025"/></geometry>
      <material name="black"><color rgba="0.1 0.1 0.1 1.0"/></material>
    </visual>
  </link>
  <joint name="left_wheel_joint" type="continuous">
    <parent link="base_link"/>
    <child link="left_wheel"/>
    <origin xyz="0 {wheelbase/2} 0" rpy="-1.57 0 0"/>
    <axis xyz="0 0 1"/>
  </joint>
  <joint name="right_wheel_joint" type="continuous">
    <parent link="base_link"/>
    <child link="right_wheel"/>
    <origin xyz="0 {-wheelbase/2} 0" rpy="-1.57 0 0"/>
    <axis xyz="0 0 1"/>
  </joint>
</robot>
"""


# ── Public API ─────────────────────────────────────────────────────────────

def generate_firmware(cfg: RobotConfig, format: str = "arduino") -> str:
    """Generate complete firmware for a robot configuration.

    Args:
        cfg: Robot configuration parameters
        format: 'arduino', 'microros', 'ros2_launch', 'urdf'

    Returns:
        Generated firmware code as a string.
    """
    if format == "arduino":
        return _gen_arduino_diff_drive(cfg)
    elif format == "microros":
        return _gen_micro_ros_node(cfg)
    elif format == "ros2_launch":
        return _gen_ros2_launch(cfg)
    elif format == "urdf":
        return _gen_urdf(cfg)
    else:
        return f"// Unknown format: {format}"


def generate_all_firmware(cfg: RobotConfig) -> dict[str, str]:
    """Generate all firmware files for a robot configuration.

    Returns:
        {"drive_controller.ino": str, "micro_ros_node.cpp": str,
         "ros2_launch.launch.py": str, "robot.urdf": str}
    """
    return {
        "drive_controller.ino": generate_firmware(cfg, "arduino"),
        "micro_ros_node.cpp": generate_firmware(cfg, "microros"),
        "ros2_launch.launch.py": generate_firmware(cfg, "ros2_launch"),
        "robot.urdf": generate_firmware(cfg, "urdf"),
    }
