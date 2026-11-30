"""`dac plan briefs` output: generated Markdown per owner, or one `dac-briefs/1` object."""

import json

from ... import __version__
from ...engine.plan.briefs import BriefsReport


def render_text(report: BriefsReport) -> str:
    return "\n".join(brief.text for brief in report.owners)


def render_json(report: BriefsReport) -> str:
    return json.dumps(payload(report), indent=2)


def payload(report: BriefsReport) -> dict:
    return {
        "schema": "dac-briefs/1",
        "dac_version": __version__,
        "owners": [
            {"owner": brief.owner,
             "moves": [{"old": old, "new": new} for old, new in brief.moves],
             "files": list(brief.files),
             "shared": list(brief.shared),
             "brief": brief.text}
            for brief in report.owners
        ],
        "shared": list(report.shared),
    }
