#!/usr/bin/env python3
"""
Cisco SSH Config Deployer — step-by-step per-command logging

Features:
- Per-host log files (append) with timestamps
- Global aggregate log (logs/all.log)
- Sends configuration one command at a time exactly as in the file
- No automatic 'conf t', 'wr', or exec detection
- Supports per-line optional port and optional credentials

IP file format:
- Each non-empty line may contain:
    <ip>[:<port>] [<user>@<password>] [# optional comment]
- If credentials are present on the line, they override the prompted credentials for that host.
- Inline comments (starting with #) are ignored for IP/port parsing but preserved for display.

Examples in ip file:
    10.100.2.103:2225 user@password 
    10.100.2.102 user2@pass2
    10.100.2.101:2225
    10.100.2.101
    10.100.2.100 

Behavior:
- Lines starting with '#' are ignored
- Lines with credentials use those credentials; otherwise, global prompted username/password is used
- SSH port defaults to 22 if not specified
"""

from netmiko import ConnectHandler, NetmikoTimeoutException, NetmikoAuthenticationException
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import getpass
import logging
import sys
import time
import argparse
import traceback
from datetime import datetime

# ---------------- Settings ----------------
BASE_DIR = Path(__file__).parent
DEVICE_TYPE = "cisco_ios"
DEFAULT_THREADS = 5
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
AGGREGATE_LOG = LOG_DIR / "all.log"
# ------------------------------------------

# Configure root logger (prints to console)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

def timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def append_host_log(host, text, timestamp_header=True):
    host_file = LOG_DIR / f"{host}.log"
    with host_file.open("a", encoding="utf-8") as f:
        if timestamp_header:
            f.write(f"\n--- {timestamp()} ---\n")
        f.write(text if text is not None else "")
        f.write("\n")

def append_aggregate_log(text):
    with AGGREGATE_LOG.open("a", encoding="utf-8") as f:
        f.write(f"\n--- {timestamp()} ---\n")
        f.write(text if text is not None else "")
        f.write("\n")

