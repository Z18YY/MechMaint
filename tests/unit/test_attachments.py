from agent.attachments import AttachmentStore


def test_csv_attachment_accepts_excel_csv_mime_from_browsers(tmp_path) -> None:
    store = AttachmentStore(tmp_path)

    ref = store.save(raw=b"time,value\n0,1\n", name="sample.csv", mime="application/vnd.ms-excel")

    assert ref.mime == "text/csv"
    assert ref.kind == "text"
    assert ref.has_text is True

