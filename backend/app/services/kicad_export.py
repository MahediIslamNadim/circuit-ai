"""KiCad export service — generates KiCad-compatible netlist and BOM CSV from circuit JSON."""
import csv
import hashlib
import io
import re
from datetime import datetime
from collections import defaultdict
from typing import Optional
from app.models.circuit import CircuitJSON


_SIGNED_VALUE_RE = re.compile(r"^[+-]\d+(?:\.\d+)?\s*[a-zA-Z%°Ωμ]*$")


def _xml_escape(s: Optional[str]) -> str:
    if not s:
        return ""
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&apos;")
    )


def _sanitize_csv_cell(value: object) -> object:
    """Neutralize spreadsheet formula injection while preserving signed electrical values (e.g. -5V, +3.3V)."""
    if not isinstance(value, str) or not value:
        return value
    first = value[0]
    if first in ("=", "@", "\t", "\r"):
        return f"'{value}"
    if first in ("+", "-") and not _SIGNED_VALUE_RE.match(value.strip()):
        return f"'{value}"
    return value


def _get_datasheet(comp) -> str:
    return getattr(comp, "datasheet", None) or getattr(comp, "datasheet_url", None) or ""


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
        tstamp = hashlib.sha256(f"{ref}:{part}".encode("utf-8")).hexdigest()[:8].upper()
        datasheet = _get_datasheet(comp)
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

    part_refs: dict[str, set[str]] = defaultdict(set)
    for comp in circuit.components:
        part_key = comp.part_name or "UNKNOWN"
        part_refs[part_key].add(part_key)
        if comp.ref:
            part_refs[part_key].add(comp.ref)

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
        seen_pins: set[str] = set()
        matching_refs = part_refs[part]
        for conn in (circuit.connections or []):
            candidate_pins: list[str] = []
            if getattr(conn, "from_ref", "") in matching_refs:
                candidate_pins.append(getattr(conn, "from_pin", ""))
            if getattr(conn, "to_ref", "") in matching_refs:
                candidate_pins.append(getattr(conn, "to_pin", ""))
            for pin in candidate_pins:
                if pin and pin not in seen_pins:
                    seen_pins.add(pin)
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
        lines.append(f'    <net code="{net_num}" name="{_xml_escape(signal)}">')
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
        datasheet = _get_datasheet(comps[0])
        writer.writerow([
            _sanitize_csv_cell(ref),
            _sanitize_csv_cell(value),
            _sanitize_csv_cell(footprint),
            _sanitize_csv_cell(part_name),
            _sanitize_csv_cell(manufacturer),
            len(comps),
            _sanitize_csv_cell(datasheet),
        ])
    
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
