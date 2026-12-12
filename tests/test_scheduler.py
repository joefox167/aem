from unittest.mock import Mock, patch

from aem.db import init_db, make_engine
from aem.scheduler import backup_db, seed_backup_metric


def test_backup_db_writes_backup_and_updates_metrics(tmp_path):
    db_path = tmp_path / "aem.db"
    engine = make_engine(str(db_path))
    init_db(engine)
    engine.dispose()

    with (
        patch("aem.scheduler.metrics.DB_BACKUP_RUNS") as mock_runs,
        patch("aem.scheduler.metrics.DB_BACKUP_LAST_SUCCESS") as mock_last_success,
    ):
        success_metric = Mock()
        mock_runs.labels.return_value = success_metric
        backup_db(str(db_path))

    backups = list((tmp_path / "backups").glob("aem-*.db"))
    assert len(backups) == 1
    mock_runs.labels.assert_called_once_with(status="success")
    success_metric.inc.assert_called_once()
    mock_last_success.set_to_current_time.assert_called_once()


def test_seed_backup_metric_uses_newest_backup(tmp_path):
    import os

    from aem import metrics

    backups = tmp_path / "backups"
    backups.mkdir()
    old, new = backups / "aem-20260101.db", backups / "aem-20260102.db"
    old.write_bytes(b"x")
    new.write_bytes(b"x")
    os.utime(old, (1_000, 1_000))
    os.utime(new, (2_000, 2_000))
    seed_backup_metric(str(tmp_path / "aem.db"))
    assert metrics.DB_BACKUP_LAST_SUCCESS._value.get() == 2_000


def test_seed_backup_metric_no_backups_is_noop(tmp_path):
    seed_backup_metric(str(tmp_path / "aem.db"))  # must not raise
