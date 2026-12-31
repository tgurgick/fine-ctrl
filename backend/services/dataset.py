"""Dataset service for managing training datasets."""
import logging
from typing import List
from uuid import UUID

from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from backend.services.interfaces import IDatasetService
from backend.services.agent import agent_service
from backend.models import Dataset, TrainingExample, Task
from backend.schemas.dataset import DatasetCreate, TrainingExampleCreate
from backend.utils.validation import sanitize_input

logger = logging.getLogger(__name__)


class DatasetService(IDatasetService):
    """Service for managing training datasets."""

    async def create_dataset(
        self,
        db: Session,
        user_id: UUID,
        dataset_data: DatasetCreate
    ) -> Dataset:
        """
        Create a new dataset with training examples.

        Args:
            db: Database session
            user_id: User creating the dataset
            dataset_data: Dataset creation data including examples

        Returns:
            Created dataset

        Raises:
            HTTPException: If task not found or user doesn't own it
        """
        # Verify task exists and user owns it
        task = db.query(Task).filter(Task.id == dataset_data.task_id).first()
        if not task:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found"
            )

        if task.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resource not found or access denied"
            )

        example_count = len(dataset_data.examples)
        stats = dataset_data.stats or {}
        stats["example_count"] = example_count

        dataset = Dataset(
            task_id=dataset_data.task_id,
            version=dataset_data.version,
            stats=stats,
        )

        db.add(dataset)
        db.flush()  # Get dataset ID

        for example_data in dataset_data.examples:
            db.add(self._build_example(dataset.id, example_data))

        db.commit()
        db.refresh(dataset)

        logger.info(f"Dataset {dataset.id} created with {example_count} examples")
        return dataset

    async def get_dataset(
        self,
        db: Session,
        dataset_id: UUID,
        user_id: UUID
    ) -> Dataset:
        """
        Get dataset by ID with ownership check.

        Args:
            db: Database session
            dataset_id: Dataset ID
            user_id: User requesting the dataset

        Returns:
            Dataset

        Raises:
            HTTPException: If not found or access denied
        """
        dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()

        if not dataset:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Dataset not found"
            )

        if dataset.task.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resource not found or access denied"
            )

        return dataset

    async def list_datasets(
        self,
        db: Session,
        task_id: UUID,
        user_id: UUID
    ) -> List[Dataset]:
        """
        List datasets for a task.

        Args:
            db: Database session
            task_id: Task ID
            user_id: User requesting the datasets

        Returns:
            List of datasets

        Raises:
            HTTPException: If task not found or access denied
        """
        # Verify task ownership
        task = db.query(Task).filter(Task.id == task_id).first()
        if not task:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found"
            )

        if task.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resource not found or access denied"
            )

        return (
            db.query(Dataset)
            .filter(Dataset.task_id == task_id)
            .order_by(Dataset.created_at.desc())
            .all()
        )

    async def add_examples(
        self,
        db: Session,
        dataset_id: UUID,
        user_id: UUID,
        examples: List[TrainingExampleCreate]
    ) -> List[TrainingExample]:
        """
        Add training examples to a dataset.

        Args:
            db: Database session
            dataset_id: Dataset ID
            user_id: User adding examples
            examples: List of examples to add

        Returns:
            List of created training examples

        Raises:
            HTTPException: If dataset not found or access denied
        """
        # Verify dataset ownership
        dataset = await self.get_dataset(db, dataset_id, user_id)

        # Create training examples
        created_examples = []
        for example_data in examples:
            example = self._build_example(dataset_id, example_data)
            db.add(example)
            created_examples.append(example)

        # Reassign so SQLAlchemy detects the JSON column change
        stats = dict(dataset.stats or {})
        stats["example_count"] = stats.get("example_count", 0) + len(examples)
        dataset.stats = stats

        db.commit()

        # Refresh all examples
        for example in created_examples:
            db.refresh(example)

        logger.info(f"Added {len(examples)} examples to dataset {dataset_id}")
        return created_examples

    async def generate_examples(
        self,
        db: Session,
        task_id: UUID,
        user_id: UUID,
        count: int = 10,
        focus_areas: List[str] = None
    ) -> List[dict]:
        """
        Generate synthetic training examples using the agent service.

        Args:
            db: Database session
            task_id: Task ID
            user_id: User requesting generation
            count: Number of examples to generate
            focus_areas: Optional specific areas to focus on

        Returns:
            List of generated examples (not yet saved to database)

        Raises:
            HTTPException: If task not found or access denied
        """
        # Verify task ownership
        task = db.query(Task).filter(Task.id == task_id).first()
        if not task:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found"
            )

        if task.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Resource not found or access denied"
            )

        # Generate examples using agent service
        try:
            examples = await agent_service.generate_examples(
                db=db,
                task=task,
                count=count,
                focus_areas=focus_areas
            )
            logger.info(f"Generated {len(examples)} examples for task {task_id}")
            return examples
        except Exception as e:
            logger.error(f"Example generation failed: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Example generation failed: {str(e)}"
            )


    @staticmethod
    def _build_example(dataset_id: UUID, example_data: TrainingExampleCreate) -> TrainingExample:
        return TrainingExample(
            dataset_id=dataset_id,
            input=sanitize_input(example_data.input),
            output=sanitize_input(example_data.output),
            example_metadata=example_data.example_metadata or {},
        )


# Global service instance
dataset_service = DatasetService()
