# Agentic Robotics Studio — Conversion Plan

> Transform Circuit AI (hardware EDA copilot) → **Agentic Robotics Studio**:
> a multi-agent platform that designs, simulates, and deploys complete robotics systems
> from natural language — hardware (PCBs/schematics), firmware (ROS 2 nodes), and
> system integration (kinematics, control, sensor fusion) — all in one studio.

---

## Vision

```
User: "Build a 4-wheeled differential-drive robot with IMU, ultrasonic sensors,
       ESP32 control, and ROS 2 Nav2"

Agentic Robotics Studio:
  ├── 🤖 Architect Agent   → decomposes into: power system, drive train,
  │                          sensing, control, communication subsystems
  ├── 🔧 Hardware Agent    → selects motors, drivers, MCU, sensors, regulator
  │                          → generates schematic + PCB + BOM + Gerber
  ├── ⚙️  Firmware Agent   → generates ESP32 Arduino/ESP-IDF firmware with
  │                          ROS 2 (micro-ROS) nodes for each subsystem
  ├── 📐 Mechanics Agent   → generates 3D printable part models (STEP/STL),
  │                          calculates kinematics, torque, and stress
  ├── 🧪 Simulation Agent  → creates Webots/Gazebo world + robot URDF/SDF
  ├── 🔄 Integration Agent → generates wiring harness, assembly guide, test plan
  └── 👁️  Critic Agent      → reviews all outputs for consistency, power budget,
                               signal integrity, and safety
```

---

## Phase 0: Foundation — Robotics Domain Expansion (Weeks 1-3)

### 0.1 Robotics Component Database
- **100+ robotics-specific components** with full specs:
  - **Motors**: Brushed DC (Pololu, Mabuchi), Brushless (T-Motor, DJI), Stepper (NEMA 8/11/14/17/23), Servo (SG90, MG996R, Dynamixel)
  - **Motor Drivers**: L298N, DRV8833, TB6612FNG, BTS7960, A4950, TMC2209, TMC5160, STSPIN32F0
  - **IMUs**: MPU6050, ICM-42688, BMI088, BNO055 (with fusion), ICM-20948
  - **Distance Sensors**: VL53L1X (ToF), HC-SR04 (ultrasonic), TFmini (lidar), TF-Luna
  - **Encoders**: AS5600 (magnetic), AMT102 (capacitive), LS7366 (quadrature counter)
  - **ROS controllers**: ESP32 (micro-ROS), Teensy 4.1, Raspberry Pi Pico W, STM32 with ROS
  - **Power**: 3S/4S/6S LiPo protection, voltage dividers, INA219 current sense, BEC
- **Package/Footprint catalog** matching each component

### 0.2 Robotics Circuit Reasoners (in `circuit_reasoning.py`)
- `design_differential_drive(motor_type, wheel_radius, max_speed) → SubCircuit`
- `design_stepper_drive(nema_size, microstepping, holding_torque) → SubCircuit`
- `design_servo_controller(servo_count, pwm_frequency) → SubCircuit`
- `design_encoder_interface(encoder_type, resolution) → SubCircuit`
- `design_power_distribution(battery_cells, rail_voltages, total_current) → SubCircuit`
- `design_sensor_array(sensor_types[], i2c_addresses[]) → SubCircuit`
- `design_ros_interface(mcu_type, communication_protocol) → SubCircuit`

### 0.3 Firmware Generation Engine
- **New service**: `backend/app/services/firmware_gen.py`
  - Micro-ROS node generation (publishers, subscribers, services)
  - Arduino/ESP-IDF sketch generation for motor control
  - ROS 2 launch file generation
  - Sensor driver templates (IMU, sonar, encoder, lidar)
- **Template system**: parameterized Jinja2 templates for:
  - `robot_base.ino.cpp` — differential drive controller
  - `sensor_node.cpp` — ROS 2 sensor publisher
  - `motor_driver.py` — Python ROS 2 motor controller
  - `teleop_twist_keyboard` configuration
  - `nav2_params.yaml` — Nav2 configuration

### 0.4 Database Extension
```sql
-- Robotics-specific tables
robotics_components (id, part_number, subcategory, robot_role,
                     torque_nm, speed_rpm, resolution_cpr, ...)
robot_designs (id, project_id, robot_type, wheel_config,
               kinematics_json, ros_version, firmware_target)
robot_subassemblies (id, robot_design_id, subsystem, ...)
```

