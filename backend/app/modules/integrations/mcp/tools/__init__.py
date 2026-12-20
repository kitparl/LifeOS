from ..registry import Registry
from . import (
    calendar,
    communication,
    context,
    dsa,
    finance,
    health,
    jobs,
    knowledge,
    news,
    notes,
    planner,
    productivity,
    qa,
    running,
    tasks,
    travel,
)


def build_registry() -> Registry:
    registry = Registry()
    for module in (
        tasks,
        calendar,
        productivity,
        notes,
        context,
        running,
        health,
        communication,
        dsa,
        news,
        travel,
        finance,
        planner,
        qa,
        jobs,
        knowledge,
    ):
        module.register(registry)
    return registry
