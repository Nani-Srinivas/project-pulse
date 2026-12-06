"""Optional, read-only Jira Cloud connector. Use a test project, not real company data."""
import os

import requests


def load_tickets() -> list:
    base = os.environ["JIRA_URL"].rstrip("/")  # https://yoursite.atlassian.net
    auth = (os.environ["JIRA_EMAIL"], os.environ["JIRA_API_TOKEN"])
    params = {
        "jql": f"project = {os.environ['JIRA_PROJECT']} ORDER BY key",
        "fields": "summary,status,duedate,assignee",
        "maxResults": 100,
    }
    tickets = []
    while True:
        r = requests.get(f"{base}/rest/api/3/search/jql", params=params, auth=auth, timeout=30)
        r.raise_for_status()
        data = r.json()
        for issue in data.get("issues", []):
            f = issue["fields"]
            tickets.append({
                "id": issue["key"],
                "title": f.get("summary"),
                "status": (f.get("status") or {}).get("name"),
                "due": f.get("duedate"),
                "original_due": None,
                "owner": (f.get("assignee") or {}).get("displayName"),
                "note": "",
            })
        if not data.get("nextPageToken"):
            return tickets
        params["nextPageToken"] = data["nextPageToken"]