---

## Phase 1: Multi-Agent Orchestration (Weeks 4-6)

### 1.1 Agent Runtime — HarnessOS Activation
Wire the existing HarnessOS (task/lease/checkpoint/memory tables) into the main pipeline:
- **AgentWorker** — base class with: `run(task)`, `checkpoint(state)`, `emit(event)`, `lease(ttl)`, `publish(artifact)`
- **PlannerAgent** — decomposes user prompt into task DAG with dependencies
- **SupervisorAgent** — monitors agent progress, handles failures, re-routes work
- **AgentRegistry** — dynamic discovery via `GET /api/v2/agents` endpoint

### 1.2 True Parallel Execution
```python
# Instead of sequential: A → B → C → D
# Parallel DAG with dependencies:
tasks = await planner.decompose(prompt)
results = {}
while tasks:
    ready = [t for t in tasks if all(dep in results for dep in t.depends_on)]
    batch = await asyncio.gather(*[agent.run(t) for t in ready])
    for t, r in zip(ready, batch):
        results[t.id] = r
        tasks.remove(t)
```

### 1.3 Agent Communication Bus
- **PostgreSQL LISTEN/NOTIFY** or **Redis Pub/Sub** channel per project
- Message types: `task.assigned`, `task.completed`, `artifact.published`, `review.requested`, `review.completed`
- Each agent subscribes to relevant channels
- WebSocket bridge (`/ws/v2/projects/{id}`) for frontend real-time updates

### 1.4 Agent Memory System
- **Short-term**: conversation history (existing, extend to 50 turns)
- **Long-term**: HarnessOS `harness_memory_links` table, indexed by project + agent
- **Design decisions log**: every component choice, connection, and rationale stored for later review
- **Learning loop**: feedback from user corrections → update agent prompts/weights

### 1.5 Critic/Reviewer Loop
- After each agent completes → output passed to **CriticAgent**
- Critic checks: consistency with requirements, power budget, voltage levels, pin conflicts, timing
- If issues found → task sent back to agent with annotated feedback
- Max 3 review cycles before human escalation

### API Changes
```
POST /api/v5/generate         → New parallel pipeline
GET  /api/v5/pipeline/stream  → SSE stream of agent progress
POST /api/v5/agents/{id}/feedback  → Human feedback injection
GET  /api/v5/agents/memory    → Query agent long-term memory
```

---

## Phase 2: Robotics Studio UX (Weeks 7-9)

### 2.1 Robot Configurator Wizard
- New page: `/robot` — step-by-step robot designer
  - **Step 1**: Robot type (wheeled, tracked, legged, drone, arm, boat)
  - **Step 2**: Drive configuration (differential, ackermann, mecanum, omni, holonomic)
  - **Step 3**: Sensor suite (IMU, lidar, sonar, camera, GPS, encoder, bumper)
  - **Step 4**: Computation (ESP32, Teensy, RPi, STM32, Jetson Nano, combination)
  - **Step 5**: ROS version (ROS 1, ROS 2 Humble, ROS 2 Jazzy, micro-ROS)
  - **Step 6**: Power budget (battery, regulator, consumption estimate)
- Generates design requirements JSON → passes to agent pipeline

### 2.2 Kinematics Visualizer
- **3D robot preview** with:
  - Differential drive kinematics model
  - Wheel placement visualization
  - Turning radius animation
  - Motor torque/speed calculator slider
  - Battery life estimator
- Canvas overlay showing: wheelbase, track width, center of mass, ground clearance

### 2.3 Wiring Harness Generator
- Auto-generates wiring diagram from connection graph
- Color-coded wire types (power=red, ground=black, signal=blue, I2C=yellow)
- Wire gauge calculator based on current per trace
- Connector selection guide (JST, Dupont, Molex, XT60, screw terminals)
- Printable PDF wiring guide

### 2.4 Firmware Dashboard
- Code viewer with ROS 2 node links
- `ros2 topic list` / `ros2 service list` preview
- Pin mapping table (MCU pin → physical wire → robot subsystem)
- Compile/upload simulation button (via Arduino CLI or PlatformIO)
- Serial monitor in-browser for debugging

