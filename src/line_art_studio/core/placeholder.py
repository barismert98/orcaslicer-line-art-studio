"""The base the user slices. Its top layers are replaced by the art."""
from __future__ import annotations

import io
import struct
import zipfile
from xml.sax.saxutils import escape, quoteattr

BASE_NAME = "line_art_studio_base"  # the slicer writes this into the G-code as the object name


def _prism(rim: list, bottom: float, top: float) -> list:
    triangles = []
    for a, b in zip(rim, rim[1:] + rim[:1]):
        triangles.append(((0.0, 0.0, bottom), (*b, bottom), (*a, bottom)))
        triangles.append(((0.0, 0.0, top), (*a, top), (*b, top)))
        triangles.append(((*a, bottom), (*b, bottom), (*b, top)))
        triangles.append(((*a, bottom), (*b, top), (*a, top)))
    return triangles


def base_stl(rim: list, height: float) -> bytes:
    """Binary STL of a closed prism standing on z = 0, for a print in one filament."""
    triangles = _prism(rim, 0.0, height)
    out = bytearray(b"Line Art Studio placeholder".ljust(80, b"\0"))
    out += struct.pack("<I", len(triangles))
    for triangle in triangles:
        out += struct.pack("<3f", 0.0, 0.0, 0.0)
        for vertex in triangle:
            out += struct.pack("<3f", *vertex)
        out += b"\0\0"
    return bytes(out)


def _shared_vertices(triangles: list) -> tuple:
    """Vertices without repeats, and the triangles as indices into them.

    OrcaSlicer's 3MF route keeps a mesh as written, and its slicer joins triangles through
    shared vertices. Loose triangles shorter than 2 mm are lost when it closes the outlines.
    """
    index: dict = {}
    cells = [tuple(index.setdefault(vertex, len(index)) for vertex in triangle) for triangle in triangles]
    return list(index), cells


def _mesh_object(object_id: int, triangles: list) -> str:
    vertices, indexed = _shared_vertices(triangles)
    points = "".join(f'<vertex x="{x:.6f}" y="{y:.6f}" z="{z:.6f}"/>' for x, y, z in vertices)
    cells = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in indexed)
    return f'<object id="{object_id}" p:UUID="{_uuid(object_id)}" type="model"><mesh><vertices>{points}</vertices><triangles>{cells}</triangles></mesh></object>'


def _uuid(number: int) -> str:
    return f"{number:08x}-81cb-4c03-9d28-80fed5dfa1dc"


_HEADER = '<?xml version="1.0" encoding="UTF-8"?>\n'
_NAMESPACES = (
    'unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
    'xmlns:BambuStudio="http://schemas.bambulab.com/package/2021" '
    'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p"'
)
_PART = '<part id="{id}" subtype="normal_part"><metadata key="name" value="{name}"/><metadata key="extruder" value="{filament}"/></part>'
_IDENTITY = "1 0 0 0 1 0 0 0 1 0 0 0"
SAMPLER_MESHES = "sampler.model"
SAMPLER_PLATE_NAME = "Line Art Studio sampler {plate}"
PLATE_GAP_SHARE = 1 / 5  # OrcaSlicer's PartPlateList keeps this share of a plate's width between plates
_SAMPLER_OBJECT_IDS = 1000  # above every mesh id, which run 1, 2, ... two per draft
_SAMPLER_COMPONENT_UUIDS = 5000
_SAMPLER_ITEM_UUIDS = 9000
_SAMPLER_INSTANCE_IDS = 100
_3MF_VERSION_TAG = '<metadata name="BambuStudio:3mfVersion">1</metadata>'
# OrcaSlicer 2.5.2 keeps a 3MF's plates only when it loads a project config with it; without one it
# opens the geometry alone on one plate. Its "published" 3MF carries that config in the model's
# metadata and keeps the user's selected presets, laying over them only the keys it lists, here none.
# Of the config it takes only the prime tower's place per plate, which is project data. A published
# file has no slicer tags, so no OrcaSlicer version compares its version and warns.
PUBLISHED_FLAG = "1"
SAMPLER_TOWER = (15.0, 220.0)  # mm, the prime tower's corner, in the cell each plate leaves free


def _slicer_tags(app_version: str) -> str:
    return (
        '<metadata name="Application">BambuStudio-02.08.01.55</metadata>'
        f'<metadata name="OrcaSlicer">{app_version}</metadata>'
        + _3MF_VERSION_TAG
    )


def _published_tags(plate_count: int, tower: tuple) -> str:
    """A published 3MF's metadata: the flag, no keys over the user's presets, the tower on every plate."""
    payload = "".join(
        f"{key} = {','.join([f'{value:g}'] * plate_count)}\n" for key, value in zip(("wipe_tower_x", "wipe_tower_y"), tower)
    )
    values = {"orca_published": PUBLISHED_FLAG, "orca_published_keys": "[]", "orca_published_config": payload}
    return "".join(f'<metadata name="{name}">{escape(value)}</metadata>' for name, value in values.items())


def _root_model(metadata: str, resources: str, items: str, build_uuid: int) -> str:
    return (
        f"{_HEADER}<model {_NAMESPACES}>{metadata}"
        f'<resources>{resources}</resources><build p:UUID="{_uuid(build_uuid)}">{items}</build></model>\n'
    )


