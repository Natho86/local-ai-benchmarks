import csv
import json
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from .models import Observation


def observations(file: Path) -> Iterator[Observation]:
    with file.open(encoding="utf-8", newline="") as stream:
        match file.suffix.lower():
            case ".csv":
                rows = csv.DictReader(stream)
            case ".json":
                rows = json.load(stream)
                if not isinstance(rows, list):
                    raise ValueError("Expected a JSON array")
            case ".xml":
                root = ET.parse(stream).getroot()
                rows = (
                    {
                        "ip": address.attrib["addr"],
                        "hostname": host.find("hostnames/hostname").get("name", "")
                        if host.find("hostnames/hostname") is not None
                        else "",
                        "observed_at": datetime.fromtimestamp(
                            int(host.get("endtime") or root.attrib["start"]), UTC
                        ).isoformat(),
                    }
                    for host in root.findall("host")
                    if (
                        address := next(
                            (
                                node
                                for node in host.findall("address")
                                if "." in node.get("addr", "")
                                or node.get("addrtype") == "ipv6"
                                or "::" in node.get("addr", "")
                            ),
                            None,
                        )
                    )
                    is not None
                )
            case _:
                raise ValueError("Unsupported file extension")
        yield from (Observation.from_row(row) for row in rows)