### 2.5 Robot Design Dashboard
- **Left Dock** redesign:
  - Robot spec overview (type, weight, battery life, max speed)
  - Subsystem tree (power, drive, sensing, control, communication)
  - Component list with status (selected, reviewed, ordered)
  - Firmware nodes status
- **Center Canvas**:
  - Tab: Robot Configurator (3D preview + kinematics)
  - Tab: Schematic (existing)
  - Tab: PCB (existing)
  - Tab: Wiring Harness (new)
  - Tab: Firmware (code + pin mapping)
  - Tab: Simulation (Gazebo/Webots export)
- **Right Dock** expanded:
  - Assistant → Copilot → Inspector + Build Planner + Deployment

### Frontend Components (new)
```
frontend/src/components/robot/
├── RobotWizard.tsx              # 6-step robot configurator wizard
├── RobotPreview3D.tsx           # Three.js 3D robot kinematics viewer
├── KinematicsCalculator.tsx     # Real-time diff-drive / ackermann math
├── WiringHarnessView.tsx        # Auto-generated wiring diagram
├── FirmwareDashboard.tsx        # Code viewer + ROS node explorer
├── PinMappingTable.tsx          # MCU pin ↔ subsystem mapping
├── BatteryCalculator.tsx        # Power budget + battery life estimator
├── MotorTorqueChart.tsx         # Interactive torque/speed curves
└── SubsystemTree.tsx            # Hierarchical robot subsystems
```

---

## Phase 3: Simulation & Verification (Weeks 10-12)

### 3.1 Robot Simulation Export
- **Gazebo**:
  - URDF/SDF robot model generator from robot config
  - World file with obstacle layout
  - Launch file for spawning robot + sensors
  - Controller configuration (diff_drive_controller, joint_state_publisher)
- **Webots**:
  - `.wbt` world file generation
  - Proto robot definition
  - Supervisor controller for automated testing
- **MuJoCo**:
  - MJCF model from robot kinematics
  - Actuator and sensor definitions

### 3.2 Circuit Simulation (SPICE)
- **NGSPICE/PySpice** integration:
  - Netlist → SPICE deck converter
  - Transient analysis (step response, switching noise)
  - DC sweep (motor current draw)
  - AC analysis (sensor filter response)
- **Result visualization**: waveform plots in frontend

### 3.3 Hardware-in-Loop Test
- Automated test sequence generation:
  - Power-on self-test
  - Motor spin test (forward/reverse/brake)
  - Sensor readback validation
  - Communication loopback (I2C/SPI/UART)
- Test report generation (PDF)

### 3.4 Design Rule Checking for Robotics
- New DRC rules:
  - `DRC-ROB-001`: Motor driver current rating ≥ 1.5× motor stall current
  - `DRC-ROB-002`: Flyback diodes present on all inductive loads
  - `DRC-ROB-003`: Decoupling capacitor within 5mm of each IC VCC pin
  - `DRC-ROB-004`: I2C bus total capacitance < 400pF
  - `DRC-ROB-005`: Power trace width sufficient for 2× expected current
  - `DRC-ROB-006`: Encoder signals have series termination resistors
  - `DRC-ROB-007`: Battery protection circuit present (fuse/BMS)
  - `DRC-ROB-008`: Voltage regulator headroom ≥ 1V
  - `DRC-ROB-009`: PWM signal traces isolated from analog sensor traces
  - `DRC-ROB-010`: Thermal vias under motor driver IC

---

## Phase 4: Agentic Autonomy & Learning (Weeks 13-16)

### 4.1 Self-Improving Agents
- **Usage tracking**: log every user acceptance/rejection of agent suggestions
- **Success metric**: % of agent outputs accepted without modification
- **Prompt tuning**: automatically adjust agent system prompts based on success rate
- **Component preference learning**: learn which parts the user prefers for each category

### 4.2 Hierarchical Agent Planning
- **Meta-Planner**: top-level agent that:
  1. Understands user's long-term project goal
  2. Creates milestone plan with dependencies
  3. Assigns tasks to specialist sub-agents
  4. Monitors progress and re-plans on failure
  5. Generates weekly progress reports

