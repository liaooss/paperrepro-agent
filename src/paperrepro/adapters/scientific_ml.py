"""Conservative adapter for scientific machine-learning experiments."""

from __future__ import annotations

from ..models import PaperDoc, RepoScan
from .base import DomainAdapter, ExperimentProfile


class ScientificMLAdapter(DomainAdapter):
    name = "scientific_ml"
    DEFAULT_TASK = "scientific_regression"

    DOMAIN_CUES = (
        "scientific machine learning",
        "scientific ml",
        "physics-informed",
        "physics informed",
        "pinn",
        "pde",
        "partial differential equation",
        "ode",
        "ordinary differential equation",
        "computational fluid dynamics",
        "navier-stokes",
        "finite element",
        "molecular dynamics",
        "quantum chemistry",
        "density functional theory",
        "protein structure",
        "materials science",
        "climate simulation",
        "wave equation",
        "heat equation",
        "diffusion equation",
        "deepxde",
    )
    DEPENDENCY_CUES = (
        "deepxde",
        "jax",
        "jaxlib",
        "fenics",
        "openmm",
        "rdkit",
        "diffrax",
        "torchsde",
        "modulus",
    )
    PATH_CUES = (
        "pinn/",
        "physics/",
        "solver/",
        "simulation/",
        "molecular/",
        "quantum/",
        "/pde/",
    )
    EXTRA_DATASETS = {"qm9": ("qm9",), "md17": ("md17",)}
    TASK_RULES = (
        (
            "pde_solving",
            (
                "pde",
                "partial differential equation",
                "physics-informed",
                "physics informed",
                "pinn",
                "navier-stokes",
                "wave equation",
                "heat equation",
            ),
        ),
        (
            "molecular_property_prediction",
            (
                "molecular dynamics",
                "quantum chemistry",
                "density functional theory",
                "protein structure",
                "qm9",
                "md17",
            ),
        ),
        (
            "scientific_regression",
            ("scientific machine learning", "scientific ml", "ode", "simulation"),
        ),
    )

    RESULT_METRICS = {
        # Classification accuracy is common in materials stability prediction
        # (e.g. tolerance-factor classifiers); it is higher-is-better and is
        # already a core metric in the base adapter.
        "accuracy": "accuracy",
        "acc": "accuracy",
        "mae": "mae",
        "rmse": "rmse",
        "mse": "mse",
        "r2": "r2",
        "relative l1": "relative_l1",
        "relative_l1": "relative_l1",
        "relative l2": "relative_l2",
        "relative_l2": "relative_l2",
        "pde residual": "pde_residual",
        "pde_residual": "pde_residual",
        "energy error": "energy_error",
        "energy_error": "energy_error",
    }
    RESULT_FILES = (
        "pde_metrics.json",
        "solver_metrics.json",
        "sci_metrics.json",
        "results_*.jsonl",
        "metrics_*.json",
    )
    LOWER_IS_BETTER = DomainAdapter.LOWER_IS_BETTER | frozenset(
        {"relative_l1", "relative_l2", "pde_residual", "energy_error"}
    )

    def identify(self, doc: PaperDoc, scan: RepoScan) -> ExperimentProfile:
        return self._identify(doc, scan)
