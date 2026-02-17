import os
from dotenv import load_dotenv

load_dotenv()

def parse():

    CONFIG = {}

    """ LLM Section """
    CONFIG["OPENAI_MODEL"] = "gpt-4.1-mini"
    CONFIG["OPENAI_MODEL_SMALL"] = "gpt-5-nano"
    CONFIG["OPENAI_API_KEY"] = os.getenv('OPENAI_API_KEY')

    # Elastic Search
    CONFIG["ELASTIC_HOST"] = os.getenv('ELASTIC_HOST')
    CONFIG["ELASTIC_USER"] = os.getenv('ELASTIC_USER')
    CONFIG["ELASTIC_PASS"] = os.getenv('ELASTIC_PASS')
    # Kibana
    CONFIG["KIBANA_ES_TOKEN"] = os.getenv('KIBANA_ES_TOKEN')
    
    # Database
    CONFIG["POSTGRES_HOST"] = os.getenv('POSTGRES_HOST')
    CONFIG["POSTGRES_PORT"] = os.getenv('POSTGRES_PORT')
    CONFIG["POSTGRES_USER"] = os.getenv('POSTGRES_USER')
    CONFIG["POSTGRES_PASSWORD"] = os.getenv('POSTGRES_PASSWORD')
    CONFIG["POSTGRES_DB"] = os.getenv('POSTGRES_DB')

    return CONFIG