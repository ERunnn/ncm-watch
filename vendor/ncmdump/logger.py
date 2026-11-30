import logging as _logging
import sys as _sys

# Local slim-down patch: the upstream logger pulls in rich (~2 MB) only for
# pretty log output. Standard logging is enough for ncm-watch; keep `console`
# as None so any code importing it (ncmdump.__main__, unused here) still works.
console = None

if _sys.stderr is not None:
    _logging.basicConfig(
        level="DEBUG",
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

logger = _logging.getLogger("App")
logger.info("Logger initialized.")
