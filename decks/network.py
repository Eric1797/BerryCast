"""Network devices: raw ICMP ping (needs root), discovery, history and the status loop."""

import concurrent.futures
import ipaddress
import json
import random
import re
import socket
import struct
import sys
import threading
import time
import uuid

from .config import BASE, LOCK, write_json
from .standby import SB


DEVICES = BASE + "/devices.json"
HOST_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]{0,62}")  # must not start with "-": the value is used as a host name
NET = {"ts": 0, "inet": {"up": None, "ms": None}, "dns": None, "gw": {"ip": None, "up": None, "ms": None}, "devices": []}
HIST = {}  # device id -> last 40 round-trip times (None = no reply)
NET_EVT = threading.Event()


def _checksum(b):
    if len(b) % 2:
        b += b"\0"
    s = sum(struct.unpack("!%dH" % (len(b) // 2), b))
    s = (s >> 16) + (s & 0xFFFF)
    s += s >> 16
    return ~s & 0xFFFF


def ping(host, timeout=1.0):
    """Round-trip time in ms, or None if there was no reply."""
    try:
        ip = socket.gethostbyname(host)
        ident, seq, body = random.randint(1, 0xFFFF), random.randint(1, 0xFFFF), b"decks"
        pkt = struct.pack("!BBHHH", 8, 0, _checksum(struct.pack("!BBHHH", 8, 0, 0, ident, seq) + body), ident, seq) + body
        with socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_ICMP) as s:
            t0 = time.time()
            s.sendto(pkt, (ip, 0))
            while (left := timeout - (time.time() - t0)) > 0:
                s.settimeout(left)
                data, addr = s.recvfrom(1024)
                ihl = (data[0] & 15) * 4
                typ, _, _, rid, rseq = struct.unpack("!BBHHH", data[ihl:ihl + 8])
                if addr[0] == ip and typ == 0 and rid == ident and rseq == seq:
                    return (time.time() - t0) * 1000
    except OSError:  # timeouts and DNS failures too
        pass
    return None


def devices():
    try:
        with open(DEVICES) as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def add_device(name, host):
    name = str(name).strip()[:24]
    if not name or not isinstance(host, str) or not HOST_RE.fullmatch(host):
        raise ValueError("bad device")
    with LOCK:
        ds = devices()
        if len(ds) >= 20:
            raise ValueError("too many devices")
        ds.append({"id": uuid.uuid4().hex[:8], "name": name, "host": host})
        write_json(DEVICES, ds)
    NET_EVT.set()


def del_device(did):
    with LOCK:
        write_json(DEVICES, [d for d in devices() if d["id"] != did])
    HIST.pop(did, None)
    NET_EVT.set()


def default_gateway():
    try:
        with open("/proc/net/route") as f:
            for line in f.read().splitlines()[1:]:
                p = line.split()
                if p[1] == "00000000":
                    return socket.inet_ntoa(struct.pack("<L", int(p[2], 16)))
    except (OSError, IndexError, ValueError):
        pass
    return None


def net_check():
    ds, gw = devices(), default_gateway()
    jobs = {"inet1": "1.1.1.1", "inet2": "8.8.8.8", "gw": gw, **{d["id"]: d["host"] for d in ds}}
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        res = dict(zip(jobs, ex.map(lambda h: ping(h) if h else None, jobs.values())))
    inet = res["inet1"] if res["inet1"] is not None else res["inet2"]
    try:
        socket.getaddrinfo("example.com", 80)
        dns = True
    except OSError:
        dns = False
    out = []
    for d in ds:
        ms = res[d["id"]]
        h = HIST.setdefault(d["id"], [])
        h.append(ms)
        del h[:-40]
        out.append({**d, "up": ms is not None, "ms": None if ms is None else round(ms), "hist": list(h)})
    rd = lambda v: None if v is None else round(v)
    NET.update(ts=time.time(), inet={"up": inet is not None, "ms": rd(inet)}, dns=dns,
               gw={"ip": gw, "up": res["gw"] is not None, "ms": rd(res["gw"])}, devices=out)


def net_loop():
    while True:
        try:
            if not SB["on"]:
                net_check()
        except Exception as e:  # keep the thread alive whatever happens
            print("net check failed:", e, file=sys.stderr, flush=True)
        NET_EVT.wait(20)
        NET_EVT.clear()


def discover():
    """Ping-sweep the local /24, then read the ARP table: [{ip, mac, name}]."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.connect(("10.254.254.254", 1))  # no packet is sent; this only picks the local address
    me = s.getsockname()[0]
    s.close()
    net = ipaddress.ip_network(me + "/24", strict=False)
    with concurrent.futures.ThreadPoolExecutor(48) as ex:
        list(ex.map(lambda h: ping(str(h), 0.6), net.hosts()))
    found = []
    with open("/proc/net/arp") as f:
        for line in f.read().splitlines()[1:]:
            ip, _, flags, mac = line.split()[:4]
            if flags == "0x2" and mac != "00:00:00:00:00:00" and ipaddress.ip_address(ip) in net and ip != me:
                found.append({"ip": ip, "mac": mac, "name": ""})
    found.sort(key=lambda x: ipaddress.ip_address(x["ip"]))
    ex = concurrent.futures.ThreadPoolExecutor(16)
    futs = {ex.submit(socket.gethostbyaddr, x["ip"]): x for x in found}
    done, _ = concurrent.futures.wait(futs, timeout=3)
    for f in done:
        if not f.exception():
            futs[f]["name"] = f.result()[0].split(".")[0]
    ex.shutdown(wait=False)  # slow reverse lookups finish on their own
    return found
