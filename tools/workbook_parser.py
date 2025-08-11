from __future__ import annotations

"""
Parse a configuration workbook (Excel) into a SolutionSpec.

Heuristic mapping supports common sheet/column names like:
- Entities/Tables sheet: logical name, display name, description
- Attributes/Fields/Columns sheet: entity/table, logical name/name, display name, data type/type, required

Requires openpyxl.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

from openpyxl import load_workbook  # type: ignore

from solution_generator import SolutionSpec, EntitySpec, AttributeSpec


ENTITY_SHEET_CANDIDATES = {"entities", "tables", "entity", "table", "dataverse tables"}
ATTR_SHEET_CANDIDATES = {"attributes", "fields", "columns", "attribute", "field", "column", "dataverse columns"}


def _norm(s: Optional[str]) -> str:
    return (s or "").strip()


def _norm_key(s: Optional[str]) -> str:
    return (s or "").strip().lower().replace(" ", "").replace("_", "")


def _as_bool(v) -> bool:
    if v is None:
        return False
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    return s in {"true", "yes", "y", "1", "required"}


def _map_datatype(s: Optional[str]) -> str:
    t = (s or "").strip().lower()
    # Common synonyms to Dynamics types
    if t in {"string", "text", "single line of text", "multiline text", "memo"}:
        return "String"
    if t in {"int", "integer", "whole number"}:
        return "Integer"
    if t in {"decimal", "number", "float", "double"}:
        return "Decimal"
    if t in {"datetime", "date", "date/time"}:
        return "DateTime"
    if t in {"bool", "boolean", "two options", "yes/no"}:
        return "Boolean"
    if t in {"lookup", "lookupfield", "customer", "owner"}:
        return "Lookup"
    # default fallback
    return "String"


def _find_header_row(rows: List[List[object]]) -> int:
    """Return index of header row by scanning the first few rows for expected tokens."""
    expected_tokens = {"logical", "name", "display", "entity", "table", "datatype", "type"}
    for idx in range(min(5, len(rows))):
        headers = [str(h or "").strip().lower() for h in rows[idx]]
        joined = "|".join(headers)
        if any(tok in joined for tok in expected_tokens):
            return idx
    return 0


def _read_sheet_rows(ws) -> List[Dict[str, str]]:
    rows = [[c for c in r] for r in ws.iter_rows(values_only=True)]
    if not rows:
        return []
    header_idx = _find_header_row(rows)
    headers = [str(h or "").strip() for h in rows[header_idx]]
    key_map = {i: _norm_key(h) for i, h in enumerate(headers)}
    out = []
    for r in rows[header_idx + 1 :]:
        item: Dict[str, str] = {}
        non_empty_vals = 0
        for i, val in enumerate(r):
            if val is None:
                continue
            sval = str(val).strip()
            if sval == "":
                continue
            non_empty_vals += 1
            item[key_map.get(i, str(i))] = sval
        if non_empty_vals:
            out.append(item)
    return out


def _get_by_keys(row: Dict[str, str], keys: List[str]) -> Optional[str]:
    for k in keys:
        if k in row and row[k]:
            return row[k]
    return None


def _get_by_contains(row: Dict[str, str], must_include: List[str], any_include: Optional[List[str]] = None) -> Optional[str]:
    any_include = any_include or []
    for k, v in row.items():
        key = k.lower()
        if all(tok in key for tok in must_include) and (not any_include or any(tok in key for tok in any_include)):
            return v
    return None


def parse_workbook_to_spec(xlsx_path: str, *, unique_name: str, friendly_name: str, publisher_prefix: str) -> SolutionSpec:
    wb = load_workbook(xlsx_path, data_only=True)
    # Identify candidate sheets
    entity_sheet_names = []
    attr_sheet_names = []
    for name in wb.sheetnames:
        key = _norm_key(name)
        if key in ENTITY_SHEET_CANDIDATES:
            entity_sheet_names.append(name)
        if key in ATTR_SHEET_CANDIDATES:
            attr_sheet_names.append(name)
    # Fallback: try sheets containing keywords
    if not entity_sheet_names:
        entity_sheet_names = [n for n in wb.sheetnames if any(k in _norm_key(n) for k in ENTITY_SHEET_CANDIDATES)]
    if not attr_sheet_names:
        attr_sheet_names = [n for n in wb.sheetnames if any(k in _norm_key(n) for k in ATTR_SHEET_CANDIDATES)]

    entities: Dict[str, EntitySpec] = {}

    # Parse entities
    for name in entity_sheet_names:
        ws = wb[name]
        for row in _read_sheet_rows(ws):
            logical = _get_by_keys(row, [
                "logicalname","schemaname","name","entity","table","tablename","entityname","logicaltablename","logicalentityname"
            ]) or _get_by_contains(row, ["logical","name"]) or _get_by_contains(row, ["schema","name"]) or _get_by_contains(row, ["table"],["name"]) or _get_by_contains(row,["entity"],["name"]) 
            if not logical:
                continue
            logical = _norm(logical)
            disp = _get_by_keys(row, ["displayname","display","friendlyname","label","displaylabel","displaynamelcid1033"]) or _get_by_contains(row,["display"]) or _get_by_contains(row,["label"]) 
            desc = row.get("description") or row.get("notes")
            key = logical.lower()
            if key not in entities:
                entities[key] = EntitySpec(logical_name=logical, display_name=_norm(disp) or None, description=_norm(desc) or None)

    # Parse attributes
    for name in attr_sheet_names:
        ws = wb[name]
        for row in _read_sheet_rows(ws):
            # Identify owning entity/table
            entity_name = _get_by_keys(row,["entity","table","tablename","entityname","parent","parententity"]) or _get_by_contains(row,["entity"],["name"]) or _get_by_contains(row,["table"],["name"]) 
            attr_logical = _get_by_keys(row,["logicalname","name","attributename","columnname","schemaname","fieldname","logicalcolumnname"]) or _get_by_contains(row,["logical","name"]) or _get_by_contains(row,["schema","name"]) or _get_by_contains(row,["column"],["name"]) or _get_by_contains(row,["field"],["name"]) 
            if not attr_logical:
                continue
            attr_logical = _norm(attr_logical)
            attr_disp = _get_by_keys(row,["displayname","display","label","displaylabel","displaynamelcid1033"]) or _get_by_contains(row,["display"]) or _get_by_contains(row,["label"]) 
            dtype = _get_by_keys(row,["datatype","type","fieldtype","datatypename"]) or _get_by_contains(row,["data","type"]) or _get_by_contains(row,["column"],["type"]) 
            req = _get_by_keys(row,["required","isrequired","mandatory","isrequiredon"]) or _get_by_contains(row,["required"]) or _get_by_contains(row,["mandatory"]) 
            desc = row.get("description") or row.get("notes")

            if entity_name:
                ent_key = _norm(entity_name).lower()
                if ent_key not in entities:
                    entities[ent_key] = EntitySpec(logical_name=_norm(entity_name))
                ent = entities[ent_key]
            else:
                # If no entity given, skip unless we have exactly one entity
                if len(entities) != 1:
                    continue
                ent = next(iter(entities.values()))

            ent.attributes.append(
                AttributeSpec(
                    logical_name=attr_logical,
                    display_name=_norm(attr_disp) or None,
                    data_type=_map_datatype(dtype),
                    required=_as_bool(req),
                    description=_norm(desc) or None,
                )
            )

    spec = SolutionSpec(
        unique_name=unique_name,
        friendly_name=friendly_name,
        publisher_prefix=publisher_prefix,
        entities=list(entities.values()),
    )
    return spec


def introspect_workbook(xlsx_path: str) -> dict:
    """Return sheet names and discovered headers for quick debugging."""
    wb = load_workbook(xlsx_path, data_only=True)
    info = {"sheets": []}
    for name in wb.sheetnames:
        ws = wb[name]
        rows = [[c for c in r] for r in ws.iter_rows(max_row=5, values_only=True)]
        if not rows:
            info["sheets"].append({"name": name, "headers": []})
            continue
        idx = _find_header_row(rows)
        headers = [str(h or "").strip() for h in rows[idx]]
        info["sheets"].append({"name": name, "headers": headers})
    return info
