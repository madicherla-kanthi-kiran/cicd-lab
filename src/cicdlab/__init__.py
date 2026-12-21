"""CI/CD lab: pipeline simulation, workflow tooling, concept manifests,
quality gates, rollback planning and delivery metrics. Stdlib only."""

__version__ = "0.1.0"

from .gates import Gate, default_gates, evaluate_gates
from .manifests import AppConfig, all_manifests
from .metrics import RunRecord, summarize
from .pipeline import STAGE_ORDER, PipelineSpec, Stage, simulate
from .rollback import Release, ReleaseHistory, decide_rollback
from .workflow import WorkflowConfig, generate_workflow, validate_workflow

__all__ = [
    "__version__", "Stage", "STAGE_ORDER", "PipelineSpec", "simulate",
    "Gate", "default_gates", "evaluate_gates",
    "WorkflowConfig", "generate_workflow", "validate_workflow",
    "AppConfig", "all_manifests",
    "Release", "ReleaseHistory", "decide_rollback",
    "RunRecord", "summarize",
]
