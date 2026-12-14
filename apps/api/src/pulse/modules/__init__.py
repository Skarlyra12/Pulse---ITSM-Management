"""Domain modules (ADR-0002, docs/architecture/domain-modules.md).

Each module lives in its own subpackage, owns its tables (declared in ``<module>/models.py``)
and exposes its public interface in ``<module>/service.py``.
"""

import importlib
import importlib.util
import pkgutil
from types import ModuleType


def load_all_models() -> list[ModuleType]:
    """Import every module's ``models`` so their tables register on ``Base.metadata``.

    Discovery is automatic: a new module's tables are seen by Alembic autogenerate and by
    the drift check without anyone editing a list.
    """
    loaded = []
    for info in pkgutil.iter_modules(__path__):
        if not info.ispkg:
            continue
        name = f"{__name__}.{info.name}.models"
        if importlib.util.find_spec(name) is not None:
            loaded.append(importlib.import_module(name))
    return loaded
