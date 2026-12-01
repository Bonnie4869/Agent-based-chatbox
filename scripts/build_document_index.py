"""Index prepared English policies, retaining raw documents as provenance."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api.document_store import build_index

if __name__ == '__main__':
    index = build_index()
    print(f"Indexed {len(index['documents'])} documents into {len(index['chunks'])} sections/chunks.")
    print('Retrieval: English lexical matching; raw originals are source references only.')
