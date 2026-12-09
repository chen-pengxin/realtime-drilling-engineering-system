#!/usr/bin/env python3
"""Send paced WITS Level 0 survey frames to a local TCP connector source."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import socket
import time
from pathlib import Path


def frame(md: float, inclination: float, azimuth: float) -> bytes:
    return (
        "&&\r\n"
        f"0708{md:.3f}\r\n"
        f"0713{inclination:.6f}\r\n"
        f"0715{azimuth:.6f}\r\n"
        "!!\r\n"
    ).encode("ascii")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=19052)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--interval-seconds", type=float, default=2.0)
    parser.add_argument("--csv", type=Path, required=True, help="send-side timestamp log")
    args = parser.parse_args()
    if args.count < 1 or args.interval_seconds <= 0:
        parser.error("count and interval-seconds must be positive")
    args.csv.parent.mkdir(parents=True, exist_ok=True)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((args.host, args.port))
        server.listen(1)
        print(f"LISTENING {args.host}:{args.port}", flush=True)
        peer, address = server.accept()
        print(f"CONNECTED {address[0]}:{address[1]}", flush=True)
        with peer, args.csv.open("w", newline="", encoding="utf-8-sig") as output:
            writer = csv.DictWriter(
                output,
                fieldnames=["index", "md_m", "inclination_deg", "azimuth_deg", "send_epoch_ms", "send_utc"],
            )
            writer.writeheader()
            for index in range(args.count):
                md = float(index * 10)
                inclination = 0.0 if index == 0 else 10.0
                azimuth = 45.0
                send_epoch_ms = time.time_ns() // 1_000_000
                peer.sendall(frame(md, inclination, azimuth))
                writer.writerow(
                    {
                        "index": index + 1,
                        "md_m": f"{md:.3f}",
                        "inclination_deg": f"{inclination:.6f}",
                        "azimuth_deg": f"{azimuth:.6f}",
                        "send_epoch_ms": send_epoch_ms,
                        "send_utc": datetime.fromtimestamp(send_epoch_ms / 1000, timezone.utc).isoformat(),
                    }
                )
                output.flush()
                print(f"SENT {index + 1}/{args.count} epoch_ms={send_epoch_ms}", flush=True)
                time.sleep(args.interval_seconds)
        print("COMPLETE", flush=True)


if __name__ == "__main__":
    main()
