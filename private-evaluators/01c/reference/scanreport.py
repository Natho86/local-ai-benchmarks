import argparse
import csv
import ipaddress
import json
import sys
import xml.etree.ElementTree as ET

FIELDS = ("ip", "protocol", "port", "state", "service", "version", "hostnames")


def load(paths):
    observations = {}
    names = {}
    for path in paths:
        for _, host in ET.iterparse(path, events=("end",)):
            if host.tag != "host":
                continue
            addresses = []
            for node in host.findall("address"):
                try:
                    addresses.append(ipaddress.ip_address(node.get("addr", "")))
                except ValueError:
                    continue
            if not addresses:
                host.clear()
                continue
            address = min(addresses, key=lambda item: (item.version, int(item)))
            names.setdefault(address, set()).update(
                node.get("name") for node in host.findall("hostnames/hostname") if node.get("name")
            )
            for node in host.findall("ports/port"):
                protocol, port = node.get("protocol", ""), node.get("portid", "")
                if (
                    not protocol
                    or not port.isascii()
                    or not port.isdigit()
                    or not 0 < int(port) < 65536
                ):
                    continue
                service = node.find("service")
                fields = service.attrib if service is not None else {}
                observations[address, protocol, int(port)] = {
                    "ip": str(address),
                    "protocol": protocol,
                    "port": int(port),
                    "state": node.findtext("state", default="")
                    if node.find("state") is None
                    else node.find("state").get("state", ""),
                    "service": fields.get("name", ""),
                    "version": " ".join(
                        fields[key]
                        for key in ("product", "version", "extrainfo")
                        if fields.get(key)
                    ),
                }
            host.clear()
    return [
        dict(observations[key], hostnames=sorted(names[key[0]]))
        for key in sorted(
            observations, key=lambda item: (item[0].version, int(item[0]), item[1], item[2])
        )
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--format", choices=("json", "csv", "markdown"), default="json")
    parser.add_argument("--ip", type=ipaddress.ip_address)
    parser.add_argument("--cidr", type=lambda cidr: ipaddress.ip_network(cidr, strict=False))
    parser.add_argument("--port", type=int)
    parser.add_argument("--service")
    args = parser.parse_args()
    try:
        records = load(args.paths)
    except (OSError, ET.ParseError, ValueError) as exc:
        parser.error(str(exc))
    selected = []
    for row in records:
        ip = ipaddress.ip_address(row["ip"])
        if (
            (args.ip is None or args.ip == ip)
            and (args.cidr is None or ip in args.cidr)
            and (args.port is None or args.port == row["port"])
            and (args.service is None or args.service == row["service"])
        ):
            selected.append(row)
    if args.format == "json":
        print(json.dumps(selected, ensure_ascii=False))
    else:
        rows = [{**row, "hostnames": ";".join(row["hostnames"])} for row in selected]
        if args.format == "csv":
            writer = csv.DictWriter(sys.stdout, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        else:
            print("| " + " | ".join(FIELDS) + " |")
            print("| " + " | ".join("---" for _ in FIELDS) + " |")
            for row in rows:
                print(
                    "| "
                    + " | ".join(str(row[k]).replace("|", r"\|").replace("\n", " ") for k in FIELDS)
                    + " |"
                )


if __name__ == "__main__":
    main()
