from langchain_openai.embeddings import OpenAIEmbeddings
from langchain_openai import ChatOpenAI

from .config import parse

CONFIG = parse()
OPENAI_API_KEY = CONFIG["OPENAI_API_KEY"]
OPENAI_MODEL = CONFIG["OPENAI_MODEL"] or "gpt-4.1-mini"
OPENAI_MODEL_SMALL = CONFIG["OPENAI_MODEL_SMALL"] or "gpt-5-nano"

embedding_model = OpenAIEmbeddings(api_key=OPENAI_API_KEY)

llm_model = ChatOpenAI(
    model=OPENAI_MODEL, temperature=0.3, openai_api_key=OPENAI_API_KEY
)
llm_model_small = ChatOpenAI(
    model=OPENAI_MODEL_SMALL, temperature=1.0, openai_api_key=OPENAI_API_KEY
)

def get_embedding_model():
    """Get the centralized embedding model instance."""
    return embedding_model

def get_llm_model():
    """Get the centralized LLM model instance."""
    return llm_model

def get_small_llm_model():
    """Get the small LLM model instance."""
    return llm_model_small