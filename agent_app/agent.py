import os
import json
import google.auth
from google.auth.transport.requests import AuthorizedSession
from google.adk import Agent

# Project & Data Store Configuration
credentials, DEFAULT_PROJECT = google.auth.default()
PROJECT_ID = os.environ.get("GOOGLE_CLOUD_PROJECT", "google.com:driven-saga-417007")
LOCATION = os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
DATA_STORE_ID = os.environ.get("DATA_STORE_ID", "agent-data-store_1751388698434")

authed_session = AuthorizedSession(credentials)

# Load metadata for .txt files
JSON_PATH = os.path.join(os.path.dirname(__file__), "all_151_documents.json")
TXT_DOCUMENTS = []

if os.path.exists(JSON_PATH):
    with open(JSON_PATH, "r", encoding="utf-8") as f:
        all_docs = json.load(f)
        TXT_DOCUMENTS = [d for d in all_docs if d.get("file_name", "").endswith(".txt")]


def search_txt_documents(query: str, max_results: int = 5) -> str:
    """Searches Vertex AI Search Data Store for text document snippets."""
    url = (
        f"https://discoveryengine.googleapis.com/v1/"
        f"projects/{PROJECT_ID}/locations/global/collections/default_collection/"
        f"dataStores/{DATA_STORE_ID}/servingConfigs/default_search:search"
    )
    payload = {
        "query": query,
        "pageSize": max_results * 2,
        "contentSearchSpec": {
            "snippetSpec": {"maxSnippetCount": 3, "returnSnippet": True},
            "summarySpec": {"summaryResultCount": 3, "includeCitations": True}
        }
    }
    resp = authed_session.post(url, json=payload)
    if resp.status_code == 200:
        data = resp.json()
        summary = data.get("summary", {}).get("summaryText", "")
        results = []
        for res in data.get("results", []):
            doc = res.get("document", {})
            struct_data = doc.get("derivedStructData", {})
            title = struct_data.get("title") or doc.get("name", "").split("/")[-1]
            link = struct_data.get("link", "")
            fname = link.split("/")[-1] if "/" in link else title

            if not fname.endswith(".txt"):
                continue

            snippets = struct_data.get("snippets", [])
            snippet_text = "\n".join([s.get("snippet", "") for s in snippets if s.get("snippet")])
            results.append({
                "title": fname,
                "snippet": snippet_text or "No snippet preview available.",
                "gcs_uri": link
            })
            if len(results) >= max_results:
                break

        return json.dumps({"ai_summary": summary, "documents_found": len(results), "results": results})
    return f"Error searching Data Store (HTTP {resp.status_code}): {resp.text}"


# Export root_agent for ADK Reasoning Engine
root_agent = Agent(
    name="auditor_agent",
    model="gemini-2.5-pro",
    instruction=(
        f"You are an AI Auditor Agent connected to Vertex AI Search Data Store '{DATA_STORE_ID}'. "
        "Use `search_txt_documents` to find information, ground your answers in the snippets, "
        "and cite the source .txt document names."
    ),
    tools=[search_txt_documents]
)
