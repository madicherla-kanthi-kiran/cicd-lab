"""GitHub Actions workflow generator + validator (standard library only).

The generator emits deterministic YAML text. The validator checks the
properties that matter for a safe workflow — required structure, pinned
actions, least-privilege permissions, timeouts, and no plaintext secrets —
without pretending to be a full YAML parser. It is a lint for the subset
this lab generates and for hand-written files of similar shape.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_SECRET_PATTERNS = [
    (re.compile(r"AKIA[0-9A-Z]{16}"), "looks like an AWS access key id"),
    (re.compile(r"ghp_[A-Za-z0-9]{20,}"), "looks like a GitHub personal access token"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "contains a private key"),
    (re.compile(r"(?i)\b(password|passwd|api[_-]?key|secret)\s*[:=]\s*['\"]?[^\s'\"$][^\s'\"]{3,}"),
     "assigns a plaintext secret (use secrets context / OIDC instead)"),
]
_USES_RE = re.compile(r"^\s*-?\s*uses:\s*(\S+)\s*$", re.M)
_TOP_KEY_RE = re.compile(r"^([A-Za-z][\w-]*|'on'|\"on\")\s*:", re.M)


@dataclass(frozen=True)
class WorkflowConfig:
    name: str = "CI"
    branches: tuple[str, ...] = ("main",)
    python_versions: tuple[str, ...] = ("3.10", "3.12")
    test_command: str = "python -m unittest discover -s tests -v"
    install_command: str = ""          # empty = no dependencies to install
    timeout_minutes: int = 10
    permissions: str = "contents: read"
    pull_request: bool = True
    workflow_dispatch: bool = True

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("workflow name must not be empty")
        if not self.branches:
            raise ValueError("at least one branch is required")
        if not self.python_versions:
            raise ValueError("at least one Python version is required")
        for v in self.python_versions:
            if not re.fullmatch(r"3\.\d{1,2}", v):
                raise ValueError(f"python version {v!r} should look like '3.12'")
        if self.timeout_minutes <= 0:
            raise ValueError("timeout_minutes must be > 0")
        if "write-all" in self.permissions:
            raise ValueError("permissions must be least-privilege, not write-all")


def generate_workflow(cfg: WorkflowConfig | None = None) -> str:
    cfg = cfg or WorkflowConfig()
    branches = ", ".join(cfg.branches)
    versions = ", ".join(f'"{v}"' for v in cfg.python_versions)
    triggers = [f"  push:\n    branches: [{branches}]"]
    if cfg.pull_request:
        triggers.append(f"  pull_request:\n    branches: [{branches}]")
    if cfg.workflow_dispatch:
        triggers.append("  workflow_dispatch:")
    steps = [
        "      - uses: actions/checkout@v4",
        "      - uses: actions/setup-python@v5\n"
        "        with:\n"
        "          python-version: ${{ matrix.python-version }}",
    ]
    if cfg.install_command:
        steps.append(f"      - name: Install dependencies\n"
                     f"        run: {cfg.install_command}")
    steps.append(f"      - name: Run tests\n        run: {cfg.test_command}")
    return (
        f"name: {cfg.name}\n\n"
        # Quoted: unquoted `on` is parsed as boolean true by YAML 1.1 parsers.
        "'on':\n" + "\n".join(triggers) + "\n\n"
        f"permissions:\n  {cfg.permissions}\n\n"
        "concurrency:\n"
        "  group: ${{ github.workflow }}-${{ github.ref }}\n"
        "  cancel-in-progress: true\n\n"
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n"
        f"    timeout-minutes: {cfg.timeout_minutes}\n"
        "    strategy:\n"
        "      fail-fast: false\n"
        "      matrix:\n"
        f"        python-version: [{versions}]\n"
        "    steps:\n" + "\n".join(steps) + "\n"
    )


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict:
        return {"ok": self.ok, "errors": self.errors, "warnings": self.warnings}


def validate_workflow(text: str) -> ValidationReport:
    report = ValidationReport()
    if "\t" in text:
        report.errors.append("tabs found: YAML indentation must use spaces")
    if not text.strip():
        report.errors.append("workflow is empty")
        return report

    top_keys = {k.strip("'\"") for k in _TOP_KEY_RE.findall(text)}
    for required in ("name", "on", "jobs"):
        if required not in top_keys:
            report.errors.append(f"missing top-level key: {required}")
    if "permissions" not in top_keys:
        report.warnings.append(
            "no top-level permissions: default token permissions are broader "
            "than most jobs need (add e.g. 'permissions: contents: read')")
    if re.search(r"permissions:\s*write-all", text):
        report.errors.append("permissions: write-all is not least-privilege")
    if "jobs:" in text:
        if "runs-on:" not in text:
            report.errors.append("no job declares runs-on")
        if "steps:" not in text:
            report.errors.append("no job declares steps")
        if "timeout-minutes:" not in text:
            report.warnings.append(
                "no timeout-minutes: a hung job can burn the full default limit")
    if "concurrency:" not in text:
        report.warnings.append(
            "no concurrency group: superseded runs keep consuming minutes")

    for uses in _USES_RE.findall(text):
        if uses.startswith(("./", "docker://")):
            continue
        if "@" not in uses:
            report.errors.append(f"action {uses!r} is not pinned to a version/SHA")
        elif uses.rsplit("@", 1)[1] in ("main", "master", "latest"):
            report.errors.append(
                f"action {uses!r} tracks a moving ref; pin a version or SHA")

    for pattern, why in _SECRET_PATTERNS:
        # `${{ secrets.NAME }}` references are the correct mechanism.
        scrubbed = re.sub(r"\$\{\{\s*secrets\.[A-Za-z0-9_]+\s*\}\}", "", text)
        if pattern.search(scrubbed):
            report.errors.append(f"possible plaintext secret: {why}")
    if re.search(r"pull_request_target", text) and "actions/checkout" in text:
        report.warnings.append(
            "pull_request_target + checkout can expose secrets to fork code; "
            "review carefully before using")
    return report


def render_validation(report: ValidationReport) -> str:
    lines = [f"Workflow validation: {'OK' if report.ok else 'INVALID'} "
             f"({len(report.errors)} error(s), {len(report.warnings)} warning(s))"]
    lines += [f"  ERROR: {e}" for e in report.errors]
    lines += [f"  warn:  {w}" for w in report.warnings]
    return "\n".join(lines)