def load_lines(path: Path):
    """Load config lines exactly as-is (used for config.txt). Keeps leading/trailing spacing except trailing newline removed."""
    return [line.rstrip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

def load_ip_lines_strip_comments(path: Path):
    """
    Read IP list file and strip inline comments that start with '#'.
    Returns list of cleaned lines (non-empty).
    Example accepted input lines:
      10.100.2.103:2225 user@password
      10.100.2.101    #Switch1-data
    The portion after the first '#' is ignored.
    """
    raw = path.read_text(encoding="utf-8").splitlines()
    cleaned = []
    for line in raw:
        if not line.strip():
            continue
        # split on first '#' and keep left part
        left = line.split('#', 1)[0].strip()
        if left:
            cleaned.append(left)
    return cleaned

def parse_ip_line(line: str, default_port: int):
    """
    Parse a line from ip file.
    Acceptable forms:
      <ip>[:<port>] [<user>@<password>]
    Returns tuple: (host_ip, port, username_or_None, password_or_None)
    """
    parts = line.split()
    if len(parts) == 0:
        return None

    hostport = parts[0]
    username = None
    password = None

    # optional credentials (second part) may exist
    if len(parts) >= 2:
        cred = parts[1]
        if '@' in cred:
            user, pwd = cred.split('@', 1)
            username = user
            password = pwd
        else:
            # if second part doesn't contain @ treat as invalid credential and ignore
            username = None
            password = None

    if ':' in hostport:
        host, port_str = hostport.split(':', 1)
        try:
            port = int(port_str)
        except ValueError:
            logging.warning(f"Invalid port '{port_str}' in line '{line}', using default port {default_port}")
            port = default_port
    else:
        host = hostport
        port = default_port

    return (host.strip(), port, username, password)

def push_config(host, username, password, config_lines, port=22, timeout=20):
    """
    Connect to device and push each line exactly as in the file.
    No automatic config mode or exec detection.
    username/password are the credentials to use for this host.
    """
    run_start = timestamp()
    try:
        device = {
            "device_type": DEVICE_TYPE,
            "host": host,
            "username": username,
            "password": password,
            "port": port,
            "timeout": timeout,
        }

        log_builder = []
        info = f"[{host}:{port}] Connecting... (timeout={timeout})"
        logging.info(info)
        log_builder.append(info)

        conn = ConnectHandler(**device)
        info = f"[{host}:{port}] Connected ✅ (user={username})"
        logging.info(info)
        log_builder.append(info)

        try:
            prompt = conn.find_prompt()
            log_builder.append(f"PROMPT: {prompt}")
        except Exception:
            pass

        # Send each line exactly as-is using send_command (no conf t by netmiko)
        for idx, cmd in enumerate(config_lines, start=1):
            try:
                log_builder.append(f"\n--- CMD {idx}: {cmd} ---")
                # send_command will send exactly the line; it does not automatically run conf t
                cmd_out = conn.send_command(cmd, expect_string=r"#", strip_command=False)
                log_builder.append(cmd_out if cmd_out is not None else "")
                logging.info(f"[{host}:{port}] CMD {idx} sent")
            except Exception as e_cmd:
                err = f"[{host}:{port}] ERROR sending CMD {idx} '{cmd}': {e_cmd}"
                log_builder.append(err)
                log_builder.append(traceback.format_exc())
                logging.error(err)

        # Disconnect
        try:
            conn.disconnect()
            log_builder.append("Disconnected")
            logging.info(f"[{host}:{port}] Disconnected")
        except Exception as e_disc:
            err = f"[{host}:{port}] Warning: error during disconnect: {e_disc}"
            log_builder.append(err)
            log_builder.append(traceback.format_exc())

        # Build final success log text
        success_text = (
            f"RUN START: {run_start}\n"
            f"STATUS: SUCCESS\n\n"
            + "\n".join(log_builder)
            + f"\nRUN END: {timestamp()}\n"
        )

        # per-host log file name: use host (and port) to avoid ambiguity
        append_host_log(f"{host}-{port}", success_text)
        append_aggregate_log(f"[{host}:{port}] SUCCESS\n{success_text}")

        logging.info(f"[{host}:{port}] ✅ Done")
        return (f"{host}:{port}", True)

    except NetmikoAuthenticationException as e_auth:
        err_msg = f"[{host}:{port}] ❌ Auth failed: {e_auth}"
        logging.error(err_msg)
        tb = traceback.format_exc()
        append_host_log(f"{host}-{port}", f"RUN START: {run_start}\nSTATUS: AUTH_FAILED\n{err_msg}\n{tb}\nRUN END: {timestamp()}\n")
        append_aggregate_log(f"[{host}:{port}] AUTH_FAILED: {err_msg}\n{tb}")
        return (f"{host}:{port}", False)

    except NetmikoTimeoutException as e_to:
        err_msg = f"[{host}:{port}] ❌ Timeout: {e_to}"
        logging.error(err_msg)
        tb = traceback.format_exc()
        append_host_log(f"{host}-{port}", f"RUN START: {run_start}\nSTATUS: TIMEOUT\n{err_msg}\n{tb}\nRUN END: {timestamp()}\n")
        append_aggregate_log(f"[{host}:{port}] TIMEOUT: {err_msg}\n{tb}")
        return (f"{host}:{port}", False)

    except Exception as e:
        err_msg = f"[{host}:{port}] ❌ Error: {e}"
        logging.error(err_msg)
        tb = traceback.format_exc()
        append_host_log(f"{host}-{port}", f"RUN START: {run_start}\nSTATUS: EXCEPTION\n{err_msg}\n{tb}\nRUN END: {timestamp()}\n")
        append_aggregate_log(f"[{host}:{port}] EXCEPTION: {err_msg}\n{tb}")
        return (f"{host}:{port}", False)

def print_usage():
    help_text = f"""
Usage:
  python ciscoConfig.py -i <ip_list_file> -c <config_file>

Description:
  Deploys configuration exactly as written in file to multiple Cisco IOS devices.

IP file format:
  Each non-empty line may be one of:
    <ip>[:<port>] [<user>@<password>]
  Examples:
    10.100.2.103:2225 user@password
    10.100.2.102 user2@pass2
    10.100.2.101:2225
    10.100.2.101

If credentials are provided on the line they override the prompted credentials for that host.

Optional Switches:
  -t, --threads  Number of parallel threads (default: {DEFAULT_THREADS})
  -p, --port     SSH port (default: 22)
  --timeout      SSH timeout in seconds (default: 20)
"""
    print(help_text.strip())

def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("-i", "--ipfile", help="IP list file")
    parser.add_argument("-c", "--cfgfile", help="Config file")
    parser.add_argument("-t", "--threads", type=int, default=DEFAULT_THREADS, help="Number of threads (default: 5)")
    parser.add_argument("-p", "--port", type=int, default=22, help="SSH port (default: 22)")
    parser.add_argument("--timeout", type=int, default=20, help="SSH timeout seconds (default: 20)")
    args = parser.parse_args()

    if not args.ipfile or not args.cfgfile:
        print_usage()
        sys.exit(1)

    ip_path = BASE_DIR / args.ipfile
    cfg_path = BASE_DIR / args.cfgfile

    if not ip_path.exists() or not cfg_path.exists():
        logging.error(f"❌ File not found: {ip_path if not ip_path.exists() else cfg_path}")
        sys.exit(1)

    # global credentials (used if per-line credentials not present)
    username = input("Username: ")
    password = getpass.getpass("Password: ")

    # ------------------ Parse IPs with optional port and optional per-line creds --
    raw_ip_list = load_ip_lines_strip_comments(ip_path)
    host_entries = []  # list of tuples: (host, port, username_or_None, password_or_None)

    for entry in raw_ip_list:
        parsed = parse_ip_line(entry, default_port=args.port)
        if parsed:
            host_entries.append(parsed)
    # -------------------------------------------------------------------------------

    config_lines = load_lines(cfg_path)

    logging.info(f"Found {len(host_entries)} devices. Starting...\n")

    start = time.time()
    results = []

    # Submit tasks: for each host decide credentials: per-line if present else global
    with ThreadPoolExecutor(max_workers=args.threads) as pool:
        futures = {}
        for host, port, host_user, host_pass in host_entries:
            use_user = host_user if host_user else username
            use_pass = host_pass if host_pass else password
            futures[pool.submit(push_config, host, use_user, use_pass, config_lines, port=port, timeout=args.timeout)] = f"{host}:{port}"

        for fut in as_completed(futures):
            host_label, ok = fut.result()
            results.append((host_label, ok))

    ok_hosts = [h for h, ok in results if ok]
    fail_hosts = [h for h, ok in results if not ok]
    logging.info("\n========== SUMMARY ==========")
    logging.info(f"✅ Success: {len(ok_hosts)}")
    for h in ok_hosts:
        logging.info(f"  - {h}")
    if fail_hosts:
        logging.info(f"❌ Failed: {len(fail_hosts)}")
        for h in fail_hosts:
            logging.info(f"  - {h}")

    total_time = time.time() - start
    logging.info(f"Total time: {total_time:.1f}s")
    append_aggregate_log(f"Run summary: success={len(ok_hosts)} failed={len(fail_hosts)} total={len(results)} duration={total_time:.1f}s")

if __name__ == "__main__":
    main()
