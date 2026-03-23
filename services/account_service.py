"""
Account management service - handles account CRUD and MT5 integration
"""
from typing import Optional, List, Dict, Any
from core.mt5_client import mt5_client
from core.account import Account, AccountRepository
from utils.logging import setup_logging

logger = setup_logging(__name__)

class AccountService:
    """Service for managing trading accounts"""
    
    @staticmethod
    def add_account(broker_id: str, account_number: str, server: str, 
                   login: int, password: str) -> Optional[Account]:
        """
        Add a new trading account
        
        Args:
            broker_id: Broker identifier
            account_number: MT5 account number
            server: MT5 server address
            login: MT5 login
            password: MT5 password
        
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
        
        # Create and save account
        account = Account(
            broker_id=broker_id,
            account_number=account_number,
            server=server,
            balance=account_info.get("balance", 0),
            equity=account_info.get("equity", 0),
            margin=account_info.get("margin", 0),
            margin_free=account_info.get("margin_free", 0),
            leverage=account_info.get("leverage", 100),
            status="active"
        )
        
        try:
            account.save()
            logger.info(f"Account {account_number} added successfully")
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
    def sync_account_balance(account_id: int, login: int, password: str, server: str) -> bool:
        """Update account balance and equity from MT5"""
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
