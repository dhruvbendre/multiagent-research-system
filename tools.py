from langchain.tools import tool
import requests
from bs4 import BeautifulSoup
from tavily import TavilyClient
from tavily.errors import InvalidAPIKeyError, UsageLimitExceededError
import os
from dotenv import load_dotenv
load_dotenv()

@tool
def web_search(query : str) -> str:
    """search the web for resent and reliable information on a topic . returns titles, URLs and snippets"""
    # These errors are raised, not returned: a returned message would be handed to
    # the writer as if it were research.
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise RuntimeError("TAVILY_API_KEY is missing. Add it to the app's secrets.")
    try:
        results = TavilyClient(api_key=api_key).search(query=query, max_results=5, timeout=20)
    except InvalidAPIKeyError as e:
        raise RuntimeError("Tavily rejected TAVILY_API_KEY. Check the key in the app's secrets.") from e
    except UsageLimitExceededError as e:
        raise RuntimeError("Tavily search limit reached. Try again later.") from e
    except Exception as e:
        raise RuntimeError(f"Web search failed: {e}") from e

    if not results.get('results'):
        return "No results found. Try a different query."

    out = []

    for r in results['results']:
        out.append(
            f"Title: {r['title']}\nURL: {r['url']}\nSnippet: {r['content'][:300]}\n"
        )

    return "\n-----\n".join(out)

@tool
def scrape_url(url : str) -> str:
    """scrape and return clean text content from a given URL for deeper reading."""
    try:
        resp = requests.get(url, timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text,"html.parser")
        for tag in soup(["script","style","nav","footer"]):
            tag.decompose()
        return soup.get_text(separator=" ",strip=True)[:3000]
    except Exception as e:
        return f"could not scrape URL: {str(e)}"


