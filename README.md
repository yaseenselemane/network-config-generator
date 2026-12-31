# Network Config Generator

[![tests](https://github.com/yaseenselemane/network-config-generator/actions/workflows/tests.yml/badge.svg)](https://github.com/yaseenselemane/network-config-generator/actions/workflows/tests.yml)

A Python script that builds Cisco router and switch configs from one JSON file. It checks the plan for mistakes first and writes nothing until they are fixed. No packages to install.

## Run it

```
python config_generator.py samples/site.json samples/output
```

From the 14-line sample plan it writes 317 lines of config for one router and two switches. See [samples/output](samples/output).

## What the configs contain

| Device | Settings |
|---|---|
| Router | One sub-interface per VLAN, DHCP for the VLANs that need it |
| Switches | VLANs, trunks, access ports with port security, unused ports shut down, a management address |
| All | SSH only, admin access from the management VLAN only, idle timeout, login banner |

## Mistakes it catches

Overlapping subnets, duplicate VLANs or hostnames, wrong subnet addresses, and ports that do not exist, are used twice, or use a missing VLAN.

## Checked with my own tool

I ran the output through my [cisco-config-checker](https://github.com/yaseenselemane/cisco-config-checker). The only finding on each device is a missing `enable secret`. That is on purpose: passwords do not belong in a file like this, so each config starts with the commands to type by hand.

## Limits

- Set up the user, password and RSA key **before** pasting the rest, or SSH-only access can lock you out.
- It covers one router with switches that have `fa0/x` ports. It does not set up routing protocols, NAT or a WAN link.
- The configs are tested as text. I have not yet loaded them into Packet Tracer or a real device.

## Tests

```
python -m unittest -v
```

GitHub Actions runs them on every push.
