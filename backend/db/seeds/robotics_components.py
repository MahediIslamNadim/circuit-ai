"""Robotics component seed data — 40+ motors, drivers, IMUs, sensors, ROS controllers."""
from typing import Any


def _comp(part_number: str, manufacturer: str, category: str, package: str,
          voltage_min: float, voltage_max: float, current_max: float,
          footprint: str, price: float, stock: int, description: str,
          specs: dict[str, Any], datasheet_url: str = "") -> dict[str, Any]:
    import json
    return {
        "part_number": part_number, "manufacturer": manufacturer,
        "category": category, "package": package,
        "voltage_min": voltage_min, "voltage_max": voltage_max,
        "current_max": current_max, "footprint": footprint,
        "datasheet_url": datasheet_url, "description": description,
        "specs": json.dumps(specs), "price": price, "stock": stock,
    }


ROBOTICS_COMPONENTS = [
    # ── Brushed DC Motors ──────────────────────────────────────────
    _comp("Pololu-37D-30-1", "Pololu", "motor", "37D-30",
          6.0, 24.0, 1600.0, "37D-30", 24.95, 500,
          "37D mm metal gearmotor, 30:1 gearbox, 130 RPM @ 12V no-load, 0.7A free run, 3A stall",
          {"type": "brushed_dc", "ratio": "30:1", "no_load_speed_rpm": 130,
           "stall_torque_kgcm": 4.5, "shaft_diameter_mm": 4, "encoder": False},
          "https://www.pololu.com/product/4752"),
    _comp("Pololu-37D-100-1", "Pololu", "motor", "37D-100",
          6.0, 24.0, 600.0, "37D-100", 24.95, 500,
          "37D mm metal gearmotor, 100:1 gearbox, 38 RPM @ 12V no-load, 0.22A free run, 1.6A stall",
          {"type": "brushed_dc", "ratio": "100:1", "no_load_speed_rpm": 38,
           "stall_torque_kgcm": 11.0, "shaft_diameter_mm": 4, "encoder": False},
          "https://www.pololu.com/product/4757"),
    _comp("Mabuchi-RS-540", "Mabuchi", "motor", "RS-540",
          4.8, 7.2, 5000.0, "RS-540", 5.50, 10000,
          "RS-540 brushed DC motor, 21000 RPM @ 7.2V no-load, 5A stall, for RC cars",
          {"type": "brushed_dc", "no_load_speed_rpm": 21000,
           "stall_current_a": 5.0, "shaft_diameter_mm": 3.175},
          "https://www.mabuchi-motor.co.jp/en/products/"),

    # ── Brushless Motors ──────────────────────────────────────────
    _comp("T-Motor-F2204-2300KV", "T-Motor", "motor", "2204",
          7.4, 14.8, 12000.0, "2204-16mm", 14.99, 2000,
          "2204 brushless motor, 2300KV, 12A max, 130g thrust @ 3S, for racing drones",
          {"type": "brushless", "kv": 2300, "max_current_a": 12,
           "max_thrust_g": 130, "weight_g": 28, "prop_sizes": "5x4.5"},
          "https://uav-en.tmotor.com/"),
    _comp("DJI-Snipes-V2-2004", "DJI", "motor", "2004",
          11.1, 14.8, 15000.0, "2004-14mm", 19.99, 1000,
          "DJI Snipes V2 2004, 2800KV, 15A, for CineWhoop/CineLog drones",
          {"type": "brushless", "kv": 2800, "max_current_a": 15,
           "max_thrust_g": 160, "weight_g": 22},
          "https://www.dji.com/"),

    # ── Stepper Motors ────────────────────────────────────────────
    _comp("NEMA17-42SHD0017", "MOONS'", "motor", "NEMA-17",
          2.8, 4.0, 1700.0, "NEMA17-42mm", 12.00, 5000,
          "NEMA 17 bipolar stepper, 1.8 step, 0.44 Nm holding torque, 1.7A/phase",
          {"type": "stepper", "step_angle": 1.8, "holding_torque_nm": 0.44,
           "current_per_phase_a": 1.7, "phases": 2, "rotor_inertia_gcm2": 68},
          "https://www.moonsindustries.com/"),
    _comp("NEMA14-35SHD0001", "MOONS'", "motor", "NEMA-14",
          2.0, 4.0, 1200.0, "NEMA14-35mm", 9.00, 3000,
          "NEMA 14 bipolar stepper, 1.8 step, 0.17 Nm holding torque, 1.2A/phase",
          {"type": "stepper", "step_angle": 1.8, "holding_torque_nm": 0.17,
           "current_per_phase_a": 1.2, "phases": 2},
          "https://www.moonsindustries.com/"),

    # ── Servos ────────────────────────────────────────────────────
    _comp("SG90-Micro-Servo", "Tower Pro", "motor", "SG90",
          4.8, 6.0, 750.0, "SG90-23x12mm", 2.50, 50000,
          "9g micro servo, 1.8 kg-cm @ 4.8V, 0.12s/60deg, PWM 50Hz",
          {"type": "servo", "torque_kgcm": 1.8, "speed_s_60deg": 0.12,
           "weight_g": 9, "pwm_freq_hz": 50, "pwm_range_us": "500-2500"},
          "https://www.towerpro.com.tw/"),
    _comp("MG996R-Servo", "Tower Pro", "motor", "MG996R",
          4.8, 7.2, 2500.0, "MG996R-40x19mm", 8.99, 20000,
          "55g metal gear servo, 10 kg-cm @ 6V, 0.17s/60deg, dual ball bearing",
          {"type": "servo", "torque_kgcm": 10.0, "speed_s_60deg": 0.17,
           "weight_g": 55, "gear_material": "metal", "pwm_freq_hz": 50},
          "https://www.towerpro.com.tw/"),
    _comp("Dynamixel-XL430-W250", "Robotis", "motor", "XL-430",
          6.5, 12.0, 1500.0, "XL-430-46x33mm", 49.00, 1000,
          "Dynamixel XL-430 smart servo, 2.5 Nm, position/speed/current control, daisy-chain TTL",
          {"type": "smart_servo", "torque_nm": 2.5, "speed_rpm": 48,
           "resolution": "4096 steps/rev", "communication": "DXL 2.0 TTL",
           "feedback": "position,speed,load,temperature"},
          "https://www.robotis.us/dynamixel-xl430-w250-t/"),
    _comp("Dynamixel-XM540-W270", "Robotis", "motor", "XM-540",
          10.0, 14.8, 4200.0, "XM-540-54x33mm", 89.00, 500,
          "Dynamixel XM540-W270-R, 4.1 Nm, high-torque smart actuator, TTL/RS485",
          {"type": "smart_servo", "torque_nm": 4.1, "speed_rpm": 37,
           "resolution": "4096 steps/rev", "communication": "DXL 2.0 TTL/RS485",
           "feedback": "position,speed,load,temperature,voltage"},
          "https://www.robotis.us/dynamixel-xm540-w270-t/"),

    # ── Motor Drivers ─────────────────────────────────────────────
    _comp("DRV8833", "Texas Instruments", "motor_driver", "QFN-16",
          2.7, 10.8, 1500.0, "QFN-16 (3x3mm)", 1.50, 50000,
          "Dual H-bridge motor driver, 1.5A/channel, PWM, current limiting, fault protection",
          {"channels": 2, "current_per_channel_a": 1.5,
           "r_ds_on_ohms": 0.7, "protection": "ocp,tsd,uvlo", "interface": "PWM"},
          "https://www.ti.com/product/DRV8833"),
    _comp("TB6612FNG", "Toshiba", "motor_driver", "SSOP-24",
          4.5, 13.5, 2000.0, "SSOP-24", 3.50, 10000,
          "Dual H-bridge motor driver, 1.2A/ch continuous, 3.2A peak, standby",
          {"channels": 2, "current_per_channel_a": 1.2, "peak_current_a": 3.2,
           "r_ds_on_ohms": 0.4, "interface": "PWM,standby"},
          "https://toshiba.semicon-storage.com/"),
    _comp("BTS7960", "Infineon", "motor_driver", "TO-263-7",
          5.5, 27.6, 10000.0, "TO-263-7", 6.00, 5000,
          "High-current H-bridge, 10A continuous, 43A peak, PWM up to 25kHz, OCP",
          {"channels": 1, "current_continuous_a": 10, "peak_current_a": 43,
           "r_ds_on_mohms": 16, "pwm_freq_max_khz": 25, "protection": "ocp,tsd"},
          "https://www.infineon.com/cms/en/product/power/motor-control-ics/"),

    # ── Stepper Drivers ──────────────────────────────────────────
    _comp("TMC2209", "Trinamic", "motor_driver", "QFN-28",
          4.75, 29.0, 2000.0, "QFN-28 (5x5mm)", 4.00, 10000,
          "Stepper driver with StealthChop2, StallGuard4, 1/256 microstep, UART",
          {"type": "stepper_driver", "r_ds_on_mohms": 300,
           "microstepping": "1/256", "features": "StealthChop2,StallGuard4,CoolStep",
           "interface": "STEP/DIR,UART"},
          "https://www.trinamic.com/products/integrated-circuits/details/tmc2209/"),
    _comp("TMC5160", "Trinamic", "motor_driver", "QFN-56",
          8.0, 60.0, 20000.0, "QFN-56 (8x8mm)", 12.00, 5000,
          "High-power stepper driver, 20A, 1/256 microstep, SPI, motion controller on-chip",
          {"type": "stepper_driver", "r_ds_on_mohms": 75,
           "microstepping": "1/256", "features": "StealthChop2,StallGuard4,ChopSync",
           "interface": "STEP/DIR,SPI"},
          "https://www.trinamic.com/products/integrated-circuits/details/tmc5160/"),

    # ── IMUs ──────────────────────────────────────────────────────
    _comp("BNO055", "Bosch", "imu", "LGA-28",
          2.4, 3.6, 12.0, "LGA-28 (5.2x3.8mm)", 10.00, 10000,
          "9-axis IMU with onboard sensor fusion (quaternion/euler/linear accel) at 100Hz",
          {"accel_range": "16g", "gyro_range": "2000dps",
           "fusion_output": "quaternion,euler,linear_accel",
           "output_rate_hz": 100, "interface": "I2C"},
          "https://www.bosch-sensortec.com/products/smart-sensors/bno055/"),
    _comp("ICM-20948", "TDK InvenSense", "imu", "QFN-24",
          1.71, 3.6, 3.0, "QFN-24 (3x3mm)", 7.50, 8000,
          "9-axis IMU: accel+gyro+magnetometer, 20-bit accel, SPI/I2C, FIFO, low power",
          {"gyro_range": "2000dps", "accel_range": "16g",
           "interface": "SPI/I2C", "fifo": "4096 bytes", "low_power": True},
          "https://invensense.tdk.com/products/motion-tracking/9-axis/icm-20948/"),

    # ── Distance Sensors ──────────────────────────────────────────
    _comp("VL53L1X", "STMicroelectronics", "sensor", "LGA-12",
          2.6, 3.5, 20.0, "LGA-12 (4.9x2.5mm)", 4.50, 20000,
          "Time-of-Flight ranging sensor, 4m range, 50Hz, I2C, +/-1% accuracy, 940nm VCSEL",
          {"type": "tof", "max_range_m": 4.0, "accuracy_mm": 10,
           "update_rate_hz": 50, "interface": "I2C", "field_of_view_deg": 27},
          "https://www.st.com/en/imaging-and-photonics-solutions/vl53l1x.html"),
    _comp("TFmini-S", "Benewake", "sensor", "TFmini-S",
          5.0, 5.0, 120.0, "TFmini-S (42x15mm)", 19.99, 5000,
          "Single-point lidar, 12m range, 100Hz, UART/I2C, +/-1cm accuracy, 905nm",
          {"type": "lidar", "max_range_m": 12, "accuracy_cm": 1,
           "update_rate_hz": 100, "interface": "UART,I2C",
           "wavelength_nm": 905, "weight_g": 12},
          "https://en.benewake.com/"),
    _comp("HC-SR04", "Cytron", "sensor", "HC-SR04",
          5.0, 5.0, 15.0, "HC-SR04 (45x20mm)", 1.50, 100000,
          "Ultrasonic distance sensor, 2cm-4m range, +/-3mm accuracy, 40kHz, GPIO trigger/echo",
          {"type": "ultrasonic", "min_range_cm": 2, "max_range_cm": 400,
           "accuracy_mm": 3, "frequency_khz": 40,
           "interface": "GPIO (trigger/echo)", "beam_angle_deg": 15},
          "https://www.cytron.io/"),

    # ── Encoders ──────────────────────────────────────────────────
    _comp("AS5600", "ams OSRAM", "sensor", "SOIC-8",
          3.0, 5.5, 6.0, "SOIC-8", 2.50, 30000,
          "Magnetic rotary encoder, 12-bit, 0-360 deg, I2C/PWM output, programmable start/stop",
          {"type": "magnetic_encoder", "resolution_bits": 12,
           "interface": "I2C,PWM", "magnet_type": "diametric", "max_rpm": 10000},
          "https://ams.com/as5600"),

    # ── Power Management ──────────────────────────────────────────
    _comp("INA219", "Texas Instruments", "current_sensor", "SOT-23-8",
          3.0, 5.5, 1.0, "SOT-23-8", 1.50, 50000,
          "Zero-drift bidirectional current sensor, I2C, +/-1% accuracy, 0.1 ohm shunt",
          {"resolution": "12-bit ADC", "accuracy": "1%",
           "max_voltage_v": 26, "interface": "I2C", "addresses": "0x40-0x4F"},
          "https://www.ti.com/product/INA219"),
    _comp("LM2596", "Texas Instruments", "regulator", "TO-263-5",
          4.5, 40.0, 3000.0, "TO-263-5", 2.00, 50000,
          "Step-down switching regulator, 3A, adjustable output 1.2-37V, 150kHz, >90% efficiency",
          {"type": "buck", "max_current_a": 3, "switch_freq_khz": 150,
           "efficiency": "up to 92%", "output_adjustable": True},
          "https://www.ti.com/product/LM2596"),

    # ── ROS / Micro-ROS Controllers ────────────────────────────────
    _comp("Teensy-4.1", "PJRC", "mcu", "DIP-40",
          3.3, 5.5, 200.0, "DIP-40-55mm", 32.00, 5000,
          "ARM Cortex-M7 at 600MHz, 2MB Flash, 1MB RAM, USB host, micro-ROS capable",
          {"core": "Cortex-M7", "speed_mhz": 600, "flash_mb": 2, "ram_mb": 1,
           "peripherals": "SPI,I2C,UART,CAN,USB,Ethernet", "micro_ros": True},
          "https://www.pjrc.com/teensy/teensy41.html"),
    _comp("Raspberry-Pi-Pico-W", "Raspberry Pi", "mcu", "DIP-40",
          1.8, 5.5, 100.0, "DIP-40-51mm", 6.00, 100000,
          "Dual-core RP2040 + WiFi (CYW43439), 264KB RAM, 16MB Flash, micro-ROS capable",
          {"core": "Cortex-M0+", "speed_mhz": 133, "ram_kb": 264,
           "wifi": "802.11 b/g/n", "peripherals": "SPI,I2C,UART,ADC,PIO",
           "micro_ros": True},
          "https://www.raspberrypi.com/products/raspberry-pi-pico/"),
]


def seed_robotics_components():
    """Insert robotics components into the database."""
    from db import get_db
    conn = get_db()
    count = 0
    for comp in ROBOTICS_COMPONENTS:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO components
                (part_number, manufacturer, category, package, voltage_min, voltage_max,
                 current_max, footprint, datasheet_url, description, specs, price, stock)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                comp["part_number"], comp["manufacturer"], comp["category"],
                comp["package"], comp["voltage_min"], comp["voltage_max"],
                comp["current_max"], comp["footprint"], comp["datasheet_url"],
                comp["description"], comp["specs"], comp["price"], comp["stock"],
            ))
            count += 1
        except Exception as e:
            print(f"[ROBOTICS SEED] Error inserting {comp['part_number']}: {e}")
    conn.commit()
    print(f"[ROBOTICS SEED] Inserted {count}/{len(ROBOTICS_COMPONENTS)} components")
    return count


if __name__ == "__main__":
    seed_robotics_components()
