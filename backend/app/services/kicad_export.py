"""KiCad export service — generates KiCad-compatible netlist and BOM CSV from circuit JSON."""
import csv
import io
from datetime import datetime
from collections import defaultdict
from typing import Optional
from app.models.circuit import CircuitJSON


def generate_kicad_netlist(circuit: CircuitJSON) -> str:
    """Generate a KiCad-compatible netlist (XML format) from circuit JSON.
    
    This produces a netlist that can be imported into KiCad's PCB editor
    to establish connectivity before manual routing.
    """
    if isinstance(circuit, dict):
        circuit = CircuitJSON(**circuit)
    
    lines = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append('<export version="D">')
    lines.append('  <design>')
    lines.append(f'    <source>{circuit.title or "CircuitAI_Export"}.sch</source>')
    lines.append(f'    <date>{datetime.now().strftime("%Y-%m-%d")}</date>')
    lines.append(f'    <tool>Circuit AI v2.0</tool>')
    lines.append('  </design>')
    lines.append('  <components>')
    
    for comp in circuit.components:
        ref = comp.ref or "U?"
        part = comp.part_name or "UNKNOWN"
        footprint = comp.footprint or "N/A"
        value = comp.value or part
        lines.append(f'    <comp ref="{ref}">')
        lines.append(f'      <value>{value}</value>')
        lines.append(f'      <footprint>{footprint}</footprint>')
        lines.append(f'      <fields>')
        lines.append(f'        <field name="PartNumber">{part}</field>')
        manufacturer = getattr(comp, 'manufacturer', None)
        if manufacturer:
            lines.append(f'        <field name="Manufacturer">{manufacturer}</field>')
        lines.append(f'      </fields>')
        lines.append(f'    </comp>')
    
    lines.append('  </components>')
    lines.append('  <nets>')
    
    # Group connections by signal/net_name to form nets
    nets = defaultdict(list)
    for conn in (circuit.connections or []):
        signal = conn.signal or conn.net_name or "UNNAMED"
        nets[signal].append(conn)
    
    net_num = 1
    for signal, connections in nets.items():
        lines.append(f'    <net code="{net_num}" name="{signal}">')
        for conn in connections:
            from_ref = getattr(conn, 'from_ref', '') or getattr(conn, 'from_comp', '')
            from_pin = getattr(conn, 'from_pin', '')
            to_ref = getattr(conn, 'to_ref', '') or getattr(conn, 'to_comp', '')
            to_pin = getattr(conn, 'to_pin', '')
            lines.append(f'      <node ref="{from_ref}" pin="{from_pin}"/>')
            lines.append(f'      <node ref="{to_ref}" pin="{to_pin}"/>')
        lines.append('    </net>')
        net_num += 1
    
    lines.append('  </nets>')
    lines.append('</export>')
    
    return '\n'.join(lines)


def generate_bom_csv(circuit: CircuitJSON) -> str:
    """Generate a KiCad-compatible BOM CSV from circuit JSON.
    
    Format matches KiCad's BOM CSV output for easy import into
    spreadsheet tools or PCB assembly services.
    """
    if isinstance(circuit, dict):
        circuit = CircuitJSON(**circuit)
    
    # Group by part_name + footprint
    groups = defaultdict(list)
    for comp in circuit.components:
        key = (comp.part_name or "UNKNOWN", comp.footprint or "N/A")
        groups[key].append(comp)
    
    output = io.StringIO()
    writer = csv.writer(output)
    
    # KiCad BOM CSV header
    writer.writerow(["Ref", "Value", "Footprint", "PartNumber", "Manufacturer", "Quantity", "Datasheet"])
    
    for (part_name, footprint), comps in sorted(groups.items()):
        ref = ", ".join(c.ref for c in comps)
        value = comps[0].value or part_name
        manufacturer = getattr(comps[0], 'manufacturer', '') or ""
        datasheet = getattr(comps[0], 'datasheet_url', '') or ""
        writer.writerow([ref, value, footprint, part_name, manufacturer, len(comps), datasheet])
    
    return output.getvalue()


def generate_kicad_symbol_library(circuit: CircuitJSON) -> dict[str, str]:
    """Generate KiCad symbol library entries for custom components.
    
    Returns a dict of {symbol_name: symbol_content} in KiCad symbol library format.
    """
    if isinstance(circuit, dict):
        circuit = CircuitJSON(**circuit)
    
    symbols = {}
    seen = set()
    
    for comp in circuit.components:
        part = comp.part_name or "UNKNOWN"
        if part in seen:
            continue
        seen.add(part)
        
        ref = (comp.ref or "U?")[0]
        footprint = comp.footprint or "N/A"
        value = comp.value or part
        
        lines = []
        lines.append(f'# {part}')
        lines.append(f'# {comp.description or part}')
        lines.append(f'DEF {part} {ref} 0 40 Y Y 1 F N')
        lines.append(f'F0 "{ref}" 0 50 50 H V L CNN')
        lines.append(f'F1 "{part}" 0 -50 50 H V L CNN')
        lines.append(f'F2 "{footprint}" 0 -150 50 H I C CNN')
        lines.append(f'F3 "{getattr(comp, "datasheet_url", "")}" 0 -250 50 H I C CNN')
        lines.append('DRAW')
        
        # Simple box symbol
        lines.append('S -100 100 100 -100 0 1 0 f')
        
        # Add pins from connections
        pins_seen = set()
        for conn in (circuit.connections or []):
            from_ref = getattr(conn, 'from_ref', '') or getattr(conn, 'from_comp', '')
            to_ref = getattr(conn, 'to_ref', '') or getattr(conn, 'to_comp', '')
            if from_ref == part or from_ref == comp.ref:
                pin_name = getattr(conn, 'from_pin', '')
                if pin_name and pin_name not in pins_seen:
                    pins_seen.add(pin_name)
                    lines.append(f'P 0 0 0 0 0 0 0')
                    lines.append(f'X {pin_name} 1 0 0 50 H I L CNN')
            if to_ref == part or to_ref == comp.ref:
                pin_name = getattr(conn, 'to_pin', '')
                if pin_name and pin_name not in pins_seen:
                    pins_seen.add(pin_name)
                    lines.append(f'P 0 0 0 0 0 0 0')
                    lines.append(f'X {pin_name} 1 0 0 50 H I L CNN')
        
        lines.append('ENDDRAW')
        lines.append('ENDDEF')
        
        symbols[part] = '\n'.join(lines)
    
    return symbols
