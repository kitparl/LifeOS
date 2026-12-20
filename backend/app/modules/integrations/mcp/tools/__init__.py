from ..registry import Registry
from . import calendar, context, notes, productivity, tasks


def build_registry() -> Registry:
    registry = Registry()
    for module in (tasks, calendar, productivity, notes, context):
        module.register(registry)
    return registry
