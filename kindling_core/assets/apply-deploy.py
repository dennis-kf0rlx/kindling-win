#!/usr/bin/env python3
"""Apply a JSON deployment profile to an OPNsense config.xml.

Usage: apply-deploy.py <deploy.json> <config.xml> [--dry-run]

Standard library only (json, xml.etree.ElementTree), so it runs inside the
OPNsense live/installed image without extra packages.

Profile schema (see assets/deploy.schema.json):

  {
    "target_disk": "auto" | "<disk>",
    "shutdown": "halt" | "reboot",
    "interfaces": {"wan": "igc0", "lan": "igc1"},
    "wan": {"mode": "dhcp" | "static", "ip": "", "subnet": 24, "gateway": ""},
    "lan": {"ip": "192.168.77.1", "subnet": 24,
            "dhcp_start": "192.168.77.100", "dhcp_end": "192.168.77.199"},
    "system": {"hostname": "opnsense", "domain": "internal",
               "ssh_lan": true, "ssh_pubkey": "ssh-ed25519 ...",
               "root_password_hash": "$2y$10$..."}
  }

`ssh_pubkey` may be a literal OpenSSH one-line key or a base64-encoded copy;
base64 is detected when the value does not start with a known key prefix.
config.xml stores <authorizedkeys> base64-encoded; auth.inc decodes it.
"""
from __future__ import annotations

import base64
import binascii
import ipaddress
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

WAN_GATEWAY_NAME = "WAN_DEPLOY"
ROLES = ("wan", "lan")
TOP_KEYS = {"target_disk", "shutdown", "interfaces", "wan", "lan", "system"}
HOSTNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,62}$")


class ProfileError(Exception):
    """Raised for an invalid deploy profile."""


def _address(value: str, what: str) -> ipaddress.IPv4Address:
    try:
        return ipaddress.IPv4Address(value)
    except ValueError:
        raise ProfileError(f"{what} is not a valid IPv4 address: {value!r}") from None


def _subnet_ok(value) -> bool:
    return (isinstance(value, int) and not isinstance(value, bool)
            and 1 <= value <= 32)


