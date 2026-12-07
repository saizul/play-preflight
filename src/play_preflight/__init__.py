"""play-preflight: check an Android or Flutter project before uploading to Google Play."""

__version__ = "0.1.0"

from pathlib import Path

from .checks import Finding, Options, Report, run_checks
from .policy import DEFAULT_MIN_TARGET_SDK
from .project import Config, Project, ProjectError, discover, load_config

__all__ = [
    "DEFAULT_MIN_TARGET_SDK",
    "Config",
    "Finding",
    "Options",
    "Project",
    "ProjectError",
    "Report",
    "__version__",
    "check",
    "discover",
    "load_config",
    "run_checks",
]


def check(path: str | Path, options: Options | None = None) -> Report:
    """Discover the project at ``path``, load its config and run every check."""
    project = discover(Path(path))
    config = load_config(project.config_path)
    return run_checks(project, config, options)
