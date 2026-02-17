# RAG Document Retrieval Module
# This module handles querying the vector database to find relevant document chunks
# Uses semantic similarity search to retrieve context for answering user questions

from langchain_chroma import Chroma
from app.rag.ingest import get_embedding_function, VECTOR_STORE_PATH

def query_vector_store(query, k=3):
    """
    Performs semantic similarity search on the ChromaDB vector store.
    
    How it works:
    1. Converts the user's query into an embedding (vector representation)
    2. Searches the vector database for the most similar document chunks
    3. Returns the top k most relevant text chunks
    
    Args:
        query: User's question or search query (string)
        k: Number of most relevant chunks to return (default: 3)
    
    Returns:
        List of text strings containing the most relevant document chunks
        
    Example:
        query = "What are your restaurant hours?"
        results = query_vector_store(query, k=3)
        # Returns top 3 most relevant text chunks from uploaded PDFs
    """
    # Get the same embedding model used during document ingestion
    # This ensures query and documents are in the same vector space
    embedding_function = get_embedding_function()
    
    # Connect to the persisted ChromaDB vector store
    db = Chroma(
        persist_directory=VECTOR_STORE_PATH,
        embedding_function=embedding_function
    )
    
    # Perform similarity search
    # This finds document chunks with embeddings closest to the query embedding
    results = db.similarity_search(query, k=k)
    
    # Extract just the text content from the result documents
    return [doc.page_content for doc in results]
