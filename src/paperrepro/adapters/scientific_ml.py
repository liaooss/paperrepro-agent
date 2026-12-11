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

    def identify(self, doc: PaperDoc, scan: RepoScan) -> ExperimentProfile:
        return self._identify(doc, scan)
