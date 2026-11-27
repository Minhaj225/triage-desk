"""Least-loaded qualified agent assignment (Part 6.1 step 7)."""

from datetime import UTC, datetime
from typing import Final
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Ticket, User

OPEN_ASSIGNMENT_STATUSES: Final[tuple[str, ...]] = ("assigned", "in_progress")


def choose_assignee(
    db: Session,
    *,
    category: str,
    duplicate_of_id: UUID | None = None,
) -> UUID | None:
    """Pick the least-loaded active agent, preferring one who handles the category.

    A duplicate goes to the original's assignee while that ticket is still open.
    Ties break on the oldest last assignment (never-assigned first), then on
    agent creation time and id for a stable result.
    """
    if duplicate_of_id is not None:
        original = db.get(Ticket, duplicate_of_id)
        if (
            original is not None
            and original.assignee_id is not None
            and original.status in OPEN_ASSIGNMENT_STATUSES
        ):
            return original.assignee_id

    active = list(db.scalars(select(User).where(User.is_active.is_(True))).all())
    if not active:
        return None

    # Prefer agents; admins only take tickets when no agent account exists.
    agent_pool = [user for user in active if user.role == "agent"] or active
    skilled = [user for user in agent_pool if category in user.skills]
    candidates = skilled or agent_pool
    candidate_ids = [agent.id for agent in candidates]

    open_counts: dict[UUID, int] = {}
    for assignee_id, count in db.execute(
        select(Ticket.assignee_id, func.count())
        .where(
            Ticket.status.in_(OPEN_ASSIGNMENT_STATUSES),
            Ticket.assignee_id.in_(candidate_ids),
        )
        .group_by(Ticket.assignee_id)
    ).all():
        if assignee_id is not None:
            open_counts[assignee_id] = int(count)

    last_assigned: dict[UUID, datetime] = {}
    for assignee_id, latest in db.execute(
        select(Ticket.assignee_id, func.max(Ticket.updated_at))
        .where(Ticket.assignee_id.in_(candidate_ids))
        .group_by(Ticket.assignee_id)
    ).all():
        if assignee_id is not None and latest is not None:
            last_assigned[assignee_id] = latest

    never = datetime.min.replace(tzinfo=UTC)
    chosen = min(
        candidates,
        key=lambda agent: (
            open_counts.get(agent.id, 0),
            last_assigned.get(agent.id, never),
            agent.created_at,
            str(agent.id),
        ),
    )
    return chosen.id