def _two_parts(object_id: int, objects_path: str, base_id: int, art_id: int, base_uuid: int, art_uuid: int) -> str:
    return (
        f'<object id="{object_id}" p:UUID="{_uuid(object_id)}" type="model"><components>'
        f'<component p:path="{objects_path}" objectid="{base_id}" p:UUID="{_uuid(base_uuid)}" transform="{_IDENTITY}"/>'
        f'<component p:path="{objects_path}" objectid="{art_id}" p:UUID="{_uuid(art_uuid)}" transform="{_IDENTITY}"/>'
        "</components></object>"
    )


def _object_settings(object_id: int, name: str, base_filament: int, art_filament: int, base_id: int, art_id: int) -> str:
    return (
        f'<object id="{object_id}"><metadata key="name" value={quoteattr(name)}/>'
        f'<metadata key="extruder" value="{base_filament}"/>'
        + _PART.format(id=base_id, name="Base", filament=base_filament)
        + _PART.format(id=art_id, name="Art", filament=art_filament)
        + "</object>"
    )


def _package(root: str, objects_path: str, meshes: list, settings: str, mesh_metadata: str) -> bytes:
    """The 3MF archive; it holds no project settings file, so OrcaSlicer keeps the current presets."""
    files = {
        "[Content_Types].xml": (
            f'{_HEADER}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>\n'
        ),
        "_rels/.rels": (
            f'{_HEADER}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>\n'
        ),
        "3D/3dmodel.model": root,
        "3D/_rels/3dmodel.model.rels": (
            f'{_HEADER}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Target="{objects_path}" Id="rel-1" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>\n'
        ),
        objects_path[1:]: (
            f"{_HEADER}<model {_NAMESPACES}>{mesh_metadata}"
            f"<resources>{''.join(meshes)}</resources><build/></model>\n"
        ),
        "Metadata/model_settings.config": settings,
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def two_filament_3mf(
    name: str,
    rim: list,
    base_height: float,
    total_height: float,
    base_filament: int,
    art_filament: int,
    position: tuple,
    app_version: str,
) -> bytes:
    """A 3MF of one object, called `name`, in two stacked parts, each assigned to its own filament (1-based).

    It holds no project settings, so OrcaSlicer takes only its geometry and part filaments
    and keeps the current presets. `app_version` must be the running version: an older
    tag makes OrcaSlicer show a message about old project files.
    """
    objects_path = f"/3D/Objects/{BASE_NAME}.model"
    item = f'<item objectid="3" p:UUID="{_uuid(21)}" transform="1 0 0 0 1 0 0 0 1 {position[0]:.3f} {position[1]:.3f} 0" printable="1"/>'
    root = _root_model(_slicer_tags(app_version), _two_parts(3, objects_path, 1, 2, 11, 12), item, 20)
    meshes = [_mesh_object(1, _prism(rim, 0.0, base_height)), _mesh_object(2, _prism(rim, base_height, total_height))]
    settings = f"{_HEADER}<config>{_object_settings(3, name, base_filament, art_filament, 1, 2)}</config>\n"
    return _package(root, objects_path, meshes, settings, _3MF_VERSION_TAG)


def plate_stride(bed_width: float) -> float:
    """How far apart plates sit along X in the slicer's world; two plates share one row."""
    return bed_width * (1 + PLATE_GAP_SHARE)


def sampler_3mf(objects: list, base_height: float, total_height: float, bed_width: float = 256.0, tower: tuple = SAMPLER_TOWER) -> bytes:
    """A published project of many two-part objects on several plates; the user's presets stay selected.

    `objects` holds dicts with name, rim, base_filament, art_filament, plate (1-based) and position
    (mm on that plate). `tower` is the prime tower's place on every plate.
    """
    objects_path = f"/3D/Objects/{SAMPLER_MESHES}"
    meshes, components, items, settings = [], [], [], []
    plates: dict = {}
    for number, entry in enumerate(objects, start=1):
        base_id, art_id, object_id = 2 * number - 1, 2 * number, _SAMPLER_OBJECT_IDS + number
        meshes.append(_mesh_object(base_id, _prism(entry["rim"], 0.0, base_height)))
        meshes.append(_mesh_object(art_id, _prism(entry["rim"], base_height, total_height)))
        components.append(
            _two_parts(object_id, objects_path, base_id, art_id, _SAMPLER_COMPONENT_UUIDS + base_id, _SAMPLER_COMPONENT_UUIDS + art_id)
        )
        x = entry["position"][0] + (entry["plate"] - 1) * plate_stride(bed_width)
        y = entry["position"][1]
        items.append(
            f'<item objectid="{object_id}" p:UUID="{_uuid(_SAMPLER_ITEM_UUIDS + number)}" '
            f'transform="1 0 0 0 1 0 0 0 1 {x:.3f} {y:.3f} 0" printable="1"/>'
        )
        settings.append(_object_settings(object_id, entry["name"], entry["base_filament"], entry["art_filament"], base_id, art_id))
        plates.setdefault(entry["plate"], []).append(
            f'<model_instance><metadata key="object_id" value="{object_id}"/><metadata key="instance_id" value="0"/>'
            f'<metadata key="identify_id" value="{_SAMPLER_INSTANCE_IDS + number}"/></model_instance>'
        )
    for plate in sorted(plates):
        settings.append(
            f'<plate><metadata key="plater_id" value="{plate}"/>'
            f'<metadata key="plater_name" value={quoteattr(SAMPLER_PLATE_NAME.format(plate=plate))}/>'
            f'<metadata key="locked" value="false"/>{"".join(plates[plate])}</plate>'
        )
    root = _root_model(_published_tags(len(plates), tower), "".join(components), "".join(items), _SAMPLER_ITEM_UUIDS)
    return _package(root, objects_path, meshes, f"{_HEADER}<config>{''.join(settings)}</config>\n", "")
