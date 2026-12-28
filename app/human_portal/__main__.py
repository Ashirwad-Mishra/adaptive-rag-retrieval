"""Initialize, operate and serve the portal without changing research artifacts."""

import argparse
from getpass import getpass
import ipaddress
import os
import re
import secrets
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from time import sleep

from .db import MIN_PASSWORD_LENGTH, Store, configure_round, settings, validate_admin_password
from .imports import future_units, original_review_units, put_units, unit
from .interchange import backup_database, restore_database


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
        examples.append(unit("demo-" + name, kind, name, "demo-v1:" + name, "demo", question,
                             [{"id":"P1","text":text}], answer,
                             {"artifact_sha256":"1"*64, "scope":"synthetic", "system_id":"demo-system-alt"},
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


def survey_demo(store):
    rows = [
        ("demo-answer-help", "When does the fictional help desk close?", "The help desk closes at 4 pm."),
        ("demo-answer-sign", "What colour is the fictional sign?", "The sign is yellow."),
        ("demo-answer-notice", "Does the fictional evacuation notice specify a meeting point?",
         "The notice directs everyone to the west gate."),
    ]
    put_units(store, [unit(uid, "answer", uid, "fiction-v1", "demo", question, [{"id": "P1", "text": evidence}],
                           {"status": "answered", "claims": [{"text": evidence, "evidence_ids": ["P1"]}],
                            "unresolved": []}, {"artifact_sha256": "1" * 64, "system_id": "demo-system"})
                      for uid, question, evidence in rows])


def serve(store, args):
    import uvicorn
    from .web import application, https_origin
    if not store.path.is_file():
        raise SystemExit("Initialize the local database before starting the portal.")
    if not (1 <= args.port <= 65535 and 1 <= args.admin_port <= 65535 and args.port != args.admin_port):
        raise SystemExit("Choose distinct valid student and administrator ports.")
    try:
        public_origin = https_origin(args.public_origin) if args.public_origin else None
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    hosts = set(addresses()) | set(args.host_name)
    for name in hosts:
        if not isinstance(ipaddress.ip_address(name), ipaddress.IPv4Address):
            raise SystemExit("LAN addresses must be local IPv4 addresses.")
    student_host = getattr(args, "student_host", None)
    if student_host:
        student_host = student_host.lower()
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+", student_host):
            raise SystemExit("Supply a valid DNS name on the student TLS certificate.")
        hosts.add(student_host)
    if args.lan and not hosts:
        raise SystemExit("No local IPv4 address detected. Supply the Wi-Fi adapter address.")
    with store.db() as db:
        mode = settings(db, "mode")
    if mode not in {"demo", "research"} or (args.expect_mode and args.expect_mode != mode):
        raise SystemExit("The database mode does not match the requested portal mode.")
    listener_options = dict(access_log=False, proxy_headers=False, log_level="warning", timeout_keep_alive=5)
    cert = getattr(args, "certfile", None)
    key = getattr(args, "keyfile", None)
    if bool(cert) != bool(key):
        raise SystemExit("Provide both the TLS certificate and key.")
    if args.lan and mode == "research" and not cert:
        raise SystemExit("Research survey over Wi-Fi needs HTTPS for reviewer PINs. Provide a trusted certificate and key.")
    reviewer_options = {**listener_options}
    if cert:
        reviewer_options.update(ssl_certfile=str(cert), ssl_keyfile=str(key))
    scheme = "https" if cert else "http"
    admin = uvicorn.Server(uvicorn.Config(application(store, "admin", survey=True),
                                         host="127.0.0.1", port=args.admin_port, **listener_options))
    reviewer = uvicorn.Server(uvicorn.Config(application(store, "review", hosts if args.lan else (),
                                                        survey=True, public_origin=public_origin),
                                              host="0.0.0.0" if args.lan else "127.0.0.1", port=args.port, **reviewer_options))
    worker = Thread(target=admin.run, daemon=True)
    worker.start()
    while worker.is_alive() and not admin.started:
        sleep(0.05)
    if not admin.started:
        raise SystemExit("The administrator listener could not start.")
    print(f"Administrator: http://127.0.0.1:{args.admin_port}/", flush=True)
    print(f"Reviewer survey: {scheme}://127.0.0.1:{args.port}/", flush=True)
    if public_origin:
        print(f"Trusted public reviewer origin: {public_origin}", flush=True)
    if args.lan:
        for host in ([student_host] if student_host else sorted(hosts)):
            url = f"{scheme}://{host}:{args.port}/"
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
    except KeyboardInterrupt:
        pass
    finally:
        admin.should_exit = True
        worker.join(timeout=8)


def prompt_admin_password():
    try:
        while True:
            password = getpass(f"New local administrator password (at least {MIN_PASSWORD_LENGTH} characters): ")
            try:
                validate_admin_password(password)
            except ValueError as exc:
                print(exc, file=sys.stderr)
                continue
            if password == getpass("Repeat administrator password: "):
                return password
            print("The passwords do not match. Try again.", file=sys.stderr)
    except (EOFError, KeyboardInterrupt):
        raise SystemExit("Administrator setup cancelled.") from None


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
    server.add_argument("--student-host")
    server.add_argument("--public-origin")
    server.add_argument("--certfile", type=Path)
    server.add_argument("--keyfile", type=Path)
    server.add_argument("--disposable-demo", action="store_true")
    server.add_argument("--expect-mode", choices=("research", "demo"))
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
        password = prompt_admin_password()
        records = [] if args.demo else list(original_review_units(args.project.resolve()))
        store.initialize(password, demo=args.demo)
        if args.demo:
            demo(store)
        else:
            print("Imported pending research units:", put_units(store, records))
    elif args.command == "import-packet":
        print("Imported pending review units:", put_units(store, future_units(args.packet, args.project)))
    elif args.command == "backup":
        print(backup_database(store.path, args.target))
    elif args.command == "restore":
        print(restore_database(args.backup, store.path))
    elif args.command == "validate-export":
        from app.benchmark_data.portal_handoff import stage_handoff
        print(stage_handoff(store, args.export, args.output))
    elif args.disposable_demo:
        with TemporaryDirectory(prefix="portal-disposable-demo-") as workspace:
            sandbox = Store(Path(workspace) / "demonstration.sqlite3")
            password = secrets.token_urlsafe(18)
            sandbox.initialize(password, demo=True)
            survey_demo(sandbox)
            print("Temporary demo administrator password:", password, flush=True)
            serve(sandbox, args)
    else:
        serve(store, args)


if __name__ == "__main__":
    main()
