/* Circuit AI 2.0 — Frontend Types */

export interface IntentResult {
  mcu: string;
  sensors: string[];
  communication: string[];
  power: string;
  outputs: string[];
  domain: string;
  pwm_count: number;
  voltage: number | null;
  raw_prompt: string;
}

export interface Subsystem {
  name: string;
  type: string;
  description: string;
  components?: any[];
  interfaces?: string[];
  pwm_channels?: number;
}

export interface SystemDesign {
  domain: string;
  mcu: string;
  subsystems: Subsystem[];
  interfaces: any[];
  complexity: string;
}

export interface Component {
  part_number: string;
  role: string;
  category: string;
  quantity: number;
  priority: string;
}

export interface Connection {
  from: string;
  from_pin: string;
  to: string;
  to_pin: string;
  type: string;
  signal: string;
}

export interface ERCIssue {
  severity: string;
  message: string;
  component_pin?: string;
}

export interface PCBBoard {
  width_mm: number;
  height_mm: number;
  layers: number;
  thickness_mm: number;
  copper_weight_oz: number;
  min_trace_width_mm: number;
  min_via_size_mm: number;
}

export interface PCBDesign {
  board: PCBBoard;
  layer_stackup: any[];
  placement_strategy: string;
  routing_strategy: string;
  ground_pour: boolean;
  via_stitching: boolean;
  design_rules: any;
  component_count: number;
  estimated_difficulty: string;
}

export interface FirmwareResult {
  platform: string;
  filename: string;
  code: string;
  language: string;
  framework: string;
}

export interface BOMItem {
  part_number: string;
  role: string;
  category: string;
  quantity: number;
  unit_price: number;
  total_price: number;
  priority: string;
}

export interface ManufacturingPackage {
  gerber_version: string;
  drill_format: string;
  layers: number;
  board_size: { width_mm: number; height_mm: number };
  bom_items: number;
  pick_place: boolean;
  solder_mask: string;
  silkscreen: string;
  surface_finish: string;
  export_formats: string[];
}

// ─── Circuit JSON ───
export interface CircuitJSON {
  version: string;
  project_name: string;
  design: {
    mcu: string;
    power: { input_voltage: number; regulated: string[] };
    sensors: { part_number: string; interface: string }[];
    communication: { protocol: string; pins: string[] }[];
    outputs: { type: string; count: number }[];
  };
  components: Component[];
  connections: Connection[];
  nets: { name: string; nodes: string[] }[];
  metadata: { generated_at: string; generator: string; version: string };
}

// ─── Schematic Data ───
export interface SchematicData {
  svg: string;
  title: string;
  symbols: { ref_des: string; part_number: string; role: string; category: string }[];
  nets: string[];
  power_nets: string[];
}

// ─── Generation Result ───
export interface GenerationResult {
  success: boolean;
  project_id: number | null;
  intent: IntentResult;
  system_design: SystemDesign;
  components: Component[];
  connection_graph: Connection[];
  netlist: any[];
  schematic: SchematicData;
  erc_issues: ERCIssue[];
  pcb: PCBDesign;
  firmware: FirmwareResult;
  bom: BOMItem[];
  block_diagram: string;
  manufacturing: ManufacturingPackage;
  circuit_json: CircuitJSON;
  svg_schematic: string;
  errors: string[];
  warnings: string[];
  generation_time: number;
}

export interface ExamplePrompt {
  label: string;
  icon: string;
  prompt: string;
}

export const EXAMPLE_PROMPTS: ExamplePrompt[] = [
  { label: "Drone FC", icon: "🎮", prompt: "Build an STM32 based drone flight controller with MPU6000 IMU, BMP280 barometer, GPS module, and 6 PWM ESC outputs" },
  { label: "IoT Sensor", icon: "📡", prompt: "Design an ESP32 smart irrigation system with soil moisture sensor, temperature sensor, and WiFi connectivity" },
  { label: "Robot Arm", icon: "🤖", prompt: "Build a 4-DOF robot arm controller with STM32, 4 servo motors, and UART communication" },
  { label: "Weather Station", icon: "🌤️", prompt: "Design an ESP32 weather station with BMP280 barometer, temperature sensor, humidity sensor, and LoRa radio" },
  { label: "LED Matrix", icon: "💡", prompt: "Build an ESP32 based 16x16 LED matrix display with WS2812B LEDs and WiFi control" },
  { label: "Power Monitor", icon: "🔋", prompt: "Design a battery monitoring system with STM32, current sensor INA219, voltage divider, and OLED display" },
  { label: "GPS Tracker", icon: "📍", prompt: "Build a GPS tracking device with ESP32, NEO-M9N GPS module, and LoRa radio for long range telemetry" },
  { label: "Audio Amp", icon: "🔊", prompt: "Design a Class-D audio amplifier with STM32, I2S DAC, and PWM output" },
];

export const PIPELINE_STAGES = [
  { icon: "🧠", name: "Intent", description: "Extract MCU, sensors, power, domain" },
  { icon: "📐", name: "Architecture", description: "Plan subsystems and interfaces" },
  { icon: "🔌", name: "Components", description: "Select parts from database" },
  { icon: "🔗", name: "Connections", description: "Build connection graph" },
  { icon: "📋", name: "Netlist", description: "Generate netlist" },
  { icon: "⚡", name: "Schematic", description: "Generate KiCad schematic" },
  { icon: "✅", name: "ERC", description: "Electrical rule check" },
  { icon: "🖥️", name: "PCB", description: "PCB layout specification" },
  { icon: "🏭", name: "Manufacturing", description: "Manufacturing package" },
];

export const TAB_CONFIG = [
  { id: "overview", label: "Overview", icon: "📊" },
  { id: "schematic", label: "Schematic", icon: "⚡" },
  { id: "components", label: "Components", icon: "🔌" },
  { id: "bom", label: "BOM", icon: "📋" },
  { id: "connections", label: "Connections", icon: "🔗" },
  { id: "erc", label: "ERC", icon: "✅" },
  { id: "json", label: "JSON", icon: "📄" },
  { id: "kicad", label: "KiCad", icon: "🔧" },
];
