# Nornir Network Automation

A Nornir-based network configuration generation and deployment framework for multi-vendor datacenter and WAN environments.

## Overview

This project demonstrates an enterprise-grade approach to network configuration management using:

- **Nornir** for inventory management and task execution
- **Jinja2** templates for vendor-specific config generation
- **NAPALM/Scrapli** for device communication and deployment
- **Multi-vendor support**: Cisco IOS-XR, NX-OS, Arista EOS, Cisco IOS-XE

## Architecture

```
inventory/          YAML-based device inventory (hosts, groups, defaults)
     │
     ▼
config.py           Nornir initialization + inventory merge
     │
     ▼
Jinja2 Templates    Role-based templates (backbone/fabric/edge/flexvpn)
     │
     ▼
config_gen/         Generated per-device configuration files
     │
     ▼
NAPALM Push         Optional deployment to live devices
```

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Generate configs for all devices (no push)
python projects/nr_generate_and_push.py --dry_run

# Generate config for a single host
python projects/nr_generate_and_push.py --host pe01.nyc1 --dry_run

# Generate configs for a group
python projects/nr_generate_and_push.py --group ProviderEdge --dry_run

# Generate and push to devices
python projects/nr_generate_and_push.py --host pe01.nyc1 --push

# Generate + push with confirmed-commit (IOS-XR only, auto-rollback in 300s)
python projects/nr_generate_and_push.py --host pe01.nyc1 --push --confirmed 300

# Confirm a pending confirmed-commit
python projects/nr_generate_and_push.py --host pe01.nyc1 --confirm
```

## Environment Variables

Create a `.env` file in the project root:

```bash
USERNAME=admin
PASSWORD=your_password
MACSEC_KEY=your_macsec_key
IGP_KEY=your_igp_auth_key
```

## Project Structure

```
nornir-automation/
├── projects/
│   ├── config.py                  # Nornir init + YAML merge
│   ├── nr_generate_and_push.py    # Main: render + optional push
│   ├── nr_push_each_template.py   # Push templates individually (debug)
│   ├── nr_backups.py              # Backup running configs via NAPALM
│   └── utils/
│       ├── ip_adder.py            # Jinja2 IP filters (peer_ip, netmask, etc.)
│       ├── sanitize_config.py     # Strip secrets from generated configs
│       ├── xr_push.py            # IOS-XR push with confirmed-commit
│       ├── diff_display.py        # Rich-formatted diff output
│       └── spinner.py             # Progress animation
├── inventory/
│   ├── defaults.yaml              # Global connection defaults
│   ├── hosts/                     # Per-device YAML files
│   │   ├── backbone/              # P, PE, RR routers (IOS-XR)
│   │   └── fabric/                # Spine, leaf switches (NX-OS/EOS)
│   └── groups/                    # Shared group data
│       ├── backbone/              # Backbone group hierarchy
│       ├── fabric/                # Fabric group hierarchy
│       ├── platforms/             # Platform connection options
│       ├── sites.yaml             # Per-site parameters
│       └── connections.yaml       # NAPALM/Scrapli platform mappings
├── config_templates/
│   └── roles/
│       ├── backbone/              # MPLS WAN templates (IOS-XR)
│       ├── fabric/                # EVPN/VXLAN leaf-spine (NX-OS, EOS)
│       ├── edge/                  # Internet edge / peering (IOS-XR)
│       └── flexvpn/               # Site-to-site VPN (IOS-XE)
└── config_gen/                    # Generated output (gitignored)
```

## Network Types

| Network | Platform | Devices | Purpose |
|---------|----------|---------|---------|
| Backbone | IOS-XR | P, PE, RR routers | MPLS WAN with SR-MPLS, L3VPN, multicast |
| Fabric | NX-OS/EOS | Spine, Leaf, Route Server | EVPN/VXLAN datacenter fabric |
| Edge | IOS-XR | Edge routers | Internet peering, transit, IXP |
| FlexVPN | IOS-XE | VPN concentrators | Site-to-site IPsec tunnels |

## Template Roles

Templates are organized by network type → feature role → platform:

**Backbone** (IOS-XR): BASECONF, DATAPLANE, IGP, BFD, SR-MPLS, BGP, MACSEC, SERVICES
**Fabric** (NX-OS/EOS): BASECONF, DATAPLANE, IGP, BFD, MLAG, BGP, MULTICAST, SERVICES
**Edge** (IOS-XR): BASECONF, DATAPLANE, IGP, BFD, ACL, BGP
**FlexVPN** (IOS-XE): BASECONF, DATAPLANE, CRYPTO, BGP

## Inventory Design

- **Hosts** define per-device data: interfaces, IPs, bundle members, BGP peers
- **Groups** define shared data: ASNs, NTP/DNS/SNMP servers, BFD, multicast RPs
- **Sites** define per-site params: pod ASNs, route servers, EVPN peers
- **Platforms** define connection options for NAPALM and Scrapli

The inventory merge (`config.py`) concatenates all YAML files in subdirectories into a single merged file for Nornir's SimpleInventory plugin.

## Custom Jinja2 Filters

| Filter | Example | Result |
|--------|---------|--------|
| `ip` | `"10.0.0.1/31" \| ip` | `10.0.0.1` |
| `netmask` | `"10.0.0.0/24" \| netmask` | `255.255.255.0` |
| `peer_ip` | `"10.0.0.0/31" \| peer_ip` | `10.0.0.1` |
| `peer_ip_with_mask` | `"10.0.0.0/31" \| peer_ip_with_mask` | `10.0.0.1/31` |
| `peer_ipv6` | `"2001:db8::/127" \| peer_ipv6` | `2001:db8::1` |
| `peer_ipv6_with_mask` | `"2001:db8::/127" \| peer_ipv6_with_mask` | `2001:db8::1/127` |

## Sanitization

Generated configs automatically replace sensitive values (MACsec keys, IGP keys) with `********` before writing to disk. The unsanitized version is held in memory only for the push operation.

## License

MIT
