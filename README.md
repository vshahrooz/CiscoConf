---
#  Cisco SSH Config Deployer

**Cisco SSH Config Deployer** is a Python-based automation tool that connects to multiple **Cisco IOS** devices via **SSH**,  
pushes configuration **line-by-line**, and logs every step — both **per-device logs** and a **global aggregate log**.

---

##  Features

- 🔹 Deploy configuration to multiple devices simultaneously (multi-threaded)  
- 🔹 Sends commands **one-by-one** and logs each command output  
- 🔹 Creates individual log files per host under `logs/<ip>.log`  
- 🔹 Maintains a global log at `logs/all.log`  
- 🔹 Records start/end timestamps and operation status  
- 🔹 Handles timeouts, authentication failures, and exceptions gracefully  
- 🔹 Generates a final summary of success and failure counts  
- 🔹 **Supports per-host optional SSH port and credentials directly in the IP list file**  
  - If credentials are specified per host, they take priority over global prompted username/password  
  - If no port is specified, the default SSH port (22) is used  
  - Example formats in `ip_list.txt`:
    ```
    10.100.2.103:2225 user@password
    10.100.2.102 user2@pass2
    10.100.2.101:2225
    10.100.2.101
    ```

- 🔹 **No automatic `conf t` or `wr mem`**  
  - Commands are sent **exactly as written** in the configuration file  
  - Allows sending show commands, comments (`!`), or any line without forcing configuration mode

---

##  Requirements

1. **Python 3.8+**  
2. Required package:
   ```bash
   pip install netmiko
   ```
3. SSH access to Cisco IOS devices (with valid credentials)

---

##  Directory Structure

```
project/
│
├── CiscoConfig.py         ← main script
├── ip_list.txt            ← list of device IPs with optional port and credentials
├── config.txt             ← Cisco command list (sent exactly as-is)
└── logs/                  ← logs directory (auto-created)
    ├── all.log
    ├── 192.168.1.1.log
    ├── 192.168.1.2.log
    └── ...
```

---

##  File Formats

### ip_list.txt
Each line represents one device. Optional port and credentials supported:
```
10.100.2.103:2225 user@password
10.100.2.102 user2@pass2
10.100.2.101:2225
10.100.2.101
# Lines starting with # are ignored
```
- If credentials are provided, they override the global username/password prompt for that host  
- If port is not specified, default SSH port 22 is used

### config.txt
Each line is one Cisco command. Sent exactly as written:
```
!
sh int des
!
hostname Branch-Router
interface GigabitEthernet0/0
ip address 192.168.10.1 255.255.255.0
no shut
exit
!
```
- Comments (`!`) or show commands are allowed  
- No automatic entering of config mode or writing memory is performed  

---

##  Usage

```bash
python ciscoConfig.py -i ip_list.txt -c config.txt
```

You will be prompted for credentials (used if per-host credentials are not specified in the IP list):
```
Username: admin
Password: ********
```

---

##  Command-Line Arguments

| Option | Description | Default |
|--------|--------------|----------|
| `-i`, `--ipfile` | Path to IP list file | required |
| `-c`, `--cfgfile` | Path to configuration file | required |
| `-t`, `--threads` | Number of concurrent SSH threads | 5 |
| `-p`, `--port` | Default SSH port (overridden per line if specified) | 22 |
| `--timeout` | SSH connection timeout (seconds) | 20 |

---

##  Examples

### Example 1: Simple deployment to 5 routers
```bash
python ciscoConfig.py -i ip_list.txt -c config.txt
```

### Example 2: 10 parallel threads, custom default port and timeout
```bash
python ciscoConfig.py -i branch_ips.txt -c vlan_config.txt -t 10 -p 2222 --timeout 60
```

### Example 3: Using per-host credentials in IP list
```
10.100.2.103:2225 user@password
10.100.2.102
10.100.2.101:2225 admin@cisco
```
- 10.100.2.103 will login using `user/password`  
- 10.100.2.102 will prompt for global credentials  
- 10.100.2.101 will use `admin/cisco` from the line

---

##  Log Outputs

- **Per-device logs** stored under: `logs/<ip>-<port>.log`  
  - Connection status  
  - Each command sent and its output  
  - Errors and exceptions (if any)  
  - Start/end timestamps  

- **Aggregate log:** `logs/all.log`  
  - Combined output of all device runs  
  - Summary of success/failure counts

---

##  Sample Log Output

```
--- 2025-10-14 08:00:00 ---
[10.100.2.103:2225] Connecting... (timeout=20)
[10.100.2.103:2225] Connected  (user=user)
PROMPT: Router1#
--- CMD 1: ! ---
!
--- CMD 2: sh int des ---
Interface                  Status         Protocol
Gi0/0                      up             up
...
Disconnected
RUN END: 2025-10-14 08:01:12
```

---

##  Notes

- Devices must be reachable via SSH and have SSH enabled  
- Logs are **appended**, not overwritten — useful for audit tracking  
- Use `-p` if your SSH port is non-standard  
- Commands are sent **exactly as written** in the file; no automatic `conf t` or `wr mem`  
- Per-host credentials in IP list override global prompted credentials  

---

##  Future Enhancements

- SSH key-based authentication support  
- `--dry-run` mode for testing without applying changes  
- JSON/CSV output summary  
- Improved error handling for unreachable hosts  

---

##  License

This script is free for educational, lab, and internal automation use.  
Always test configurations in a controlled environment before using in production.
---

