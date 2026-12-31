"""Tests for dataset service."""

import pytest
from unittest.mock import Mock
from uuid import uuid4
from fastapi import HTTPException

from backend.services.dataset import DatasetService
from backend.models import Dataset, Task, TrainingExample
from backend.schemas.dataset import DatasetCreate, TrainingExampleCreate


@pytest.fixture
def mock_db():
    """Mock database session."""
    return Mock()


@pytest.fixture
def dataset_service():
    """Dataset service instance."""
    return DatasetService()


@pytest.fixture
def test_user_id():
    """Test user ID."""
    return uuid4()


@pytest.fixture
def test_task(test_user_id):
    """Test task."""
    return Task(id=uuid4(), user_id=test_user_id, name="Test Task", description="Test")


def _dataset_create(task_id):
    return DatasetCreate(
        task_id=task_id,
        examples=[
            TrainingExampleCreate(input="App crashes on login", output="bug"),
            TrainingExampleCreate(input="Add dark mode", output="feature"),
        ],
    )


class TestCreateDataset:
    """Tests for dataset creation."""

    @pytest.mark.asyncio
    async def test_create_dataset_success(
        self, dataset_service, mock_db, test_user_id, test_task
    ):
        mock_db.query.return_value.filter.return_value.first.return_value = test_task

        dataset = await dataset_service.create_dataset(
            mock_db, test_user_id, _dataset_create(test_task.id)
        )

        assert isinstance(dataset, Dataset)
        assert dataset.task_id == test_task.id
        assert dataset.stats == {"example_count": 2}
        added = [call.args[0] for call in mock_db.add.call_args_list]
        examples = [obj for obj in added if isinstance(obj, TrainingExample)]
        assert [(e.input, e.output) for e in examples] == [
            ("App crashes on login", "bug"),
            ("Add dark mode", "feature"),
        ]
        mock_db.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_dataset_other_users_task(
        self, dataset_service, mock_db, test_task
    ):
        mock_db.query.return_value.filter.return_value.first.return_value = test_task

        with pytest.raises(HTTPException) as exc_info:
            await dataset_service.create_dataset(
                mock_db, uuid4(), _dataset_create(test_task.id)
            )

        assert exc_info.value.status_code == 404
        mock_db.add.assert_not_called()


class TestGetDataset:
    """Tests for dataset retrieval."""

    @pytest.mark.asyncio
    async def test_get_dataset_checks_task_owner(
        self, dataset_service, mock_db, test_user_id, test_task
    ):
        dataset = Dataset(id=uuid4(), task_id=test_task.id, version=1)
        dataset.task = test_task
        mock_db.query.return_value.filter.return_value.first.return_value = dataset

        assert (
            await dataset_service.get_dataset(mock_db, dataset.id, test_user_id)
            is dataset
        )

        with pytest.raises(HTTPException) as exc_info:
            await dataset_service.get_dataset(mock_db, dataset.id, uuid4())
        assert exc_info.value.status_code == 404


def test_blank_example_rejected():
    with pytest.raises(ValueError):
        TrainingExampleCreate(input="   ", output="bug")
