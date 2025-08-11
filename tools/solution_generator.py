from __future__ import annotations

import io
import json
import os
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


@dataclass
class AttributeSpec:
    logical_name: str
    display_name: Optional[str] = None
    data_type: str = "String"  # String, Integer, Decimal, DateTime, Boolean, Lookup
    required: bool = False
    description: Optional[str] = None


@dataclass
class EntitySpec:
    logical_name: str
    display_name: Optional[str] = None
    description: Optional[str] = None
    attributes: List[AttributeSpec] = field(default_factory=list)


@dataclass
class SolutionSpec:
    unique_name: str
    friendly_name: str
    version: str = "1.0.0.0"
    publisher_prefix: str = "new"
    entities: List[EntitySpec] = field(default_factory=list)


def _sanitize_schema_name(name: str) -> str:
    """Sanitize to a Dataverse schema name token: lowercase, [a-z0-9_], starts with a letter.
    Falls back to 'x' if empty after cleaning."""
    import re
    s = (name or "").strip().lower()
    s = re.sub(r"[^a-z0-9_]", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if not s or not s[0].isalpha():
        s = f"x_{s}" if s else "x"
    return s


def _solution_xml(spec: SolutionSpec, *, include_roots: bool = True) -> str:
        # Minimal-but-acceptable Solution.xml for pac.
        pub_unique = f"{spec.publisher_prefix}_publisher"
        pub_name = (spec.friendly_name or spec.unique_name or spec.publisher_prefix).split()[0]
        roots = "".join(
            [
                f"      <RootComponent type=\"1\" schemaName=\"{spec.publisher_prefix}_{_sanitize_schema_name(e.logical_name)}\" includeSubcomponents=\"true\" />\n"
                for e in (spec.entities if include_roots else [])
            ]
        )
        return f"""<?xml version=\"1.0\" encoding=\"utf-8\"?>
<ImportExportXml xmlns:xsi=\"http://www.w3.org/2001/XMLSchema-instance\" languagecode=\"1033\" version=\"{spec.version}\" generatedBy=\"dynamics-ai-assistant\">
    <SolutionManifest>
        <UniqueName>{spec.unique_name}</UniqueName>
        <LocalizedNames>
            <LocalizedName description=\"{spec.friendly_name}\" languagecode=\"1033\" />
        </LocalizedNames>
        <Description />
        <Version>{spec.version}</Version>
        <Managed>0</Managed>
        <Publisher>
            <UniqueName>{pub_unique}</UniqueName>
            <LocalizedNames>
                <LocalizedName description=\"{pub_name}\" languagecode=\"1033\" />
            </LocalizedNames>
            <EMailAddress />
            <CustomizationPrefixes>
                <CustomizationPrefix>{spec.publisher_prefix}</CustomizationPrefix>
            </CustomizationPrefixes>
            <Addresses />
        </Publisher>
        <RootComponents>
    {roots}    </RootComponents>
        <MissingDependencies />
    </SolutionManifest>
</ImportExportXml>
"""


def _customizations_xml(spec: SolutionSpec) -> str:
        # Minimal Customizations.xml expected by pac solution pack.
        # Leave Entities empty so pack processes files from folder structure.
        return f"""<?xml version=\"1.0\" encoding=\"utf-8\"?>
<ImportExportXml xmlns:xsi=\"http://www.w3.org/2001/XMLSchema-instance\" languagecode=\"1033\" version=\"{spec.version}\" generatedBy=\"dynamics-ai-assistant\">
    <Entities />
    <Roles />
    <Workflows />
    <Dashboards />
    <EntityMaps />
    <AttributeMaps />
    <Relationships />
    <Options />
    <Languages />
</ImportExportXml>
"""


def _entity_xml(e: EntitySpec, prefix: str) -> str:
    # Minimal Entity.xml: skeleton with attribute hints in comments.
    # NOTE: This is a scaffold and may require enrichment to be packable by SolutionPackager.
    attrs = "".join(
        [
            f"    <!-- attribute: {a.logical_name} ({a.data_type}) required={str(a.required).lower()} display='{(a.display_name or a.logical_name)}' -->\n"
            for a in e.attributes
        ]
    )
    return f"""<?xml version=\"1.0\" encoding=\"utf-8\"?>
<Entity xmlns:xsi=\"http://www.w3.org/2001/XMLSchema-instance\">
    <Name>{prefix}_{_sanitize_schema_name(e.logical_name)}</Name>
  <LocalizedNames>
    <LocalizedName description=\"{e.display_name or e.logical_name}\" languagecode=\"1033\" />
  </LocalizedNames>
  <Descriptions>
    <Description description=\"{(e.description or '').replace('\\', '/')}\" languagecode=\"1033\" />
  </Descriptions>
  <!-- Add keys, ownership, primary name/field, relationships, etc. as needed. -->
{attrs}</Entity>
"""


def generate_unpacked(spec: SolutionSpec, out_dir: Path, *, include_entities: bool = True) -> Path:
    out_dir = Path(out_dir)
    (out_dir / "Other").mkdir(parents=True, exist_ok=True)
    (out_dir / "Entities").mkdir(parents=True, exist_ok=True)
    # Write Solution.xml
    (out_dir / "Other" / "Solution.xml").write_text(_solution_xml(spec, include_roots=include_entities), encoding="utf-8")
    # Write minimal Customizations.xml for packer compatibility
    (out_dir / "Other" / "Customizations.xml").write_text(_customizations_xml(spec), encoding="utf-8")

    # Entities structure
    if include_entities:
        for e in spec.entities:
            e_dir = out_dir / "Entities" / f"{spec.publisher_prefix}_{_sanitize_schema_name(e.logical_name)}"
            (e_dir / "FormXml" / "main").mkdir(parents=True, exist_ok=True)
            (e_dir / "SavedQueries").mkdir(parents=True, exist_ok=True)
            (e_dir / "RibbonDiff.xml").write_text("""<?xml version=\"1.0\" encoding=\"utf-8\"?>\n<RibbonDiffXml />\n""", encoding="utf-8")
            (e_dir / "Entity.xml").write_text(_entity_xml(e, spec.publisher_prefix), encoding="utf-8")

    return out_dir


def zip_dir(src_dir: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(src_dir):
            for f in files:
                p = Path(root) / f
                z.write(p, arcname=str(Path(src_dir.name) / p.relative_to(src_dir)))
    return buf.getvalue()


def load_spec_from_json(data: dict) -> SolutionSpec:
    entities: List[EntitySpec] = []
    for ed in data.get("entities", []) or []:
        attrs = [
            AttributeSpec(
                logical_name=ad.get("logical_name"),
                display_name=ad.get("display_name"),
                data_type=ad.get("data_type", "String"),
                required=bool(ad.get("required", False)),
                description=ad.get("description"),
            )
            for ad in (ed.get("attributes") or [])
            if ad.get("logical_name")
        ]
        entities.append(
            EntitySpec(
                logical_name=ed.get("logical_name"),
                display_name=ed.get("display_name"),
                description=ed.get("description"),
                attributes=attrs,
            )
        )
    return SolutionSpec(
        unique_name=data["unique_name"],
        friendly_name=data.get("friendly_name", data["unique_name"]),
        version=data.get("version", "1.0.0.0"),
        publisher_prefix=data.get("publisher_prefix", "new"),
        entities=entities,
    )


if __name__ == "__main__":
    import argparse
    import tempfile

    parser = argparse.ArgumentParser(description="Generate unpacked solution from JSON spec")
    parser.add_argument("--spec", required=True, help="Path to JSON spec file")
    parser.add_argument("--out", required=False, help="Output directory (default: ./generated_solutions/<unique>_unpacked)")
    args = parser.parse_args()

    spec_data = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    spec = load_spec_from_json(spec_data)
    default_out = Path("generated_solutions") / f"{spec.unique_name}_unpacked"
    out_dir = Path(args.out) if args.out else default_out
    generate_unpacked(spec, out_dir)
    print(f"Generated: {out_dir}")
