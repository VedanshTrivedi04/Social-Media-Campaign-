"""Allow-list SVG sanitiser: only drawing elements and safe attributes survive."""

from __future__ import annotations

import re
from xml.etree import ElementTree as ET

from defusedxml import ElementTree as SafeET
from defusedxml.common import DefusedXmlException

SVG_NS = "http://www.w3.org/2000/svg"
XLINK_NS = "http://www.w3.org/1999/xlink"

ALLOWED_TAGS = frozenset(
    [
        "svg",
        "g",
        "path",
        "rect",
        "circle",
        "ellipse",
        "line",
        "polyline",
        "polygon",
        "text",
        "tspan",
        "textPath",
        "defs",
        "symbol",
        "use",
        "linearGradient",
        "radialGradient",
        "stop",
        "clipPath",
        "mask",
        "pattern",
        "title",
        "desc",
        "marker",
        "filter",
        "feGaussianBlur",
        "feOffset",
        "feBlend",
        "feColorMatrix",
        "feMerge",
        "feMergeNode",
        "feFlood",
        "feComposite",
    ]
)
ALLOWED_ATTRIBUTES = frozenset(
    [
        "id",
        "class",
        "d",
        "x",
        "y",
        "x1",
        "y1",
        "x2",
        "y2",
        "cx",
        "cy",
        "r",
        "rx",
        "ry",
        "dx",
        "dy",
        "width",
        "height",
        "viewBox",
        "preserveAspectRatio",
        "version",
        "points",
        "transform",
        "fill",
        "fill-opacity",
        "fill-rule",
        "stroke",
        "stroke-width",
        "stroke-linecap",
        "stroke-linejoin",
        "stroke-miterlimit",
        "stroke-dasharray",
        "stroke-dashoffset",
        "stroke-opacity",
        "opacity",
        "color",
        "font-family",
        "font-size",
        "font-weight",
        "font-style",
        "text-anchor",
        "dominant-baseline",
        "letter-spacing",
        "offset",
        "stop-color",
        "stop-opacity",
        "gradientUnits",
        "gradientTransform",
        "spreadMethod",
        "fx",
        "fy",
        "clip-path",
        "clip-rule",
        "mask",
        "maskUnits",
        "clipPathUnits",
        "patternUnits",
        "patternTransform",
        "markerWidth",
        "markerHeight",
        "refX",
        "refY",
        "orient",
        "markerUnits",
        "marker-start",
        "marker-mid",
        "marker-end",
        "filter",
        "filterUnits",
        "stdDeviation",
        "in",
        "in2",
        "result",
        "mode",
        "type",
        "values",
        "operator",
        "flood-color",
        "flood-opacity",
        "href",
    ]
)
_URL_REF = re.compile(r"url\(\s*(['\"]?)(?!#)", re.IGNORECASE)
_SCRIPTY = re.compile(r"javascript:|data:|expression\(", re.IGNORECASE)


class UnsafeSVG(ValueError):
    pass


def _split(name: str) -> tuple[str, str]:
    if name.startswith("{"):
        namespace, local = name[1:].split("}", 1)
        return namespace, local
    return "", name


def _clean(element: ET.Element) -> ET.Element | None:
    namespace, local = _split(element.tag)
    if namespace not in ("", SVG_NS) or local not in ALLOWED_TAGS:
        return None
    copy = ET.Element(f"{{{SVG_NS}}}{local}")
    for name, value in element.attrib.items():
        attr_ns, attr = _split(name)
        if attr_ns not in ("", XLINK_NS) or attr not in ALLOWED_ATTRIBUTES:
            continue
        if attr == "href" and not value.startswith("#"):
            continue
        # A backslash can disguise a CSS `url(` or scheme, so such values are dropped.
        if "\\" in value or _URL_REF.search(value) or _SCRIPTY.search(value):
            continue
        copy.set(attr, value)
    copy.text, copy.tail = element.text, element.tail
    for child in element:
        cleaned = _clean(child)
        if cleaned is not None:
            copy.append(cleaned)
    return copy


def sanitize_svg(data: bytes) -> bytes:
    try:
        root = SafeET.fromstring(data, forbid_dtd=True)
    except (SafeET.ParseError, DefusedXmlException, ValueError) as exc:
        raise UnsafeSVG("The SVG could not be parsed safely") from exc
    if _split(root.tag)[1] != "svg":
        raise UnsafeSVG("The file is not an SVG image")
    cleaned = _clean(root)
    if cleaned is None:
        raise UnsafeSVG("The file is not an SVG image")
    ET.register_namespace("", SVG_NS)
    result: bytes = ET.tostring(cleaned, encoding="utf-8")
    return result
