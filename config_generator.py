"""Build Cisco router and switch configs from one JSON file.

Usage: python config_generator.py samples/site.json output_folder
"""
import json
import sys
from ipaddress import ip_network
from pathlib import Path

UNUSED_VLAN = 999


def check_site(site):
    """Return a list of mistakes in the plan. Nothing is generated until this is empty."""
    errors = []
    vlans = site["vlans"]
    ids = [v["id"] for v in vlans]
    for vlan_id in sorted({i for i in ids if ids.count(i) > 1}):
        errors.append(f"VLAN {vlan_id} is listed twice")
    for vlan_id in ids:
        if not 2 <= vlan_id <= 1001 or vlan_id == UNUSED_VLAN:
            errors.append(f"VLAN {vlan_id} is not allowed (use 2 to 1001, not {UNUSED_VLAN})")
    networks = []
    for vlan in vlans:
        try:
            net = ip_network(vlan["subnet"])
        except ValueError as error:
            errors.append(f"VLAN {vlan['id']}: {error}")
            continue
        if net.version != 4 or net.prefixlen > 27:
            errors.append(f"VLAN {vlan['id']}: subnet must be IPv4 and /27 or larger")
        errors += [f"VLAN {vlan['id']} overlaps VLAN {other}" for other, n in networks if n.overlaps(net)]
        networks.append((vlan["id"], net))
    if site["management_vlan"] not in ids:
        errors.append(f"Management VLAN {site['management_vlan']} does not exist")
    names = [site["router"]["hostname"]] + [s["hostname"] for s in site["switches"]]
    if len(set(names)) != len(names):
        errors.append("Two devices have the same hostname")
    if len(site["switches"]) > 8:
        errors.append("More than 8 switches do not fit in the reserved addresses")
    for switch in site["switches"]:
        used = set()
        for port in switch["trunks"] + list(switch["access"]):
            if not port.startswith("fa0/") or not port[4:].isdigit() or not 1 <= int(port[4:]) <= switch["ports"]:
                errors.append(f"{switch['hostname']}: port {port} does not exist")
            if port in used:
                errors.append(f"{switch['hostname']}: port {port} is used twice")
            used.add(port)
        for port, vlan_id in switch["access"].items():
            if vlan_id not in ids:
                errors.append(f"{switch['hostname']}: port {port} uses VLAN {vlan_id}, which does not exist")
    return errors


def base(hostname, site):
    management = ip_network(next(v["subnet"] for v in site["vlans"] if v["id"] == site["management_vlan"]))
    return [
        "! Set these by hand first. Passwords do not belong in a file like this:",
        "!   enable secret <password>",
        "!   username <name> secret <password>",
        "!   crypto key generate rsa modulus 2048",
        f"hostname {hostname}",
        f"ip domain-name {site['domain']}",
        "no ip domain-lookup",
        "service password-encryption",
        "no ip http server",
        "ip ssh version 2",
        "banner motd #Authorised access only#",
        f"access-list 10 permit {management.network_address} {management.hostmask}",
        "line con 0", " exec-timeout 5 0", " login local",
        "line vty 0 15", " access-class 10 in", " exec-timeout 5 0", " login local", " transport input ssh",
    ]


def router_config(site):
    uplink = site["router"]["lan_interface"]
    lines = base(site["router"]["hostname"], site)
    lines += [f"interface {uplink}", " description Trunk to switches", " no shutdown"]
    for vlan in site["vlans"]:
        net = ip_network(vlan["subnet"])
        lines += [f"interface {uplink}.{vlan['id']}", f" description {vlan['name']}",
                  f" encapsulation dot1Q {vlan['id']}", f" ip address {net.network_address + 1} {net.netmask}"]
    for vlan in site["vlans"]:
        if vlan.get("dhcp"):
            net = ip_network(vlan["subnet"])
            lines += [f"ip dhcp excluded-address {net.network_address + 1} {net.network_address + 9}",
                      f"ip dhcp pool {vlan['name']}", f" network {net.network_address} {net.netmask}",
                      f" default-router {net.network_address + 1}"]
    return lines


def switch_config(site, number):
    switch = site["switches"][number]
    management = next(ip_network(v["subnet"]) for v in site["vlans"] if v["id"] == site["management_vlan"])
    allowed = ",".join(str(v["id"]) for v in site["vlans"])
    lines = base(switch["hostname"], site)
    for vlan in site["vlans"]:
        lines += [f"vlan {vlan['id']}", f" name {vlan['name']}"]
    lines += [f"vlan {UNUSED_VLAN}", " name UNUSED"]
    for index in range(1, switch["ports"] + 1):
        port = f"fa0/{index}"
        lines.append(f"interface {port}")
        if port in switch["trunks"]:
            lines += [" switchport mode trunk", f" switchport trunk native vlan {UNUSED_VLAN}",
                      f" switchport trunk allowed vlan {allowed}"]
        elif port in switch["access"]:
            lines += [" switchport mode access", f" switchport access vlan {switch['access'][port]}",
                      " switchport port-security", " switchport port-security maximum 2",
                      " switchport port-security violation restrict", " spanning-tree portfast"]
        else:
            lines += [" switchport mode access", f" switchport access vlan {UNUSED_VLAN}", " shutdown"]
    lines += [f"interface vlan {site['management_vlan']}",
              f" ip address {management.network_address + 2 + number} {management.netmask}", " no shutdown",
              f"ip default-gateway {management.network_address + 1}"]
    return lines


def generate(site):
    configs = {site["router"]["hostname"]: router_config(site)}
    for number, switch in enumerate(site["switches"]):
        configs[switch["hostname"]] = switch_config(site, number)
    return {name: "\n".join(lines) + "\nend\n" for name, lines in configs.items()}


def main(source, folder):
    try:
        site = json.loads(Path(source).read_text(encoding="utf-8"))
        errors = check_site(site)
    except (OSError, json.JSONDecodeError) as error:
        sys.exit(f"Cannot read {source}: {error}")
    except (KeyError, TypeError) as error:
        sys.exit(f"{source} has a missing or wrong value: {error}")
    if errors:
        sys.exit("Fix these first. No files were written:\n  " + "\n  ".join(errors))
    Path(folder).mkdir(parents=True, exist_ok=True)
    for name, text in generate(site).items():
        path = Path(folder) / f"{name}.txt"
        path.write_text(text, encoding="utf-8")
        print(f"Wrote {path} ({len(text.splitlines())} lines)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
