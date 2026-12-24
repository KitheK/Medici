"""One full profile, in the agreed shapes. Everyone and everything in it is invented."""

from __future__ import annotations

import copy
from typing import Any

SECTIONS: dict[str, Any] = {
    "about": {
        "name": "Wren Talbot-Ashe",
        "email": "wren@example.test",
        "phone": "+1 555 0100",
        "city": "Marrowgate",
        "links": ["https://people.example.test/wren"],
    },
    "education": [
        {
            "name": "Fernhill College",
            "degree": "BSc Computer Science",
            "location": "Sampleville",
            "start": "Sep 2024",
            "end": "May 2028",
            "expected": True,
            "awards": ["Larkspur Scholarship 2025"],
            "courses": ["Operating Systems", "Compilers"],
        }
    ],
    "experience": [
        {
            "name": "Oakmoss Labs",
            "title": "Developer Intern",
            "location": "Ficton",
            "start": "May 2026",
            "end": "",
            "current": True,
            "kind": "internship",
            "bullets": ["Built a Python job that checks invoices"],
        }
    ],
    "projects": [
        {
            "name": "Tidepool",
            "start": "Jan 2026",
            "end": "Mar 2026",
            "link": "https://code.example.test/tidepool",
            "tools": ["Go"],
            "bullets": ["Wrote a small queue in Go"],
        }
    ],
    "skills": {
        "languages": ["Python", "Go"],
        "frameworks": ["Flask"],
        "tools": ["Docker"],
        "other": ["Soldering"],
        "certificates": ["Quillmark Cloud Practitioner"],
        "spoken": ["English", "Welsh"],
    },
    "preferences": {
        "places": ["Quillhaven"],
        "remote": "remote",
        "show_words": ["zephyr"],
        "hide_words": ["senior"],
        "sign_off": "Warmly from the workshop,",
        "theme": "dark",
    },
}


def section(name: str) -> Any:
    return copy.deepcopy(SECTIONS[name])
