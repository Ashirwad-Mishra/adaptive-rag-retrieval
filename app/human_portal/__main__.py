"""Initialize, operate and serve the portal without changing research artifacts."""

import argparse
from getpass import getpass
import ipaddress
import os
from pathlib import Path
import socket
from threading import Thread
from time import sleep

from .db import Store, configure_round
from .imports import future_units, original_review_units, put_units, unit
from .interchange import backup_database


def addresses():
    result = set()
    try:
        candidates = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        candidates = []
    for row in candidates:
        value = ipaddress.ip_address(row[4][0])
        if not (value.is_loopback or value.is_link_local or value.is_unspecified):
            result.add(str(value))
    return sorted(result)


def demo(store):
    demo_rows = [
        ("practice", "calibration", "Which shelf has the red folder?", "The red folder is on shelf 3."),
        ("desk", "benchmark", "When does the pretend help desk close?", "The pretend help desk closes at 4 pm."),
        ("tray", "sufficiency", "What is in the blue tray?", "The blue tray contains blank cards."),
        ("scene", "answer", "What colour is the sign?", "The sign is yellow."),
        ("drawer", "sufficiency", "Which drawer has the stamps?", "The stamps are in the top drawer."),
        ("expert", "benchmark", "Can the fictional note establish facts outside this room?", "It describes only this room."),
    ]
    examples = []
    for name, kind, question, text in demo_rows:
        answer = {"status":"answered", "claims":[{"text":"The sign is yellow.", "evidence_ids":["P1"]}],
                  "unresolved":[]} if name == "scene" else None
        examples.append(unit("demo-" + name, kind, name, "demo-v1", "demo", question,
                             [{"id":"P1","text":text}], answer, {"artifact_sha256":"1"*64, "scope":"synthetic"},
                             expert_locked=name == "expert"))
    put_units(store, examples)
    with store.db(True) as db:
        configure_round(db, "Synthetic demonstration", ethics="Synthetic fixture only. No institutional approval claimed.",
                        calibration_n=1, workload=3)
    store.approve("demo-practice", "non_expert", True, "calibration", {"clarity":"clear","direct_support":"yes"},
                  "Fictional practice fixture design", True)
    for name in ("desk", "tray", "scene"):
        store.approve("demo-"+name, "non_expert", True, "research", None, "Synthetic demonstration fixture", False)
    store.approve("demo-drawer", "non_expert", True, "qc", {"sufficiency":"sufficient","contradiction":"no"},
                  "Synthetic QC fixture", True)
    store.approve("demo-expert", "expert", False, "research", None, "Synthetic expert workflow fixture", False)
    store.change_round_state("open")
    print("Synthetic student code:", store.issue_code("student")["code"])
    print("Synthetic expert code:", store.issue_code("expert")["code"])


def serve(store, args):
    import uvicorn
    from .web import application
    if not store.path.is_file():
        raise SystemExit("Initialize the local database before starting the portal.")
    if not (1 <= args.port <= 65535 and 1 <= args.admin_port <= 65535 and args.port != args.admin_port):
        raise SystemExit("Choose distinct valid student and administrator ports.")
    hosts = set(addresses()) | set(args.host_name)
    for name in hosts:
        if not isinstance(ipaddress.ip_address(name), ipaddress.IPv4Address):
            raise SystemExit("LAN addresses must be local IPv4 addresses.")
    if args.lan and not hosts:
        raise SystemExit("No local IPv4 address detected. Supply the Wi-Fi adapter address.")
    settings = dict(access_log=False, proxy_headers=False, log_level="warning", timeout_keep_alive=5)
    admin = uvicorn.Server(uvicorn.Config(application(store, "admin"), host="127.0.0.1", port=args.admin_port, **settings))
    reviewer = uvicorn.Server(uvicorn.Config(application(store, "review", hosts if args.lan else ()),
                                              host="0.0.0.0" if args.lan else "127.0.0.1", port=args.port, **settings))
    worker = Thread(target=admin.run, daemon=True)
    worker.start()
    while worker.is_alive() and not admin.started:
        sleep(0.05)
    if not admin.started:
        raise SystemExit("The administrator listener could not start.")
    print(f"Administrator: http://127.0.0.1:{args.admin_port}/", flush=True)
    print(f"Expert review: http://127.0.0.1:{args.admin_port}/expert", flush=True)
    print(f"On this computer: http://127.0.0.1:{args.port}/", flush=True)
    if args.lan:
        for host in sorted(hosts):
            url = f"http://{host}:{args.port}/"
            print(f"Student address: {url}  Connectivity check: {url}health", flush=True)
            if args.qr:
                try:
                    import qrcode
                except ImportError:
                    print("Optional QR library unavailable. Use the printed URL.")
                    continue
                qr = qrcode.QRCode(border=2)
                qr.add_data(url)
                qr.print_ascii(invert=True)
    try:
        reviewer.run()
    finally:
        admin.should_exit = True
        worker.join(timeout=8)


def main():
    default = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "AdaptiveRAG-Human-Evaluation" / "research.sqlite3"
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=default)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init")
    init.add_argument("--demo", action="store_true")
    server = commands.add_parser("serve")
    server.add_argument("--lan", action="store_true")
    server.add_argument("--port", type=int, default=8080)
    server.add_argument("--admin-port", type=int, default=8081)
    server.add_argument("--host-name", action="append", default=[])
    server.add_argument("--qr", action="store_true")
    packet = commands.add_parser("import-packet")
    packet.add_argument("packet", type=Path)
    backup = commands.add_parser("backup")
    backup.add_argument("target", type=Path)
    restore = commands.add_parser("restore")
    restore.add_argument("backup", type=Path)
    handoff = commands.add_parser("validate-export")
    handoff.add_argument("export", type=Path)
    handoff.add_argument("output", type=Path)
    args = parser.parse_args()
    store = Store(args.db)
    if args.command == "init":
        password = getpass("New local administrator password: ")
        if password != getpass("Repeat administrator password: "):
            raise SystemExit("The passwords do not match.")
        store.initialize(password, demo=args.demo)
        if args.demo:
            demo(store)
        else:
            print("Imported pending research units:", put_units(store, original_review_units(args.project.resolve())))
    elif args.command == "import-packet":
        print("Imported pending review units:", put_units(store, future_units(args.packet, args.project)))
    elif args.command == "backup":
        print(backup_database(store.path, args.target))
    elif args.command == "restore":
        print(backup_database(args.backup, store.path))
    elif args.command == "validate-export":
        from app.benchmark_data.portal_handoff import stage_handoff
        print(stage_handoff(store, args.export, args.output))
    else:
        serve(store, args)


if __name__ == "__main__":
    main()
