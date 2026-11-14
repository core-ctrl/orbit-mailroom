import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.utils.config_loader import ConfigLoader
from src.rag.knowledge_base import KnowledgeBase
from src.rag.document_loader import DocumentLoader
from src.utils.logger import setup_logging

def main():
    config = ConfigLoader("config/config.yaml").config
    setup_logging(level="INFO")
    
    kb = KnowledgeBase(config["chroma"])
    kb.initialize()
    
    docs_dir = "./data/docs"
    if not os.path.exists(docs_dir):
        print(f"Directory '{docs_dir}' does not exist. Creating it.")
        os.makedirs(docs_dir, exist_ok=True)
        print("Please add .txt, .md, or .pdf files to this directory and run again.")
        return
        
    loader = DocumentLoader()
    docs = loader.load_directory(docs_dir)
    print(f"Loaded {len(docs)} documents.")
    
    if docs:
        report = kb.ingest_documents(docs)
        print(f"Ingestion complete: {report.successful} chunks indexed.")
    else:
        print("No documents found to ingest.")
        
if __name__ == "__main__":
    main()
