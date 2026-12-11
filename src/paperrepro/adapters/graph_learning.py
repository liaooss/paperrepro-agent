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

    RESULT_METRICS = {
        "accuracy": "accuracy",
        "acc": "accuracy",
        "f1": "f1",
        "macro-f1": "f1",
        "micro-f1": "f1",
        "auroc": "auroc",
        "auc": "auroc",
        "roc-auc": "auroc",
        "auprc": "auprc",
        "map": "map",
        "mrr": "mrr",
        "ndcg": "ndcg",
        "hits@1": "hits@1",
        "hits@10": "hits@10",
    }
    RESULT_FILES = (
        "node_metrics.json",
        "link_metrics.json",
        "graph_metrics.json",
        "ogb_results.json",
        "metrics_*.jsonl",
    )
    FRACTION_METRICS = DomainAdapter.FRACTION_METRICS | frozenset(
        {"hits@1", "hits@10"}
    )

    def identify(self, doc: PaperDoc, scan: RepoScan) -> ExperimentProfile:
        return self._identify(doc, scan)
