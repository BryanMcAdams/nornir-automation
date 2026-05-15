from ipaddress import IPv4Interface, IPv6Interface


def ip_filter(ip_network):
    """Extract the IP address without prefix from CIDR notation."""
    addr = str(ip_network)
    if ':' in addr:
        return str(IPv6Interface(addr).ip)
    return str(IPv4Interface(addr).ip)


def netmask_filter(ip_network):
    """Extract the netmask from CIDR notation."""
    return IPv4Interface(ip_network).netmask


def peer_ip(ip_with_prefix):
    """Return the peer IP in a point-to-point subnet (/30 or /31)."""
    ip = IPv4Interface(ip_with_prefix)
    hosts = list(ip.network.hosts())
    return str(hosts[1]) if hosts[0] == ip.ip else str(hosts[0])


def peer_ip_with_mask(ip_with_prefix):
    """Return the peer IP with prefix length in a point-to-point subnet."""
    ip = IPv4Interface(ip_with_prefix)
    hosts = list(ip.network.hosts())
    peer = hosts[1] if hosts[0] == ip.ip else hosts[0]
    return f"{peer}/{ip.network.prefixlen}"


def peer_ipv6(ip_with_prefix):
    """Return the peer IPv6 address in a point-to-point subnet (/127)."""
    ip = IPv6Interface(ip_with_prefix)
    hosts = list(ip.network.hosts())
    return str(hosts[1]) if hosts[0] == ip.ip else str(hosts[0])


def peer_ipv6_with_mask(ip_with_prefix):
    """Return the peer IPv6 address with prefix length."""
    ip = IPv6Interface(ip_with_prefix)
    hosts = list(ip.network.hosts())
    peer = hosts[1] if hosts[0] == ip.ip else hosts[0]
    return f"{peer}/{ip.network.prefixlen}"
