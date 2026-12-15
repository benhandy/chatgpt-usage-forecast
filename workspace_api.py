"""Read aggregate credit usage from the public ChatGPT Admin API."""
import json
import os
import re
from datetime import datetime, time, timezone
from decimal import Decimal
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def get_page(request):
    try:
        with build_opener(NoRedirect()).open(request, timeout=30) as response:
            return json.load(response, parse_float=Decimal)
    except HTTPError as err:
        hints = {
            401: "Check the workspace Admin key.",
            403: "Check workspace eligibility, key scope and workspace selection.",
            429: "Rate limit reached. Retry after the server's suggested interval.",
        }
        hint = hints.get(err.code, "Check availability and try again.")
        if err.code == 429 and err.headers is not None:
            retry_after = err.headers.get("Retry-After", "").strip()
            if re.fullmatch(r"[0-9]{1,10}", retry_after):
                hint = f"Rate limit reached. Retry after {int(retry_after)}s."
        raise ValueError(f"Daily Usage API returned HTTP {err.code}. {hint}") from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError("Daily Usage API returned invalid JSON. Check the response format and retry.") from None
    except (URLError, OSError, HTTPException):
        raise ValueError("Could not read the complete API response. Check connectivity and retry.") from None


def midnight(day):
    return int(datetime.combine(day, time.min, tzinfo=timezone.utc).timestamp())


def workspace_days(start, cutoff, fetch=get_page):
    workspace = os.environ.get("CHATGPT_WORKSPACE_ID", "").strip()
    key = os.environ.get("CHATGPT_ADMIN_KEY", "").strip()
    if not re.fullmatch(r"[!-~]+", key) or not re.fullmatch(r"[A-Za-z0-9_-]+", workspace):
        raise ValueError("Set CHATGPT_WORKSPACE_ID and CHATGPT_ADMIN_KEY in the process environment.")
    base = f"https://api.chatgpt.com/v1/analytics/workspaces/{workspace}/usage"
    first, end = midnight(start), midnight(cutoff)
    query = {"group": "workspace", "start_time": first, "end_time": end}
    seen = set()
    while True:
        req = Request(base + "?" + urlencode(query), headers={"Authorization": "Bearer " + key, "Accept": "application/json"})
        page = fetch(req)
        if not isinstance(page, dict) or not isinstance(page.get("data"), list) or type(page.get("has_more")) is not bool:
            raise ValueError("Unexpected Daily Usage page format. Check the current Admin API reference.")
        for row in page["data"]:
            if not isinstance(row, dict) or "user_id" not in row or row["user_id"] is not None or row.get("actor") is not None:
                raise ValueError("Expected workspace-level daily rows.")
            stamp = row.get("start_time")
            if type(stamp) is not int or stamp % 86400 or not first <= stamp < end or row.get("end_time") != stamp + 86400:
                raise ValueError("Received a row outside the requested daily UTC buckets.")
            totals = row.get("totals")
            if not isinstance(totals, dict) or totals.get("credits") is None:
                raise ValueError("Credits are unavailable. Verify credit-based billing and retry after reporting refreshes.")
            if totals.get("cost_usd") not in (0, None):
                raise ValueError("Native USD-priced usage is present. This model requires a credit-only cycle.")
            yield datetime.fromtimestamp(stamp, timezone.utc).date(), totals["credits"]
        if not page["has_more"]:
            break
        token = page.get("next_page")
        if not isinstance(token, str) or not token or token in seen:
            raise ValueError("Incomplete pagination. Refresh the full window and try again.")
        seen.add(token)
        query["page"] = token
