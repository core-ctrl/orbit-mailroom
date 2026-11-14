import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.utils.config_loader import ConfigLoader
from src.email_parser.imap_reader import ImapEmailReader
from src.utils.logger import setup_logging

def main():
    config = ConfigLoader("config/config.yaml").config
    setup_logging(level="DEBUG")
    
    email_cfg = config.get("email", {})
    imap_server = email_cfg.get("imap_server", "")
    username = email_cfg.get("username", "")

    if not username:
        print("Note: No IMAP credentials set in config/config.yaml or .env. Set EMAIL_ACCOUNT and EMAIL_PASSWORD to test live IMAP.")
        return

    print(f"Connecting to IMAP: {imap_server} as {username}...")
    try:
        reader = ImapEmailReader(email_cfg)
        emails = reader.read_emails()
        print(f"Successfully connected! Found {len(emails)} unread emails.")
        for e in emails[:5]:
            print(f"- {e.get('subject')} from {e.get('sender')}")
            
    except Exception as e:
        print(f"IMAP Test failed: {e}")
        
if __name__ == "__main__":
    main()
