"""An invented company whose own site names executives but no recruiter.

Everything here is made up. The shapes are those of real Messages API responses, so tests can send
them through the real client with a fake HTTP function.
"""

from __future__ import annotations

from collections.abc import Sequence
from copy import deepcopy
from typing import Any

from medici.discovery import Citation, SearchAnswer
from medici.posting import Posting

POSTING = Posting(
    company="Larkspur Imaging",
    domain="larkspur.example.test",
    title="Junior Software Developer",
    team_text="Cloud team, Python and Django",
    named_contact=None,
)

# Each source is (url, page title, cited text).
MARA = (
    "https://profiles.example.test/in/mara-quill",
    "Mara Quill - Larkspur Imaging | Profiles",
    "Mara Quill. Talent Acquisition Specialist at Larkspur Imaging. Vancouver, British Columbia",
)
OREN = (
    "https://profiles.example.test/in/oren-tansley",
    "Oren Tansley - HR Manager - Larkspur Imaging | Profiles",
    "Oren Tansley - HR Manager at Larkspur Imaging. People, payroll and hiring.",
)
JUNIPER = (
    "https://profiles.example.test/in/juniper-ashdown",
    "Juniper Ashdown - Larkspur Imaging | Profiles",
    "Juniper Ashdown - Software Developer (Python, Django) at Larkspur Imaging",
)
CORIN = (
    "https://profiles.example.test/in/corin-vale",
    "Corin Vale - Profiles",
    "Corin Vale, Software Engineer. After six years at Larkspur Imaging, today was my last day.",
)

PEOPLE_TEXT = """\
Mara Quill is a Talent Acquisition Specialist at Larkspur Imaging.
PERSON | Mara Quill | Talent Acquisition Specialist | CURRENT
PERSON | Oren Tansley | HR Manager | CURRENT
PERSON | Juniper Ashdown | Software Developer (Python, Django) | CURRENT
PERSON | Corin Vale | Software Engineer | LEFT
"""

FORMATS_ONE = (
    "https://directory-one.example.test/larkspur-imaging/email-format",
    "Larkspur Imaging Email Format",
    "The most common Larkspur Imaging email format is [first].[last] (ex. "
    "jane.doe@larkspur.example.test), which is being used by 94% of work addresses.",
)
FORMATS_TWO = (
    "https://directory-two.example.test/c/larkspur-imaging",
    "Larkspur Imaging email formats",
    "Larkspur Imaging uses 2 email formats: f.last (63%) and first.last (36%).",
)


def cite(source: tuple[str, str, str]) -> Citation:
    return Citation(url=source[0], title=source[1], cited_text=source[2])


def answer(text: str, *sources: tuple[str, str, str]) -> SearchAnswer:
    return SearchAnswer(text=text, citations=tuple(cite(s) for s in sources), searches=1)


class FakeSearchClient:
    """Gives one prepared answer and records what it was asked."""

    def __init__(self, reply: SearchAnswer) -> None:
        self.reply = reply
        self.calls: list[tuple[str, int]] = []

    def search(self, prompt: str, *, max_searches: int) -> SearchAnswer:
        self.calls.append((prompt, max_searches))
        return self.reply


def text_block(text: str, *sources: tuple[str, str, str]) -> dict[str, Any]:
    block: dict[str, Any] = {"type": "text", "text": text}
    if sources:
        block["citations"] = [
            {
                "type": "web_search_result_location",
                "url": url,
                "title": title,
                "encrypted_index": "opaque",
                "cited_text": cited,
            }
            for url, title, cited in sources
        ]
    return block


def search_blocks(number: int, *, error: str | None = None) -> list[dict[str, Any]]:
    use_id = f"srvtoolu_{number}"
    content: Any = [
        {
            "type": "web_search_result",
            "url": "https://profiles.example.test/",
            "title": "Profiles",
            "encrypted_content": f"opaque-{number}",
            "page_age": None,
        }
    ]
    if error:
        content = {"type": "web_search_tool_result_error", "error_code": error}
    return [
        {
            "type": "server_tool_use",
            "id": use_id,
            "name": "web_search",
            "input": {"query": "Larkspur Imaging recruiter"},
        },
        {"type": "web_search_tool_result", "tool_use_id": use_id, "content": content},
    ]


def response(
    content: Sequence[dict[str, Any]], *, stop_reason: str | None = "end_turn", billed: int = 0
) -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": list(content),
        "stop_reason": stop_reason,
        "usage": {
            "input_tokens": 100,
            "output_tokens": 20,
            "server_tool_use": {"web_search_requests": billed},
        },
    }


class FakeApi:
    """Stands in for the HTTP POST. Keeps a copy of each request."""

    def __init__(self, *replies: Any) -> None:
        self._replies = list(replies)
        self.urls: list[str] = []
        self.bodies: list[dict[str, Any]] = []

    def __call__(self, url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
        self.urls.append(url)
        self.bodies.append(deepcopy(body))
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply
