"""Offline Suricata adapter for the lab's bounded metadata vocabulary."""
import functools
import json
import struct
import subprocess
import tempfile
from pathlib import Path

TECHNIQUES = {
    "Port scanning": "T1046", "Brute force": "T1110",
    "ARP spoofing": "T1557.002", "DoS": "T1498",
    "Unauthorized MQTT": "T0855",
}


@functools.lru_cache(maxsize=32)
def inspect_flags(flags):
    # Single offline UDP record containing only categorical sensor metadata.
    payload = ("|" + "|".join(flags) + "|").encode()
    udp = struct.pack("!HHHH", 40000, 40001, 8+len(payload), 0) + payload
    ip = struct.pack("!BBHHHBBH4s4s", 69, 0, 20+len(udp), 1, 0, 64, 17, 0,
                     bytes([192,0,2,1]), bytes([192,0,2,2]))
    packet = bytes(12) + b"\x08\x00" + ip + udp
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        capture = path / "record.pcap"
        capture.write_bytes(struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 1)
                            + struct.pack("<IIII", 1, 0, len(packet), len(packet)) + packet)
        subprocess.run(["suricata", "--runmode", "single", "-k", "none", "-r", str(capture),
                        "-S", "/lab/app/lab.rules", "-l", tmp], check=True, timeout=12,
                       stdout=subprocess.DEVNULL)
        for line in (path / "eve.json").read_text().splitlines():
            record = json.loads(line)
            if record["event_type"] == "alert":
                return record["alert"]["signature"]
    return ""


def signature(f):
    flags = {"wide": f.ports >= 10, "rejected": f.failures >= 6,
             "binding": f.binding_changed, "busy": f.rate >= 400, "denied": f.denied}
    return inspect_flags(tuple(key for key, active in flags.items() if active))
