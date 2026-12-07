"""Tests for staging mapping, batching, and ETLOrchestrator lifecycle."""

from unittest.mock import MagicMock

from app.connectors.base import InMemorySourceConnector, SourceConnector
from app.models.enums import ETLRunStatus, SourceLogStatus, StagingStatus
from app.models.raw import RawJobRecord
from app.models.staging import ETLRunRecord
from app.pipeline.orchestrator import ETLOrchestrator
from app.staging.writer import InMemoryStagingWriter, PsycopgStagingWriter, StagingMapper


class _FailingConnector(SourceConnector):
    source_name = "broken_source"

    def fetch_raw_jobs(self):
        raise RuntimeError("Simulated upstream timeout")


def test_orchestrator_separates_valid_and_rejected_with_batching() -> None:
    records = [
        RawJobRecord(
            source_name="remotive",
            source_job_id="1",
            raw_payload={"title": "Data Engineer", "company": "DataCo"},
        ),
        RawJobRecord(
            source_name="remotive",
            source_job_id="2",
            raw_payload={"title": "", "company": "NoTitleCo"},  # invalid
        ),
        RawJobRecord(
            source_name="remotive",
            source_job_id="3",
            raw_payload={"title": "ML Engineer", "company": "MLCo"},
        ),
    ]
    writer = InMemoryStagingWriter()
    orchestrator = ETLOrchestrator(staging_writer=writer, batch_size=2)

    summary = orchestrator.run([InMemorySourceConnector("remotive", records)])

    assert summary.run.status == ETLRunStatus.SUCCESS
    assert summary.run.records_extracted == 3
    assert summary.run.records_validated == 2
    assert summary.run.records_rejected == 1
    assert summary.run.records_inserted == 2
    assert len(summary.valid_records) == 2
    assert len(summary.rejected_records) == 1
    assert len(writer.staging_records) == 2
    assert all(r.status == StagingStatus.VALIDATED for r in writer.staging_records)
    assert len(writer.runs) == 1


def test_orchestrator_isolates_source_failure_as_partial_success() -> None:
    good_records = [
        RawJobRecord(
            source_name="arbeitnow",
            source_job_id="a-1",
            raw_payload={"title": "Cloud Architect", "company": "CloudCo"},
        )
    ]
    writer = InMemoryStagingWriter()
    orchestrator = ETLOrchestrator(staging_writer=writer)

    summary = orchestrator.run(
        [
            _FailingConnector(),
            InMemorySourceConnector("arbeitnow", good_records),
        ]
    )

    assert summary.run.status == ETLRunStatus.PARTIAL_SUCCESS
    assert summary.run.source_logs[0].status == SourceLogStatus.FAILED
    assert summary.run.source_logs[1].status == SourceLogStatus.SUCCESS
    assert summary.run.records_validated == 1


def test_psycopg_staging_writer_uses_transaction_boundary_with_mock() -> None:
    mock_cur = MagicMock()
    mock_cur.rowcount = 1
    mock_cur.fetchone.return_value = (10,)
    mock_cur_cm = MagicMock()
    mock_cur_cm.__enter__.return_value = mock_cur

    mock_tx_cm = MagicMock()
    mock_conn = MagicMock()
    mock_conn.transaction.return_value = mock_tx_cm
    mock_conn.cursor.return_value = mock_cur_cm

    writer = PsycopgStagingWriter(mock_conn)
    raw = RawJobRecord(
        source_name="remotive",
        source_job_id="1",
        raw_payload={"title": "DevOps", "company": "OpsCo"},
    )
    stg = StagingMapper.to_staging_record(raw, StagingStatus.VALIDATED)
    inserted = writer.write_batch([stg], [])

    assert inserted == 1
    mock_conn.transaction.assert_called_once()
    writer.record_run(ETLRunRecord())
    assert mock_conn.transaction.call_count == 2
