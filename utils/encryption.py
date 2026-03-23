"""
Simple encryption/decryption utility for storing credentials securely
Uses Fernet symmetric encryption from cryptography library
"""
import os
from typing import Optional
from cryptography.fernet import Fernet
from utils.logging import setup_logging

logger = setup_logging(__name__)

# Key file location
KEY_FILE = ".credentials_key"

class CredentialManager:
    """Manages encryption and decryption of credentials"""
    
    @staticmethod
    def _get_or_create_key() -> bytes:
        """Get encryption key, create if doesn't exist"""
        if os.path.exists(KEY_FILE):
            with open(KEY_FILE, 'rb') as f:
                return f.read()
        else:
            key = Fernet.generate_key()
            with open(KEY_FILE, 'wb') as f:
                f.write(key)
            logger.info("Generated new encryption key for credentials")
            return key
    
    @staticmethod
    def encrypt_password(password: str) -> str:
        """Encrypt a password and return as string"""
        try:
            key = CredentialManager._get_or_create_key()
            cipher = Fernet(key)
            encrypted = cipher.encrypt(password.encode())
            return encrypted.decode()
        except Exception as e:
            logger.error(f"Encryption failed: {e}")
            raise
    
    @staticmethod
    def decrypt_password(encrypted_password: str) -> str:
        """Decrypt a password from encrypted string"""
        try:
            key = CredentialManager._get_or_create_key()
            cipher = Fernet(key)
            decrypted = cipher.decrypt(encrypted_password.encode())
            return decrypted.decode()
        except Exception as e:
            logger.error(f"Decryption failed: {e}")
            raise
    
    @staticmethod
    def test_encryption() -> bool:
        """Test that encryption/decryption works"""
        try:
            test_password = "test_password_123"
            encrypted = CredentialManager.encrypt_password(test_password)
            decrypted = CredentialManager.decrypt_password(encrypted)
            return decrypted == test_password
        except Exception as e:
            logger.error(f"Encryption test failed: {e}")
            return False
