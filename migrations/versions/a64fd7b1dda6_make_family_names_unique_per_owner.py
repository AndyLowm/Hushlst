"""make family names unique per owner

Revision ID: a64fd7b1dda6
Revises: 07d3b95681dd
Create Date: 2026-12-01 20:50:33.459422

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel


# revision identifiers, used by Alembic.
revision: str = 'a64fd7b1dda6'
down_revision: Union[str, Sequence[str], None] = '07d3b95681dd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Added by hand: autogenerate skips expression indexes on SQLite.
    # One owner can't have two families whose names differ only by case.
    op.create_index(
        'uq_family_owner_lower_name',
        'family',
        ['owner_id', sa.text('lower(name)')],
        unique=True,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('uq_family_owner_lower_name', table_name='family')