def validate(profile: dict) -> None:
    if not isinstance(profile, dict):
        raise ProfileError("profile must be a JSON object")
    unknown = set(profile) - TOP_KEYS
    if unknown:
        raise ProfileError(f"unknown top-level keys: {', '.join(sorted(unknown))}")
    disk = profile.get("target_disk", "auto")
    if not isinstance(disk, str) or not disk:
        raise ProfileError("target_disk must be a non-empty string")
    shutdown = profile.get("shutdown", "halt")
    if shutdown not in ("halt", "reboot"):
        raise ProfileError("shutdown must be 'halt' or 'reboot'")

    interfaces = profile.get("interfaces", {})
    if not isinstance(interfaces, dict):
        raise ProfileError("interfaces must be an object")
    for role, device in interfaces.items():
        if role not in ROLES:
            raise ProfileError(
                f"interfaces: unknown role {role!r}; only wan and lan are "
                f"configured here, extra ports are set up in the GUI later")
        if not isinstance(device, str) or not re.match(r"^[a-z0-9]+$", device):
            raise ProfileError(f"interfaces.{role} must be a device name")

    wan = profile.get("wan", {})
    if not isinstance(wan, dict):
        raise ProfileError("wan must be an object")
    mode = wan.get("mode", "dhcp")
    if mode not in ("dhcp", "static"):
        raise ProfileError("wan.mode must be 'dhcp' or 'static'")
    if mode == "static" and not str(wan.get("ip") or "").strip():
        raise ProfileError("wan.mode is static but wan.ip is empty")
    if "subnet" in wan and not _subnet_ok(wan["subnet"]):
        raise ProfileError("wan.subnet must be an integer from 1 to 32")
    if mode == "static":
        _address(str(wan.get("ip") or ""), "wan.ip")
        if str(wan.get("gateway") or "").strip():
            _address(str(wan.get("gateway")), "wan.gateway")
    for key in ("ip", "gateway"):
        if key in wan and not isinstance(wan[key], str):
            raise ProfileError(f"wan.{key} must be a string")

    lan = profile.get("lan", {})
    if not isinstance(lan, dict):
        raise ProfileError("lan must be an object")
    if not str(lan.get("ip") or "").strip():
        raise ProfileError("lan.ip is required")
    if not _subnet_ok(lan.get("subnet", 24)):
        raise ProfileError("lan.subnet must be an integer from 1 to 32")
    for key in ("ip", "dhcp_start", "dhcp_end"):
        if key in lan and not isinstance(lan[key], str):
            raise ProfileError(f"lan.{key} must be a string")
    lan_ip = _address(str(lan.get("ip") or ""), "lan.ip")
    start = str(lan.get("dhcp_start") or "").strip()
    end = str(lan.get("dhcp_end") or "").strip()
    if bool(start) != bool(end):
        raise ProfileError("lan.dhcp_start and lan.dhcp_end must be given together")
    if start and end:
        first = _address(start, "lan.dhcp_start")
        last = _address(end, "lan.dhcp_end")
        network = ipaddress.IPv4Network(
            f"{lan_ip}/{lan.get('subnet', 24)}", strict=False)
        for label, address in (("lan.dhcp_start", first), ("lan.dhcp_end", last)):
            if address not in network:
                raise ProfileError(f"{label} {address} is outside {network}")
        if first > last:
            raise ProfileError("lan.dhcp_start must not be after lan.dhcp_end")

    system = profile.get("system", {})
    if not isinstance(system, dict):
        raise ProfileError("system must be an object")
    hostname = str(system.get("hostname") or "")
    if hostname and not HOSTNAME_RE.match(hostname):
        raise ProfileError("system.hostname is not a valid host name")
    if "ssh_lan" in system and not isinstance(system["ssh_lan"], bool):
        raise ProfileError("system.ssh_lan must be a boolean")
    if "ssh_pubkey" in system and not isinstance(system["ssh_pubkey"], str):
        raise ProfileError("system.ssh_pubkey must be a string")
    if "root_password_hash" in system:
        value = system["root_password_hash"]
        if not isinstance(value, str) or not BCRYPT_RE.match(value):
            raise ProfileError(
                "system.root_password_hash must be a bcrypt hash "
                "($2y$10$...), as OPNsense stores it in config.xml")


def child(parent: ET.Element, tag: str, text=None) -> ET.Element:
    node = parent.find(tag)
    if node is None:
        node = ET.SubElement(parent, tag)
    if text is not None:
        node.text = str(text)
    return node


def drop(parent: ET.Element, tag: str) -> None:
    node = parent.find(tag)
    if node is not None:
        parent.remove(node)


