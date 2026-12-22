"""WonderPi-compatible UDP LAN discovery, bridge probing, and TCP Wi-Fi provisioning."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import socket
import struct
import time
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Set, Tuple

import httpx

DISCOVER_PAYLOAD = b"LOBOT_NET_DISCOVER"
ROBOT_DISCOVER_PORT = 9027
CLIENT_LISTEN_PORT = 9025
WIFI_PROVISION_PORT = 9026
WIFI_RESET_PORT = 9028
DEFAULT_BRIDGE_PORT = 9040


@dataclass
class DiscoveredDevice:
    ip: str
    device_id: str
    model: str
    hw_rev: str  # "v1.0" or "v2"
    bridge_available: bool = False

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def parse_discovery_payload(raw: bytes) -> Optional[Tuple[str, str, str]]:
    """Parse WonderPi Scanner UDP response `<MODEL_TAG>:<8-char-ID>`.

    Replicates `Scanner.copyOfRange()` from WonderPi 6.0.4:
    locates the last `:` and takes `[0 .. last_colon + 9)`.
    Returns `(device_id, model, hw_rev)` or `None` if malformed / not a device ID.
    """
    if not raw:
        return None
    # Strip trailing NULs/whitespace first, then replicate last-colon + 8 ID chars rule
    cleaned = raw.split(b"\x00", 1)[0].strip()
    colon_idx = cleaned.rfind(b":")
    if colon_idx <= 0:
        return None
    sliced = cleaned[: colon_idx + 9]
    try:
        device_id = sliced.decode("ascii", errors="ignore").strip()
    except Exception:
        return None
    if ":" not in device_id:
        return None
    prefix, suffix = device_id.rsplit(":", 1)
    if not prefix or not suffix:
        return None

    hw_rev = detect_hw_rev(device_id)
    # Strip revision suffixes for display model name per HorizontalListViewAdapter.java
    model = prefix
    for tag in ("_1.0", "_2.0", "_3.0"):
        model = model.replace(tag, "")
    return device_id, model, hw_rev


def detect_hw_rev(device_id: str) -> str:
    """Detect MasterPi v1.0 vs v2 from WonderPi device_id string."""
    return "v1.0" if "1.0" in device_id else "v2"


def is_masterpi_device(device_id: str) -> bool:
    return "MASTERPI" in device_id.upper()


def _get_directed_broadcast_addresses() -> Set[str]:
    """Compute local interface directed subnet broadcasts plus 255.255.255.255."""
    targets: Set[str] = {"255.255.255.255"}

    # Try Linux SIOCGIFADDR / SIOCGIFNETMASK via ioctl on active interfaces
    try:
        import fcntl
        import os

        SIOCGIFADDR = 0x8915
        SIOCGIFNETMASK = 0x891B
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            for iface in os.listdir("/sys/class/net"):
                if iface == "lo":
                    continue
                ifname = iface.encode("utf-8")[:15]
                req = struct.pack("256s", ifname)
                try:
                    ip_bytes = fcntl.ioctl(s.fileno(), SIOCGIFADDR, req)[20:24]
                    mask_bytes = fcntl.ioctl(s.fileno(), SIOCGIFNETMASK, req)[20:24]
                    ip_str = socket.inet_ntoa(ip_bytes)
                    mask_str = socket.inet_ntoa(mask_bytes)
                    net = ipaddress.IPv4Network(f"{ip_str}/{mask_str}", strict=False)
                    targets.add(str(net.broadcast_address))
                except OSError:
                    continue
    except Exception:
        pass

    # Fallback: determine primary outbound interface IP and assume /24 broadcast
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.168.149.1", 9027))
            local_ip = s.getsockname()[0]
            if local_ip and not local_ip.startswith("127."):
                net = ipaddress.IPv4Network(f"{local_ip}/24", strict=False)
                targets.add(str(net.broadcast_address))
    except Exception:
        pass

    return targets


def _udp_scan_sync(
    timeout_s: float = 1.6,
    rounds: int = 4,
    include_non_masterpi: bool = False,
) -> Dict[str, DiscoveredDevice]:
    """Blocking UDP broadcast scan matching WonderPi Scanner.java."""
    found: Dict[str, DiscoveredDevice] = {}
    targets = _get_directed_broadcast_addresses()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            sock.bind(("0.0.0.0", CLIENT_LISTEN_PORT))
        except OSError:
            # Fallback to ephemeral port if :9025 is already occupied
            sock.bind(("0.0.0.0", 0))

        per_round_timeout = min(0.35, max(0.1, timeout_s / max(1, rounds)))
        sock.settimeout(per_round_timeout)
        deadline = time.monotonic() + timeout_s

        for _ in range(rounds):
            if time.monotonic() >= deadline:
                break
            for bcast in targets:
                try:
                    sock.sendto(DISCOVER_PAYLOAD, (bcast, ROBOT_DISCOVER_PORT))
                except OSError:
                    continue

            # Drain up to 10 responses per round (matching Scanner.java)
            round_end = min(deadline, time.monotonic() + per_round_timeout)
            for _ in range(10):
                remaining = round_end - time.monotonic()
                if remaining <= 0:
                    break
                sock.settimeout(remaining)
                try:
                    data, addr = sock.recvfrom(128)
                except socket.timeout:
                    break
                except OSError:
                    break

                parsed = parse_discovery_payload(data)
                if not parsed:
                    continue
                device_id, model, hw_rev = parsed
                if not include_non_masterpi and not is_masterpi_device(device_id):
                    continue
                ip = addr[0]
                found[ip] = DiscoveredDevice(
                    ip=ip,
                    device_id=device_id,
                    model=model,
                    hw_rev=hw_rev,
                    bridge_available=False,
                )
    finally:
        sock.close()

    return found


async def probe_bridge_health(
    host: str,
    bridge_port: int = DEFAULT_BRIDGE_PORT,
    timeout_s: float = 0.6,
) -> Optional[Dict[str, object]]:
    """Probe `http://<host>:<bridge_port>/api/health` to detect pi_bridge."""
    url = f"http://{host}:{bridge_port}/api/health"
    try:
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, dict) and data.get("ok"):
                    return data
    except Exception:
        return None
    return None


async def discover_devices(
    timeout_s: float = 1.6,
    rounds: int = 4,
    bridge_port: int = DEFAULT_BRIDGE_PORT,
    include_non_masterpi: bool = False,
) -> List[Dict[str, object]]:
    """Run WonderPi UDP discovery and probe each discovered IP for pi_bridge."""
    found = await asyncio.to_thread(
        _udp_scan_sync,
        timeout_s=timeout_s,
        rounds=rounds,
        include_non_masterpi=include_non_masterpi,
    )

    if found:
        async def _probe(dev: DiscoveredDevice) -> None:
            health = await probe_bridge_health(dev.ip, bridge_port=bridge_port)
            dev.bridge_available = health is not None

        await asyncio.gather(*(_probe(dev) for dev in found.values()))

    return [dev.to_dict() for dev in sorted(found.values(), key=lambda d: d.ip)]


async def provision_wifi(
    host: str,
    ssid: str,
    password: str,
    port: int = WIFI_PROVISION_PORT,
    timeout_s: float = 5.0,
) -> Dict[str, object]:
    """Send raw UTF-8 JSON Wi-Fi provisioning command over TCP :9026.

    Exact WonderPi payload: `{"setwifi":{"ssid":"...","passwd":"..."}}`
    """
    if not ssid:
        raise ValueError("SSID must not be empty")
    payload = json.dumps(
        {"setwifi": {"ssid": ssid, "passwd": password}},
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")

    reader, writer = await asyncio.wait_for(
        asyncio.open_connection(host, port),
        timeout=timeout_s,
    )
    try:
        writer.write(payload)
        await asyncio.wait_for(writer.drain(), timeout=timeout_s)
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
    return {"ok": True, "host": host, "port": port, "ssid": ssid}


async def reset_wifi(
    host: str,
    port: int = WIFI_RESET_PORT,
    timeout_s: float = 5.0,
) -> Dict[str, object]:
    """Send raw UTF-8 `resetwifi` command over TCP :9028 to switch STA -> AP mode."""
    if host.strip() == "192.168.149.1":
        raise ValueError("Robot is already in AP mode (192.168.149.1); Wi-Fi reset is disabled in AP mode.")
    reader, writer = await asyncio.wait_for(
        asyncio.open_connection(host, port),
        timeout=timeout_s,
    )
    try:
        writer.write(b"resetwifi")
        await asyncio.wait_for(writer.drain(), timeout=timeout_s)
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
    return {"ok": True, "host": host, "port": port}
