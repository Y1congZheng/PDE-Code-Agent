"""Verify measured output files and scientific-figure metadata without extra installs."""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from PIL import Image


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    data = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    checks = {"has_measured_values": bool(data["solution"]["numerical"]),
              "has_provenance": bool(data.get("provenance")),
              "report_exists": (folder / "report.md").is_file()}
    stems=[stem for stem in ('solution','pointwise_error','convergence')
           if data.get('plot_options',{}).get(stem,stem!='pointwise_error' or (folder/'pointwise_error.png').is_file())]
    for stem in stems:
        with Image.open(folder / f"{stem}.png") as img:
            dpi = img.info.get("dpi", (0, 0))
            checks[stem + "_png_300dpi"] = min(dpi) >= 299
            checks[stem + "_width_7_2in"] = abs(img.width / dpi[0] - 7.2) < 0.03
        root = ET.parse(folder / f"{stem}.svg").getroot()
        ns = {"svg": "http://www.w3.org/2000/svg"}
        checks[stem + "_svg_editable_text"] = len(root.findall(".//svg:text", ns)) > 0
        checks[stem + "_svg_no_raster"] = not root.findall(".//svg:image", ns)
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
