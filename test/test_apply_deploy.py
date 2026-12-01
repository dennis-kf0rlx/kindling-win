"""Tests for the interface auto-selection used when deploy.json omits it."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location(
    "apply_deploy", ROOT / "kindling_core" / "assets" / "apply-deploy.py")
apply_deploy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(apply_deploy)


def test_builtin_wan_usb_lan() -> None:
    mapping = apply_deploy.choose_interfaces(["re0", "ue0"], {"re0"})
    assert mapping == {"wan": "re0", "lan": "ue0"}


def test_all_pci_ports() -> None:
    nics = ["igc0", "igc1", "igc2", "igc3"]
    mapping = apply_deploy.choose_interfaces(nics, set(nics))
    assert mapping == {"wan": "igc0", "lan": "igc1"}


def test_usb_only_ports() -> None:
    mapping = apply_deploy.choose_interfaces(["ue0", "ue1"], set())
    assert mapping == {"wan": "ue0", "lan": "ue1"}


def test_virtual_interfaces_ignored() -> None:
    mapping = apply_deploy.choose_interfaces(
        ["lo0", "pflog0", "re0", "ue0"], {"re0"})
    assert mapping == {"wan": "re0", "lan": "ue0"}


def test_single_port_is_an_error() -> None:
    with pytest.raises(apply_deploy.ProfileError):
        apply_deploy.choose_interfaces(["re0"], {"re0"})


def test_vmx_nic_is_not_virtual() -> None:
    mapping = apply_deploy.choose_interfaces(["vmx0", "vmx1"], set())
    assert mapping == {"wan": "vmx0", "lan": "vmx1"}


def test_boolean_subnet_rejected() -> None:
    with pytest.raises(apply_deploy.ProfileError):
        apply_deploy.validate({"lan": {"ip": "192.168.1.1", "subnet": True}})


def test_sample_profile_is_valid() -> None:
    profile = json.loads((ROOT / "kindling_core" / "assets" / "deploy.json").read_text())
    apply_deploy.validate(profile)


def test_root_password_hash_needs_a_root_user(tmp_path: Path) -> None:
    config = tmp_path / "config.xml"
    config.write_text("<opnsense><system/></opnsense>")
    with pytest.raises(apply_deploy.ProfileError):
        apply_deploy.apply({"lan": {"ip": "192.168.1.1"},
                            "system": {"root_password_hash": "$2y$10$" + "a" * 53}},
                           str(config))


def test_root_password_hash_written(tmp_path: Path) -> None:
    config = tmp_path / "config.xml"
    config.write_text("<opnsense><system><user><name>root</name></user>"
                      "</system></opnsense>")
    digest = "$2y$10$" + "a" * 53
    apply_deploy.apply({"lan": {"ip": "192.168.1.1"},
                        "system": {"root_password_hash": digest}}, str(config))
    assert f"<password>{digest}</password>" in config.read_text()


def test_invalid_lan_address_rejected() -> None:
    with pytest.raises(apply_deploy.ProfileError):
        apply_deploy.validate({"lan": {"ip": "192.168.77.256"}})


def test_dhcp_range_must_sit_inside_lan() -> None:
    with pytest.raises(apply_deploy.ProfileError):
        apply_deploy.validate({"lan": {"ip": "192.168.77.1",
                                       "dhcp_start": "10.0.0.10",
                                       "dhcp_end": "10.0.0.20"}})


def test_dhcp_range_order() -> None:
    with pytest.raises(apply_deploy.ProfileError):
        apply_deploy.validate({"lan": {"ip": "192.168.77.1",
                                       "dhcp_start": "192.168.77.150",
                                       "dhcp_end": "192.168.77.120"}})


def test_dhcp_range_needs_both_ends() -> None:
    with pytest.raises(apply_deploy.ProfileError):
        apply_deploy.validate({"lan": {"ip": "192.168.77.1",
                                       "dhcp_start": "192.168.77.100"}})


def test_static_wan_needs_a_real_address() -> None:
    with pytest.raises(apply_deploy.ProfileError):
        apply_deploy.validate({"lan": {"ip": "192.168.77.1"},
                               "wan": {"mode": "static", "ip": "1.2.3.999"}})


def test_only_wan_and_lan_are_accepted() -> None:
    apply_deploy.validate({"lan": {"ip": "192.168.1.1"},
                           "interfaces": {"wan": "igc0", "lan": "igc1"}})
    with pytest.raises(apply_deploy.ProfileError):
        apply_deploy.validate({"lan": {"ip": "192.168.1.1"},
                               "interfaces": {"opt1": "igc2"}})
