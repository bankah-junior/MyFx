"""
MT5 terminal discovery - find MetaTrader 5 terminals on this machine and read
which account each one is logged into, without asking for any credentials.

The MetaTrader5 library can attach to an already-running terminal with no
login/password: it simply reads the account the terminal is logged into.
Detection only attaches to terminals that are already running, so it never
starts MT5 on its own.
"""
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

import MetaTrader5 as mt5

from utils.logging import setup_logging

logger = setup_logging(__name__)

TERMINAL_EXE_NAMES = ("terminal64.exe", "terminal.exe")

TRADE_MODES = {
    0: "DEMO",
    1: "CONTEST",
    2: "REAL",
}


@dataclass
class DetectedAccount:
    """Account a running MT5 terminal is logged into"""
    login: int
    server: str
    name: str
    company: str
    currency: str
    trade_mode: int
    balance: float
    equity: float
    margin: float
    margin_free: float
    leverage: int
    terminal_path: str
    terminal_name: str
    connected: bool = True

    @property
    def mode_label(self) -> str:
        return TRADE_MODES.get(self.trade_mode, "UNKNOWN")

    @property
    def is_real(self) -> bool:
        return self.trade_mode == 2

    @property
    def broker_id(self) -> str:
        """Short broker label derived from the company name, e.g. 'XM Global Limited' -> 'XM'"""
        word = (self.company or self.terminal_name or "MT5").split()[0]
        return word.strip(",.") or "MT5"


@dataclass
class TerminalScan:
    """Result of scanning the machine for MT5 terminals"""
    accounts: List[DetectedAccount] = field(default_factory=list)
    # Terminals that are running but have no account logged in (or could not be read)
    unreadable: List[str] = field(default_factory=list)
    # Terminals installed on this machine but not currently running
    not_running: List[str] = field(default_factory=list)


def _normalize(path: str) -> str:
    return os.path.normcase(os.path.normpath(path))


def find_running_terminals() -> List[str]:
    """Return executable paths of running MT5 terminals"""
    names = " OR ".join(f"Name='{n}'" for n in TERMINAL_EXE_NAMES)
    command = (
        f"Get-CimInstance Win32_Process -Filter \"{names}\" | "
        "ForEach-Object { $_.ExecutablePath }"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True, text=True, timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as e:
        logger.error(f"Could not list running MT5 terminals: {e}")
        return []

    paths, seen = [], set()
    for line in result.stdout.splitlines():
        line = line.strip()
        if line and _normalize(line) not in seen:
            seen.add(_normalize(line))
            paths.append(line)
    return paths


def find_installed_terminals() -> List[str]:
    """Return executable paths of MT5 terminals installed for this Windows user"""
    data_root = Path(os.environ.get("APPDATA", "")) / "MetaQuotes" / "Terminal"
    paths, seen = [], set()
    if not data_root.is_dir():
        return paths

    for folder in data_root.iterdir():
        origin = folder / "origin.txt"
        if not origin.is_file():
            continue
        try:
            install_dir = origin.read_text(encoding="utf-16").strip()
        except Exception:
            try:
                install_dir = origin.read_text(encoding="utf-8", errors="ignore").strip()
            except Exception:
                continue
        for exe in TERMINAL_EXE_NAMES:
            exe_path = Path(install_dir) / exe
            if exe_path.is_file() and _normalize(str(exe_path)) not in seen:
                seen.add(_normalize(str(exe_path)))
                paths.append(str(exe_path))
                break
    return paths


def read_terminal_account(terminal_path: str) -> Optional[DetectedAccount]:
    """Attach to a running terminal and read the account it is logged into"""
    try:
        if not mt5.initialize(path=terminal_path, timeout=10000):
            logger.warning(f"Could not attach to {terminal_path}: {mt5.last_error()}")
            return None
        info = mt5.account_info()
        terminal = mt5.terminal_info()
        if info is None or not info.login:
            logger.info(f"No account logged in on {terminal_path}")
            return None
        return DetectedAccount(
            login=int(info.login),
            server=info.server,
            name=info.name,
            company=info.company,
            currency=info.currency,
            trade_mode=int(info.trade_mode),
            balance=float(info.balance),
            equity=float(info.equity),
            margin=float(info.margin),
            margin_free=float(info.margin_free),
            leverage=int(info.leverage),
            terminal_path=terminal_path,
            terminal_name=terminal.name if terminal else Path(terminal_path).parent.name,
            connected=bool(terminal.connected) if terminal else False,
        )
    except Exception as e:
        logger.error(f"Error reading account from {terminal_path}: {e}")
        return None
    finally:
        try:
            mt5.shutdown()
        except Exception:
            pass


def scan_terminals() -> TerminalScan:
    """Find every running terminal, read its account, and list installed-but-closed terminals"""
    scan = TerminalScan()
    running = find_running_terminals()
    running_keys = {_normalize(p) for p in running}

    for path in running:
        account = read_terminal_account(path)
        if account:
            scan.accounts.append(account)
        else:
            scan.unreadable.append(path)

    scan.not_running = [
        p for p in find_installed_terminals() if _normalize(p) not in running_keys
    ]
    logger.info(
        f"MT5 scan: {len(scan.accounts)} account(s), {len(scan.unreadable)} unreadable, "
        f"{len(scan.not_running)} installed but closed"
    )
    return scan


def launch_terminal(terminal_path: str) -> bool:
    """Start an installed MT5 terminal"""
    try:
        subprocess.Popen([terminal_path], cwd=str(Path(terminal_path).parent))
        logger.info(f"Launched MT5 terminal {terminal_path}")
        return True
    except Exception as e:
        logger.error(f"Failed to launch {terminal_path}: {e}")
        return False


def terminal_label(terminal_path: str) -> str:
    """Friendly name for a terminal, from its install folder"""
    return Path(terminal_path).parent.name
