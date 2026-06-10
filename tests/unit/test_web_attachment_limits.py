from pathlib import Path

from agent.attachments import MAX_DOC_BYTES
from agent.web.app import create_app


def test_web_app_allows_document_sized_attachment_requests(tmp_path: Path) -> None:
    app = create_app(tmp_path)

    assert app._client_max_size >= MAX_DOC_BYTES  # noqa: SLF001
