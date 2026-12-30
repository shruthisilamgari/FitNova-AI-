"""library categories and benefits, favourites, recently viewed and completed exercises

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('exercises', sa.Column('areas', postgresql.ARRAY(sa.String(length=80)), server_default='{}', nullable=False))
    op.add_column('exercises', sa.Column('benefits', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False))
    op.create_table('exercise_marks',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('exercise_slug', sa.String(length=60), nullable=False),
    sa.Column('favourite', sa.Boolean(), nullable=False),
    sa.Column('viewed_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['exercise_slug'], ['exercises.slug'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'exercise_slug')
    )
    op.create_table('exercise_done',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('day', sa.Date(), nullable=False),
    sa.Column('exercise_slug', sa.String(length=60), nullable=False),
    sa.Column('minutes', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['exercise_slug'], ['exercises.slug'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'day', 'exercise_slug')
    )


def downgrade() -> None:
    op.drop_table('exercise_done')
    op.drop_table('exercise_marks')
    op.drop_column('exercises', 'benefits')
    op.drop_column('exercises', 'areas')
