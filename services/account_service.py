"""
Account management service - handles account CRUD and MT5 integration
"""
from typing import Optional, List, Dict, Any, Tuple
from core.mt5_client import mt5_client
from core.mt5_discovery import DetectedAccount
from core.account import Account, AccountRepository
from utils.logging import setup_logging
from utils.encryption import CredentialManager

logger = setup_logging(__name__)

class AccountService:
    """Service for managing trading accounts"""
    
    @staticmethod
    def link_detected_account(detected: DetectedAccount,
                              import_days: int = 0) -> Tuple[Optional[Account], bool, int]:
        """
        Add (or refresh) an account detected from a running MT5 terminal.

        No password is stored: later connections reuse the login saved in that
        terminal. Optionally imports trade history in the same step.

        Returns:
            (account, created, trades_imported)
        """
        existing = AccountRepository.get_by_login(detected.login)
        created = existing is None

        account = existing or Account(
            broker_id=detected.broker_id,
            account_number=str(detected.login),
            server=detected.server,
        )
        account.server = detected.server
        account.login = detected.login
        account.status = "active"
        account.balance = detected.balance
        account.equity = detected.equity
        account.margin = detected.margin
        account.margin_free = detected.margin_free
        account.leverage = detected.leverage
        account.terminal_path = detected.terminal_path
        account.account_name = detected.name
        account.company = detected.company
        account.currency = detected.currency
        account.trade_mode = detected.trade_mode

        try:
            if created:
                account.save()
                logger.info(f"Linked new account {account.account_number} from terminal {detected.terminal_name}")
            account.update()  # also stamps last_sync
        except Exception as e:
            logger.error(f"Failed to link detected account {detected.login}: {e}")
            return None, False, 0

        trades_imported = 0
        if import_days > 0:
            from services.trade_service import TradeService
            trades_imported = TradeService.sync_trades(
                account_id=account.id,
                login=detected.login,
                password=None,
                server=detected.server,
                days_back=import_days,
            )
        return account, created, trades_imported

    @staticmethod
    def add_account(broker_id: str, account_number: str, server: str,
                   login: int, password: Optional[str] = None,
                   save_credentials: bool = False) -> Optional[Account]:
        """
        Add a new trading account manually

        Args:
            broker_id: Broker identifier
            account_number: MT5 account number
            server: MT5 server address
            login: MT5 login
            password: MT5 password. Optional: when left out, MT5 uses the
                password saved in the terminal for this login.
            save_credentials: Whether to save credentials for later use

        Returns:
            Account object if successful, None otherwise
        """
        # Validate connection
        if not mt5_client.initialize(login, password, server):
            logger.error(f"Failed to connect to MT5 for account {account_number}")
            return None
        
        # Get account info from MT5
        account_info = mt5_client.get_account_info()
        if not account_info:
            logger.error(f"Failed to retrieve account info for {account_number}")
            mt5_client.shutdown()
            return None
        
        # Encrypt password if saving credentials
        encrypted_password = None
        if save_credentials and password:
            try:
                encrypted_password = CredentialManager.encrypt_password(password)
            except Exception as e:
                logger.error(f"Failed to encrypt password: {e}")
                # Still create account, just won't save credentials
        
        # Create and save account
        account = Account(
            broker_id=broker_id,
            account_number=account_number,
            server=server,
            login=login,
            password_encrypted=encrypted_password,
            balance=account_info.get("balance", 0),
            equity=account_info.get("equity", 0),
            margin=account_info.get("margin", 0),
            margin_free=account_info.get("margin_free", 0),
            leverage=account_info.get("leverage", 100),
            status="active",
            currency=account_info.get("currency"),
            trade_mode=account_info.get("trading_mode"),
        )
        
        try:
            account.save()
            logger.info(f"Account {account_number} added successfully")
            if save_credentials:
                logger.info(f"Credentials saved for account {account_number}")
            mt5_client.shutdown()
            return account
        except Exception as e:
            logger.error(f"Failed to save account: {e}")
            mt5_client.shutdown()
            return None
    
    @staticmethod
    def remove_account(account_id: int) -> bool:
        """Remove an account"""
        account = AccountRepository.get_by_id(account_id)
        if not account:
            logger.warning(f"Account {account_id} not found")
            return False
        
        if account.delete():
            logger.info(f"Account {account.account_number} removed")
            return True
        return False
    
    @staticmethod
    def sync_account_balance(account_id: int, login: int, password: Optional[str] = None,
                             server: Optional[str] = None) -> bool:
        """Update account balance and equity from MT5 (password optional)"""
        if not mt5_client.initialize(login, password, server):
            logger.error(f"Failed to connect for account {account_id}")
            return False
        
        account_info = mt5_client.get_account_info()
        mt5_client.shutdown()
        
        if not account_info:
            logger.error(f"Failed to get account info for {account_id}")
            return False
        
        account = AccountRepository.get_by_id(account_id)
        if not account:
            return False
        
        account.balance = account_info.get("balance", account.balance)
        account.equity = account_info.get("equity", account.equity)
        account.margin = account_info.get("margin", account.margin)
        account.margin_free = account_info.get("margin_free", account.margin_free)
        
        return account.update()
    
    @staticmethod
    def get_account(account_id: int) -> Optional[Account]:
        """Get account by id"""
        return AccountRepository.get_by_id(account_id)
    
    @staticmethod
    def get_all_accounts() -> List[Account]:
        """Get all accounts"""
        return AccountRepository.get_all()
    
    @staticmethod
    def refresh_balance(account_id: int) -> bool:
        """Refresh an account's balance from MT5 using its saved login (no typing)"""
        creds = AccountService.get_credentials(account_id)
        if not creds:
            return False
        return AccountService.sync_account_balance(
            account_id, creds["login"], creds["password"], creds["server"]
        )

    @staticmethod
    def get_credentials(account_id: int) -> Optional[Dict[str, Any]]:
        """
        Get connection details for an account.

        "password" is the decrypted saved password, or None when no password
        is stored. With None, MT5 uses the password saved in the terminal, so
        terminal-linked accounts never need one. Returns None only when the
        account's MT5 login is unknown.
        """
        account = AccountRepository.get_by_id(account_id)
        if not account or not account.mt5_login:
            return None

        password = None
        if account.password_encrypted:
            try:
                password = CredentialManager.decrypt_password(account.password_encrypted)
            except Exception as e:
                logger.error(f"Failed to decrypt credentials for account {account_id}: {e}")

        return {
            "login": account.mt5_login,
            "password": password,
            "server": account.server,
            "terminal_path": account.terminal_path,
        }
    
    @staticmethod
    def has_saved_credentials(account_id: int) -> bool:
        """Check if account has saved credentials"""
        account = AccountRepository.get_by_id(account_id)
        return bool(account and account.password_encrypted and account.login)
    
    @staticmethod
    def get_account_stats(account_id: int) -> Dict[str, Any]:
        """Get account statistics"""
        account = AccountRepository.get_by_id(account_id)
        if not account:
            return {}
        
        return {
            "account_number": account.account_number,
            "balance": account.balance,
            "equity": account.equity,
            "margin": account.margin,
            "margin_free": account.margin_free,
            "margin_used": account.margin,
            "margin_used_pct": (account.margin / account.equity * 100) if account.equity > 0 else 0,
            "profit": account.equity - account.balance,
            "status": account.status,
            "leverage": account.leverage,
        }
    
    @staticmethod
    def update_account_status(account_id: int, status: str) -> bool:
        """Update account status"""
        account = AccountRepository.get_by_id(account_id)
        if not account:
            return False
        
        account.status = status
        return account.update()
