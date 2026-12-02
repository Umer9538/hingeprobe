"""Minimal reader for Android binary XML (the compiled AndroidManifest.xml
inside an APK). Used only when aapt2 is not available.

It decodes the string pool, the resource-id map and start/end element
chunks, which is all a manifest needs. Attribute names that were stripped
from the string pool are recovered from their resource id.
"""

import struct
import zipfile
from typing import Dict, List, Optional

RES_STRING_POOL = 0x0001
RES_XML = 0x0003
RES_XML_START_ELEMENT = 0x0102
RES_XML_END_ELEMENT = 0x0103
RES_XML_RESOURCE_MAP = 0x0180

TYPE_REFERENCE = 0x01
TYPE_STRING = 0x03
TYPE_FLOAT = 0x04
TYPE_INT_DEC = 0x10
TYPE_INT_HEX = 0x11
TYPE_INT_BOOLEAN = 0x12

# android.R.attr ids, used only when an attribute's name was stripped from
# the string pool. Each id below was read from `aapt2 dump xmltree` output
# of a real APK (see tests/fixtures/manifest).
ATTR_IDS = {
    0x01010003: "name",
    0x01010010: "exported",
    0x0101001d: "launchMode",
    0x0101001e: "screenOrientation",
    0x0101001f: "configChanges",
    0x01010024: "value",
    0x01010025: "resource",
    0x0101020c: "minSdkVersion",
    0x0101021b: "versionCode",
    0x0101021c: "versionName",
    0x01010270: "targetSdkVersion",
    0x010104f6: "resizeableActivity",
    0x01010560: "maxAspectRatio",
}


class AxmlError(ValueError):
    pass


def _read_string_pool(data: bytes, off: int) -> List[str]:
    _typ, header_size, _size, count, _styles, flags, strings_start, _styles_start = struct.unpack_from(
        "<HHIIIIII", data, off)
    utf8 = bool(flags & 0x100)
    offsets = struct.unpack_from("<%dI" % count, data, off + header_size)
    base = off + strings_start
    out = []
    for o in offsets:
        p = base + o
        if utf8:
            # utf16 length then utf8 length, each 1 or 2 bytes
            n = data[p]
            p += 2 if n & 0x80 else 1
            n = data[p]
            if n & 0x80:
                n = ((n & 0x7F) << 8) | data[p + 1]
                p += 2
            else:
                p += 1
            out.append(data[p:p + n].decode("utf-8", "replace"))
        else:
            n = struct.unpack_from("<H", data, p)[0]
            p += 2
            if n & 0x8000:
                n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, p)[0]
                p += 2
            out.append(data[p:p + 2 * n].decode("utf-16-le", "replace"))
    return out


def parse_axml(data: bytes) -> Dict:
    """Binary XML -> nested dict tree: {"tag", "attrs": {name: value}, "children": [...]}.

    Attribute values are Python values: str, int, float or bool. Resource
    references become the string "@0x7f0c0000".
    """
    if len(data) < 8:
        raise AxmlError("too short")
    typ, _hs, total = struct.unpack_from("<HHI", data, 0)
    if typ != RES_XML:
        raise AxmlError("not a binary XML file (type 0x%04x)" % typ)
    strings: List[str] = []
    res_map: List[int] = []
    root: Optional[Dict] = None
    stack: List[Dict] = []
    off = 8
    end = min(total, len(data))
    while off + 8 <= end:
        ctype, header_size, size = struct.unpack_from("<HHI", data, off)
        if size < 8:
            raise AxmlError("bad chunk size")
        if ctype == RES_STRING_POOL:
            strings = _read_string_pool(data, off)
        elif ctype == RES_XML_RESOURCE_MAP:
            n = (size - header_size) // 4
            res_map = list(struct.unpack_from("<%dI" % n, data, off + header_size))
        elif ctype == RES_XML_START_ELEMENT:
            body = off + header_size
            _ns, name_idx, attr_start, attr_size, attr_count = struct.unpack_from("<iiHHH", data, body)
            el = {"tag": strings[name_idx], "attrs": {}, "children": []}
            for i in range(attr_count):
                a = body + attr_start + i * attr_size
                _ans, aname, raw_idx, _vsize, _res0, vtype, vdata = struct.unpack_from("<iiiHBBI", data, a)
                name = strings[aname] if 0 <= aname < len(strings) else ""
                if not name and 0 <= aname < len(res_map):
                    rid = res_map[aname]
                    name = ATTR_IDS.get(rid, "attr_0x%08x" % rid)
                if vtype == TYPE_STRING:
                    val = strings[raw_idx] if 0 <= raw_idx < len(strings) else ""
                elif vtype == TYPE_INT_BOOLEAN:
                    val = vdata != 0
                elif vtype == TYPE_FLOAT:
                    val = struct.unpack("<f", struct.pack("<I", vdata))[0]
                elif vtype == TYPE_REFERENCE:
                    val = "@0x%08x" % vdata
                elif vtype in (TYPE_INT_DEC, TYPE_INT_HEX):
                    val = vdata if vdata < 0x80000000 or vtype == TYPE_INT_HEX else vdata - (1 << 32)
                else:
                    val = vdata
                el["attrs"][name] = val
            if stack:
                stack[-1]["children"].append(el)
            else:
                root = el
            stack.append(el)
        elif ctype == RES_XML_END_ELEMENT:
            if stack:
                stack.pop()
        off += size
    if root is None:
        raise AxmlError("no root element")
    return root


def read_manifest_from_apk(apk_path: str) -> Dict:
    with zipfile.ZipFile(apk_path) as z:
        return parse_axml(z.read("AndroidManifest.xml"))
