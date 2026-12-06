#!/usr/bin/env python3
"""Convert Natural Earth v5.1.2 Admin-0 GeoJSON into compact bundled SVG paths.

Input: https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_110m_admin_0_countries.geojson
Public domain. No network access is performed by this script.
"""
import argparse
import hashlib
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('geojson', type=Path)
parser.add_argument('--output', type=Path, default=Path(__file__).resolve().parents[1] / 'frontend/src/data/world-countries.json')
args = parser.parse_args()
raw = args.geojson.read_bytes()
result = []
for feature in json.loads(raw)['features']:
    props = feature['properties']
    code = props.get('ISO_A2_EH') or props['ISO_A2']
    code = code if code != '-99' else props['ADM0_A3']
    polygons = feature['geometry']['coordinates']
    polygons = polygons if feature['geometry']['type'] == 'MultiPolygon' else [polygons]
    paths = []
    for polygon in polygons:
        for ring in polygon:
            paths.append('M' + 'L'.join(f'{(x + 180) * 2:.1f},{(84 - y) * 2:.1f}' for x, y, *_ in ring) + 'Z')
    if code != 'AQ':
        result.append({'code': code, 'name': props['NAME_EN'], 'path': ''.join(paths)})
args.output.write_text(json.dumps(result, separators=(',', ':')) + '\n')
print(json.dumps({'countries': len(result), 'source_sha256': hashlib.sha256(raw).hexdigest()}))