def decode_key(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    if value.startswith(("ssh-", "ecdsa-", "sk-")):
        return value
    try:
        raw = base64.b64decode(value, validate=True).decode("utf-8", "strict")
    except (binascii.Error, ValueError):
        return value
    return raw.strip()


VIRTUAL_PREFIXES = (
    "lo", "enc", "pflog", "pfsync", "tun", "tap", "bridge", "wg", "gif",
    "gre", "stf", "vlan", "ovpns", "ipsec", "epair", "lagg",
)

BCRYPT_RE = re.compile(r"^\$2[aby]\$\d{2}\$[./A-Za-z0-9]{53}$")


def _usable(names: list[str]) -> list[str]:
    return [n for n in names if n and not n.startswith(VIRTUAL_PREFIXES)]


def choose_interfaces(nics: list[str], pci: set[str]) -> dict[str, str]:
    """Pick WAN/LAN for the common layouts.

    Built-in ports show up on the PCI bus; USB adapters do not.  The usual
    appliance is one built-in port plus one USB NIC, so built-in becomes WAN and
    USB becomes LAN.  Anything ambiguous is left to the profile.
    """
    names = _usable(nics)
    if not names:
        return {}
    if len(names) == 1:
        raise ProfileError(
            "only one network port found; a firewall needs at least two "
            "(built-in WAN plus USB LAN is the usual setup)")
    builtin = [n for n in names if n in pci]
    usb = [n for n in names if n not in pci]
    wan = builtin[0] if builtin else names[0]
    lan = next((n for n in usb if n != wan), None)
    if lan is None:
        lan = next(n for n in names if n != wan)
    return {"wan": wan, "lan": lan}


def list_interfaces() -> list[str]:
    if not sys.platform.startswith("freebsd"):
        return []
    try:
        out = subprocess.run(["ifconfig", "-l"], capture_output=True, text=True,
                             check=True).stdout
        return out.split()
    except Exception:
        return []


def pci_interfaces() -> set[str]:
    if not sys.platform.startswith("freebsd"):
        return set()
    try:
        out = subprocess.run(["pciconf", "-l"], capture_output=True, text=True,
                             check=True).stdout
    except Exception:
        return set()
    names = set()
    for line in out.splitlines():
        name = line.split("@", 1)[0].strip()
        if name:
            names.add(name)
    return names


def auto_interfaces() -> dict[str, str]:
    mapping = choose_interfaces(list_interfaces(), pci_interfaces())
    if mapping:
        print(f"apply-deploy: auto interfaces wan={mapping['wan']} "
              f"lan={mapping['lan']}", file=sys.stderr)
    return mapping


def present_interfaces() -> set[str]:
    """Devices available on this system, or an empty set when unknown.

    OPNsense runs the interface assignment wizard when the config references a
    device that is not present (is_interface_mismatch), which silently rewrites
    WAN/LAN.  The installer therefore only assigns devices that exist here;
    the live system and the installed system have the same hardware.
    """
    if not sys.platform.startswith("freebsd"):
        return set()
    try:
        out = subprocess.run(["ifconfig", "-l"], capture_output=True, text=True,
                             check=True).stdout
        return set(out.split())
    except Exception:
        return set()


def set_interfaces(root: ET.Element, mapping: dict) -> None:
    ifaces = root.find("interfaces")
    if ifaces is None:
        ifaces = ET.SubElement(root, "interfaces")
    present = present_interfaces()
    for role in ROLES:
        device = mapping.get(role)
        if not device:
            continue
        if present and device not in present:
            raise ProfileError(
                f"interface {role}={device} is not present on this system "
                f"(available: {' '.join(sorted(present))})")
        node = ifaces.find(role)
        if node is None:
            node = ET.SubElement(ifaces, role)
        child(node, "if", device)
        child(node, "enable", "1")


def set_gateway(root: ET.Element, wan: dict) -> None:
    address = (wan.get("gateway") or "").strip()
    if wan.get("mode", "dhcp") != "static" or not address:
        return
    gateways = root.find("gateways")
    if gateways is None:
        gateways = ET.SubElement(root, "gateways")
    item = None
    for candidate in gateways.findall("gateway_item"):
        name = candidate.find("name")
        if name is not None and (name.text or "") == WAN_GATEWAY_NAME:
            item = candidate
            break
    if item is None:
        item = ET.SubElement(gateways, "gateway_item")
        child(item, "name", WAN_GATEWAY_NAME)
        child(item, "interface", "wan")
        child(item, "ipprotocol", "inet")
    child(item, "gateway", address)
    node = root.find("interfaces").find("wan")
    child(node, "gateway", WAN_GATEWAY_NAME)


def set_wan(root: ET.Element, wan: dict) -> None:
    ifaces = root.find("interfaces")
    node = ifaces.find("wan")
    if node is None:
        node = ET.SubElement(ifaces, "wan")
    mode = (wan.get("mode") or "dhcp").lower()
    if mode == "static":
        child(node, "ipaddr", (wan.get("ip") or "").strip())
        child(node, "subnet", wan.get("subnet") or 24)
        set_gateway(root, wan)
    else:
        child(node, "ipaddr", "dhcp")
        child(node, "subnet", wan.get("subnet") or 24)
        drop(node, "gateway")


def set_dhcpd_range(root: ET.Element, start: str, end: str) -> None:
    dhcpd = root.find("dhcpd")
    if dhcpd is None:
        return
    lan = dhcpd.find("lan")
    if lan is None:
        return
    rng = lan.find("range")
    if rng is None:
        rng = ET.SubElement(lan, "range")
    child(rng, "from", start)
    child(rng, "to", end)


def set_dnsmasq_range(root: ET.Element, start: str, end: str) -> None:
    dnsmasq = root.find(".//dnsmasq")
    if dnsmasq is None:
        return
    ranges = dnsmasq.find("dhcp_ranges")
    if ranges is None:
        return
    for entry in list(ranges):
        iface = entry.find("interface")
        if iface is None or (iface.text or "").strip() != "lan":
            continue
        if entry.find("start_addr") is not None:
            child(entry, "start_addr", start)
            child(entry, "end_addr", end)
        elif entry.find("from") is not None:
            child(entry, "from", start)
            child(entry, "to", end)
        else:
            child(entry, "start_addr", start)
            child(entry, "end_addr", end)


def set_lan(root: ET.Element, lan: dict) -> None:
    ifaces = root.find("interfaces")
    node = ifaces.find("lan")
    if node is None:
        node = ET.SubElement(ifaces, "lan")
    child(node, "ipaddr", (lan.get("ip") or "").strip())
    child(node, "subnet", lan.get("subnet") or 24)
    start = (lan.get("dhcp_start") or "").strip()
    end = (lan.get("dhcp_end") or "").strip()
    if start and end:
        set_dhcpd_range(root, start, end)
        set_dnsmasq_range(root, start, end)


def set_system(root: ET.Element, system: dict) -> None:
    node = root.find("system")
    if node is None:
        node = ET.SubElement(root, "system")
    hostname = (system.get("hostname") or "").strip()
    domain = (system.get("domain") or "").strip()
    if hostname:
        child(node, "hostname", hostname)
    if domain:
        child(node, "domain", domain)

    if system.get("ssh_lan", True):
        ssh = node.find("ssh")
        if ssh is None:
            ssh = ET.SubElement(node, "ssh")
        child(ssh, "enabled", "enabled")
        child(ssh, "interfaces", "lan")
        child(ssh, "group", "admins")
        child(ssh, "noauto", "1")
        child(ssh, "permitrootlogin", "1")

    key = decode_key(system.get("ssh_pubkey") or "")
    hash_value = (system.get("root_password_hash") or "").strip()
    if key or hash_value:
        root_user = None
        for user in node.findall("user"):
            name = user.find("name")
            if name is not None and (name.text or "") == "root":
                root_user = user
                break
        if root_user is None:
            raise ProfileError(
                "config has no root user; cannot set ssh key or root password")
        if key:
            encoded = base64.b64encode((key + "\n").encode("utf-8")).decode("ascii")
            child(root_user, "authorizedkeys", encoded)
        if hash_value:
            child(root_user, "password", hash_value)


def apply(deploy: dict, config_path: str, dry_run: bool = False) -> None:
    tree = ET.parse(config_path)
    root = tree.getroot()
    if root.tag != "opnsense":
        raise ProfileError(f"{config_path}: unexpected root element {root.tag!r}")

    mapping = deploy.get("interfaces") or {}
    if not mapping:
        mapping = auto_interfaces()
    set_interfaces(root, mapping)
    set_wan(root, deploy.get("wan") or {})
    set_lan(root, deploy.get("lan") or {})
    set_system(root, deploy.get("system") or {})

    if dry_run:
        ET.indent(tree)
        sys.stdout.write(ET.tostring(root, encoding="unicode") + "\n")
        return
    tmp = f"{config_path}.new"
    tree.write(tmp, encoding="utf-8", xml_declaration=True)
    ET.parse(tmp)  # fail before replacing a good config
    os.replace(tmp, config_path)


def main(argv: list[str]) -> int:
    args = [a for a in argv[1:] if a != "--dry-run"]
    dry_run = "--dry-run" in argv[1:]
    if len(args) != 2:
        print("usage: apply-deploy.py <deploy.json> <config.xml> [--dry-run]",
              file=sys.stderr)
        return 2
    deploy_path, config_path = args
    with open(deploy_path, encoding="utf-8") as handle:
        deploy = json.load(handle)
    try:
        validate(deploy)
        apply(deploy, config_path, dry_run)
    except (ProfileError, ET.ParseError) as exc:
        print(f"apply-deploy: {exc}", file=sys.stderr)
        return 1
    if not dry_run:
        print(f"applied {deploy_path} -> {config_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
