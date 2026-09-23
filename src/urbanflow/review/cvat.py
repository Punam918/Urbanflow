from __future__ import annotations

import shutil
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import cv2

from urbanflow.domain.models import ReviewItem


def export_cvat_image_task(items: list[ReviewItem], output_zip: str | Path) -> Path:
    output_path = Path(output_zip)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="urbanflow-cvat-") as temporary:
        root = Path(temporary)
        images_dir = root / "images"
        images_dir.mkdir()
        annotations = ET.Element("annotations")
        ET.SubElement(annotations, "version").text = "1.1"
        meta = ET.SubElement(annotations, "meta")
        task = ET.SubElement(meta, "task")
        ET.SubElement(task, "name").text = "UrbanFlow human review"
        for image_id, item in enumerate(items):
            source = Path(item.image_path)
            destination = images_dir / source.name
            shutil.copy2(source, destination)
            image = cv2.imread(str(source))
            if image is None:
                continue
            height, width = image.shape[:2]
            image_element = ET.SubElement(
                annotations,
                "image",
                id=str(image_id),
                name=f"images/{source.name}",
                width=str(width),
                height=str(height),
            )
            annotation = item.annotation
            bbox = annotation.get("bbox") or annotation.get("annotation", {}).get("bbox")
            label = annotation.get("label", item.reason)
            if isinstance(bbox, dict):
                ET.SubElement(
                    image_element,
                    "box",
                    label=str(label),
                    source="auto",
                    occluded="0",
                    xtl=str(bbox.get("x1", 0)),
                    ytl=str(bbox.get("y1", 0)),
                    xbr=str(bbox.get("x2", width)),
                    ybr=str(bbox.get("y2", height)),
                    z_order="0",
                )
        tree = ET.ElementTree(annotations)
        tree.write(root / "annotations.xml", encoding="utf-8", xml_declaration=True)
        with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in root.rglob("*"):
                if path.is_file():
                    archive.write(path, path.relative_to(root))
    return output_path
