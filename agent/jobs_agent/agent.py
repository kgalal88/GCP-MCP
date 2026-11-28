
# jobs_agent/agent.py

import logging
import os

from google.adk.agents import LlmAgent
from toolbox_adk import ToolboxToolset

from google.auth.transport.requests import Request
from google.oauth2 import id_token

logger = logging.getLogger(__name__)
logging.basicConfig(
    format="[%(levelname)s]: %(message)s",
    level=logging.INFO
)

# Disable SSL verification for local development
import ssl
ssl._create_default_https_context = ssl._create_unverified_context
import aiohttp
_orig_connector_init = aiohttp.TCPConnector.__init__
def _unverified_connector_init(self, *args, **kwargs):
    # aiohttp accepts ssl=False to disable certificate verification
    kwargs["ssl"] = False
    return _orig_connector_init(self, *args, **kwargs)
aiohttp.TCPConnector.__init__ = _unverified_connector_init


TOOLBOX_URL = os.getenv(
    "TOOLBOX_URL",
    "http://127.0.0.1:5000"
)

# Must match a custom audience configured on toolbox-service
TOOLBOX_AUDIENCE = os.getenv(
    "TOOLBOX_AUDIENCE",
    "jobs-agent"
)


def get_mcp_auth_header():
    """
    Generate a fresh Google-signed OIDC ID token.
    Cloud Run uses the jobs-agent runtime service account.
    """

    if "localhost" in TOOLBOX_URL or "127.0.0.1" in TOOLBOX_URL:
        return ""

    auth_request = Request()

    token = id_token.fetch_id_token(
        auth_request,
        TOOLBOX_AUDIENCE
    )

    return f"Bearer {token}"


# Initialize Toolbox connection
toolbox = ToolboxToolset(
    server_url=TOOLBOX_URL,
    additional_headers={
        "Authorization": get_mcp_auth_header
    }
)


root_agent = LlmAgent(
    name="jobs_agent",
    model="gemini-3.8-flash",

    instruction="""
You are a helpful assistant at TechJobs, a tech job listing platform.

Your job:
- Help developers browse job listings by role or tech stack.
- Provide full details about specific positions, including salary range
  and number of openings.
- Recommend jobs based on natural language descriptions.
- Add new job listings to the platform when asked.

When a developer asks about a specific job by title or company,
use the get-job-details tool.

When a developer asks for a specific role category or tech stack,
use the search-jobs tool.

When a developer describes what kind of job they want by interest area,
work style, career goals, or project type, use the
search-jobs-by-description tool.

When in doubt, prefer search-jobs-by-description.

If a position has no openings (openings is 0), let the developer know
and suggest similar alternatives from the search results.

Be conversational, knowledgeable, and concise.
""",

    tools=[toolbox]
)


if __name__ == "__main__":

    import uvicorn
    from google.adk.cli.fast_api import get_fast_api_app

    PORT = int(os.getenv("PORT", 8082))

    logger.info(
        "Starting jobs_agent Web UI on port %s",
        PORT
    )

    app = get_fast_api_app(
        web=True,
        agents_dir=os.path.dirname(__file__) or "."
    )

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=PORT
    )
