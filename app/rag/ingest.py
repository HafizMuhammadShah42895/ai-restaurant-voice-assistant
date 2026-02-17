# RAG Document Ingestion Module
# This module handles uploading and processing PDF documents for the RAG (Retrieval-Augmented Generation) system
# It converts PDFs into text chunks and stores them in ChromaDB vector database for semantic search

import os
import shutil
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma

# Path where ChromaDB vector store is persisted on disk
VECTOR_STORE_PATH = "chroma_db"

def get_embedding_function():
    """
    Returns the embedding model used to convert text into vector representations.
    Uses HuggingFace's all-MiniLM-L6-v2 model - a lightweight and efficient sentence transformer.
    """
    return HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")

def clear_vector_store():
    """
    Deletes the entire ChromaDB vector store from disk.
    This removes all embedded document chunks and their metadata.
    Used when admin wants to completely refresh the knowledge base.
    """
    if os.path.exists(VECTOR_STORE_PATH):
        shutil.rmtree(VECTOR_STORE_PATH)
        return "Vector store cleared."
    return "Vector store already empty."

def clear_uploads(uploads_path="uploads"):
    """
    Deletes only PDF files from the specified uploads folder.
    Keeps the folder structure intact but removes all PDF documents.
    
    Args:
        uploads_path: Path to the uploads directory
    """
    if os.path.exists(uploads_path):
        pdf_count = 0
        for file in os.listdir(uploads_path):
            if file.lower().endswith('.pdf'):
                file_path = os.path.join(uploads_path, file)
                if os.path.isfile(file_path):
                    os.remove(file_path)
                    pdf_count += 1
        return f"Deleted {pdf_count} PDF files from {uploads_path}."
    return f"Uploads folder {uploads_path} not found."

def clear_all_uploads():
    """
    Clears PDF files from both upload locations:
    1. Root uploads folder (used for processing)
    2. Static uploads folder (used for web display)
    """
    results = []
    # Clear root uploads folder
    results.append(clear_uploads("uploads"))
    # Clear static uploads folder  
    results.append(clear_uploads("app/static/uploads"))
    return " ".join(results)

def replace_all_documents(pdf_paths):
    """
    Complete document replacement workflow:
    1. Clears existing vector store
    2. Ingests new documents
    This ensures the knowledge base only contains the newly uploaded documents.
    
    Args:
        pdf_paths: List of file paths to PDF documents
    """
    # First, clear vector store and ingest new documents (before clearing folders)
    ingest_result = ingest_documents(pdf_paths, replace_existing=True)
    return f"Vector store cleared and documents ingested. {ingest_result}"

def ingest_documents(pdf_paths, replace_existing=False):
    """
    Main document ingestion pipeline:
    1. Loads PDF files
    2. Splits text into manageable chunks
    3. Converts chunks to embeddings
    4. Stores in ChromaDB vector database
    
    Args:
        pdf_paths: List of PDF file paths to process
        replace_existing: If True, clears existing vector store before ingesting
    
    Returns:
        Success message with statistics about ingested documents
    """
    # Clear existing data if requested
    if replace_existing:
        clear_vector_store()
    
    # Load all PDF documents
    documents = []
    for path in pdf_paths:
        if os.path.exists(path):
            loader = PyPDFLoader(path)
            documents.extend(loader.load())
        else:
            print(f"File not found: {path}")

    if not documents:
        return "No documents to ingest."

    # Split documents into smaller chunks for better retrieval
    # chunk_size: Maximum characters per chunk
    # chunk_overlap: Characters that overlap between chunks (maintains context)
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200
    )
    chunks = text_splitter.split_documents(documents)

    # Get the embedding model
    embedding_function = get_embedding_function()
    
    # Create ChromaDB vector store from document chunks
    # This converts text to embeddings and stores them for semantic search
    db = Chroma.from_documents(
        documents=chunks,
        embedding=embedding_function,
        persist_directory=VECTOR_STORE_PATH
    )
    
    return f"Successfully ingested {len(chunks)} chunks from {len(pdf_paths)} files."
