"""KiCad export service — generates KiCad-compatible netlist and BOM CSV from circuit JSON."""
import csv
import io
from datetime import datetime
from collections import defaultdict
from typing import Optional
from app.models.circuit import CircuitJSON


def _xml_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def generate_kicad_netlist(circuit: CircuitJSON) -> str:
    """Generate a KiCad 6+/7-compatible netlist (XML format) from circuit JSON.

    This produces a netlist that can be imported into KiCad's PCB editor
    to establish connectivity before manual routing.  Conforms to KiCad's
    netlist XSD (version E) — includes <libparts> and <libraries> sections
    that KiCad requires on import.
    """
    if isinstance(circuit, dict):
        circuit = CircuitJSON(**circuit)

    lines = []
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append('<export version="E">')
    lines.append('  <design>')
    lines.append(f'    <source>{_xml_escape(circuit.title or "CircuitAI_Export")}.sch</source>')
    lines.append(f'    <date>{datetime.now().strftime("%Y-%m-%d")}</date>')
    lines.append(f'    <tool>Circuit AI v2.0</tool>')
    lines.append('  </design>')
    lines.append('  <components>')

    for comp in circuit.components:
        ref = comp.ref or "U?"
        part = comp.part_name or "UNKNOWN"
        footprint = comp.footprint or ""
        value = comp.value or part
        tstamp = format(hash(ref + part) & 0xFFFFFFFF, "08X")
        datasheet = getattr(comp, "datasheet", "") or ""
        lines.append(f'    <comp ref="{_xml_escape(ref)}">')
        lines.append(f'      <tstamp>{tstamp}</tstamp>')
        lines.append(f'      <value>{_xml_escape(value)}</value>')
        lines.append(f'      <footprint>{_xml_escape(footprint)}</footprint>')
        lines.append(f'      <datasheet>{_xml_escape(datasheet)}</datasheet>')
        lines.append(f'      <fields>')
        lines.append(f'        <field name="PartNumber">{_xml_escape(part)}</field>')
        manufacturer = getattr(comp, "manufacturer", None)
        if manufacturer:
            lines.append(f'        <field name="Manufacturer">{_xml_escape(manufacturer)}</field>')
        lines.append(f'      </fields>')
        lines.append(f'    </comp>')

    lines.append('  </components>')
    lines.append('  <libparts>')

    seen_parts: set[str] = set()
    for comp in circuit.components:
        part = comp.part_name or "UNKNOWN"
        if part in seen_parts:
            continue
        seen_parts.add(part)
        lines.append(f'    <libpart lib="CircuitAI" part="{_xml_escape(part)}">')
        lines.append(f'      <description>{_xml_escape(getattr(comp, "description", "") or "")}</description>')
        lines.append(f'      <footprint>{_xml_escape(comp.footprint or "")}</footprint>')
        fields = [("PartNumber", part)]
        manufacturer = getattr(comp, "manufacturer", None)
        if manufacturer:
            fields.append(("Manufacturer", manufacturer))
        for fn, fv in fields:
            lines.append(f'      <field name="{_xml_escape(fn)}">{_xml_escape(fv)}</field>')
        for conn in (circuit.connections or []):
            pin = None
            if (getattr(conn, "from_ref", "") == part or getattr(conn, "from_ref", "") == comp.ref):
                pin = getattr(conn, "from_pin", "")
            if (getattr(conn, "to_ref", "") == part or getattr(conn, "to_ref", "") == comp.ref):
                pin = getattr(conn, "to_pin", "")
            if pin and pin not in {p.split('"')[1] for p in lines if "<pin" in p}:
                lines.append(f'      <pin num="{_xml_escape(pin)}" name="{_xml_escape(pin)}" type="passive"/>')
        lines.append(f'    </libpart>')

    lines.append('  </libparts>')
    lines.append('  <libraries>')
    lines.append('    <library logical="CircuitAI">')
    lines.append('      <uri>${KICAD_SYMBOL_DIR}/CircuitAI.kicad_sym</uri>')
    lines.append('    </library>')
    lines.append('  </libraries>')
    lines.append('  <nets>')

    nets = defaultdict(list)
    for conn in (circuit.connections or []):
        signal = conn.signal or conn.net_name or "UNNAMED"
        nets[signal].append(conn)

    net_num = 1
    for signal, connections in nets.items():
        bul = '<![CDATA[' if any(c in signal for c in '<>&"') else ''
        eul = ']]>' if bul else ''
        lines.append(f'    <net code="{net_num}" name="{bul}{_xml_escape(signal)}{eul}">')
        for conn in connections:
            from_ref = conn.from_ref or ""
            from_pin = conn.from_pin or ""
            to_ref = conn.to_ref or ""
            to_pin = conn.to_pin or ""
            lines.append(f'      <node ref="{_xml_escape(from_ref)}" pin="{_xml_escape(from_pin)}"/>')
            lines.append(f'      <node ref="{_xml_escape(to_ref)}" pin="{_xml_escape(to_pin)}"/>')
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