### 4.3 Collaborative Multi-User
- **Project sharing** with role-based access (viewer/editor/admin)
- **Agent sessions** visible to team members
- **Comment/annotation** system on design decisions
- **Change review** workflow (propose → review → approve → merge)

### 4.4 Deployment Pipeline
- **GitHub integration**: push firmware, ROS packages, and PCB files to repos
- **CI/CD**: automated build check for firmware compilation
- **Manufacturing order**: one-click JLCPCB/PCBWay order from Gerber + BOM
- **Part ordering**: automated Digikey/Mouser cart from BOM

---

## File Tree — Final State

```
circuit-ai/
├── backend/
│   ├── main.py                          # APIRouter aggregator
│   ├── app/
│   │   ├── api/
│   │   │   ├── v5_robotics.py           # NEW: Robotics pipeline endpoints
│   │   │   ├── ws_robotics.py           # NEW: WebSocket for real-time
│   │   │   └── ... (existing routes)
│   │   └── services/
│   │       ├── firmware_gen.py          # NEW: Firmware generation engine
│   │       ├── kinematics.py            # NEW: Forward/inverse kinematics
│   │       ├── wiring_harness.py        # NEW: Wiring diagram generator
│   │       ├── simulation_export.py     # NEW: URDF/Gazebo/Webots export
│   │       ├── spice_sim.py             # NEW: SPICE circuit simulation
│   │       ├── agent_runtime.py         # NEW: Parallel agent executor
│   │       ├── agent_memory.py          # NEW: Agent memory + learning
│   │       ├── robot_drc.py             # NEW: Robotics DRC rules
│   │       ├── circuit_reasoning.py     # EXTENDED: +30 robotics subcircuits
│   │       ├── ai_engineer.py           # EXTENDED: robotics-aware engineer
│   │       ├── ai_copilot.py            # EXTENDED: robotics design Q&A
│   │       ├── agents.py                # EXTENDED: parallel agents
│   │       └── ... (existing services)
│   └── db/
│       ├── __init__.py                  # EXTENDED: robotics tables
│       └── seeds/
│           └── robotics_components.sql  # NEW: 100+ robotics parts
├── frontend/src/
│   ├── pages/
│   │   ├── robot.tsx                    # NEW: Robot configurator main page
│   │   └── design.tsx                   # EXTENDED: robotics tabs
│   └── components/
│       ├── robot/                       # NEW: 12+ robotics components
│       ├── design/                      # EXTENDED: wiring harness, firmware
│       └── ... (existing)
└── firmware_templates/                  # NEW: Jinja2 firmware templates
    ├── diff_drive/
    ├── sensor_node/
    ├── motor_controller/
    └── ros2_launch/
```

---

## Migration Path

| From (Circuit AI) | To (Agentic Robotics Studio) | Effort | Risk |
|---|---|---|---|
| General circuit design | Robotics-focused design | Medium | Low |
| Sequential 8-stage pipeline | Parallel DAG agent execution | High | Medium |
| General components | 100+ robotics components | Low | Low |
| No firmware gen | ROS 2 / Arduino firmware gen | High | Medium |
| No simulation | Gazebo/Webots/SPICE export | High | Medium |
| No kinematics | Forward/inverse kinematics | Medium | Medium |
| No wiring diagrams | Auto wiring harness | Medium | Low |
| No agent memory | Long-term agent learning | High | High |
| Single-user | Multi-user collaboration | Medium | Medium |
| No DRC for robotics | 10 new robotics DRC rules | Low | Low |

---

## Success Metrics

1. **Time-to-robot**: minutes from prompt to complete design (vs days manually)
2. **First-pass success**: % of generated designs that pass all DRC checks
3. **Firmware compile rate**: % of generated firmware that compiles without errors
4. **Simulation accuracy**: correlation between simulated and real performance
5. **User acceptance**: % of agent suggestions accepted without modification
6. **Coverage**: number of robot types/configurations supported
7. **Production readiness**: % of designs ready for JLCPCB manufacturing

---

## Quick Wins (Week 1)

1. Add 20 robotics components to database (motors, drivers, IMUs, sensors)
2. Create `firmware_gen.py` with basic Arduino motor template
3. Add `/robot` route stub with page
4. Add 3 robotics DRC rules
5. Create `RobotWizard.tsx` with 6-step configurator
