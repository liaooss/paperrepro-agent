"""Conservative adapter for graph-structured learning experiments."""

from __future__ import annotations

from ..models import PaperDoc, RepoScan
from .base import DomainAdapter, ExperimentProfile


class GraphLearningAdapter(DomainAdapter):
    name = "graph_learning"
    DEFAULT_TASK = "graph_learning"

    DOMAIN_CUES = (
        "graph neural network",
        "graph convolution",
        "graph attention",
        "node classification",
        "link prediction",
        "graph classification",
        "message passing",
        "adjacency matrix",
        "edge index",
        "gnn",
        "gcn",
        "graphsage",
        "citation network",
        "molecular graph",
        "knowledge graph",
        "ogb",
        "cora",
        "pubmed",
        "dblp",
    )
    DEPENDENCY_CUES = (
        "torch-geometric",
        "torch_geometric",
        "torch-scatter",
        "torch-sparse",
        "dgl",
        "networkx",
        "ogb",
    )
    PATH_CUES = (
        "graph/",
        "/graph/",
        "gnn/",
        "gcn/",
        "node/",
        "edge/",
    )
    EXTRA_DATASETS = {
        "cora": ("cora",),
        "pubmed": ("pubmed",),
        "dblp": ("dblp",),
        "ogb": ("ogb", "ogbg"),
    }
    TASK_RULES = (
        ("link_prediction", ("link prediction", "edge prediction", "knowledge graph")),
        (
            "node_classification",
            ("node classification", "citation network", "cora", "pubmed", "dblp"),
        ),
        ("graph_classification", ("graph classification", "molecular graph", "ogb")),
    )

    def identify(self, doc: PaperDoc, scan: RepoScan) -> ExperimentProfile:
        return self._identify(doc, scan)
