from ..registry import Registry
from . import (
    calendar,
    communication,
    context,
    dsa,
    finance,
    health,
    news,
    notes,
    productivity,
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
    ):
        module.register(registry)
    return registry
